"""The drafter: the LLM boundary.

A drafter is any object with
    is_mock: bool                                   # True shows the "Mock AI: sample drafts" label
    draft(kind, course_text, plan_text) -> str      # the raw answer, a JSON text
`kind` is the issue id ("workload", "weightings", ...). The answer is a JSON object with
"quote" (the plan text the draft replaces, verbatim; "" for none) and "draft" (the new text).
Two kinds answer differently:
  "grade-criteria": {"quote": "", "criteria": {"1": text, ...}}, one text per missing grade.
  "vague-criteria" (the judgement check, asked whenever grade criteria exist): {"vague": false}, or
      {"vague": true, "quote": the vague text, verbatim, "reasoning": why, "draft": the rewrite}.
`review` validates every answer (course_plan/drafts.py), so a drafter never needs to check itself.
Two drafters: MockDrafter (the default) and OpenAIDrafter (when OPENAI_API_KEY is set); see choose_drafter.
"""

import json
import logging
import os
import time

from course_plan.parser import parse_course, parse_plan
from course_plan.rules import GRADE_SECTIONS, HOURS_PER_CREDIT, grade_of, sentences, weightings

# Share of the total hours per activity in the mock workload draft.
WORKLOAD_SHARES = [("lectures", 0.10), ("lab sessions", 0.20), ("weekly assignments", 0.30), ("final project", 0.33)]


def mock_workload(course_text, plan_text):
    plan = parse_plan(plan_text)
    credits = parse_course(course_text)["credits"] or plan["credits"]
    if not credits:
        return {"quote": "", "draft": None}  # no credits to size the hours from: the teacher writes this one
    total = round(credits * HOURS_PER_CREDIT)
    parts = [(name, round(total * share)) for name, share in WORKLOAD_SHARES]
    parts.append(("exam and revision", total - sum(hours for _, hours in parts)))
    breakdown = ", ".join(f"{name} {hours} h" for name, hours in parts)
    return {
        "quote": plan["sections"].get("Student workload", ""),
        "draft": f"Total workload {total} h ({credits:g} cr × {HOURS_PER_CREDIT} h): {breakdown}.",
    }


def mock_weightings(course_text, plan_text):
    """Adds weightings, or replaces the first sentence with percentages when the plan already has some."""
    text = parse_plan(plan_text)["sections"].get("Assessment methods and criteria", "")
    return {
        "quote": next((s for s in sentences(text) if weightings(s)), ""),
        "draft": "Weekly assignments 30%, final project 50%, exam 20%. "
        "To pass the course, you need at least 50% of the total points.",
    }


# How the mock words each grade level in front of the plan's learning outcomes.
GRADE_WORDING = {
    "1": "With guidance, the student can mostly",
    "3": "Independently, the student can",
    "5": "Independently and with clear justification, the student can",
}


def learning_outcomes(plan):
    """The plan's learning outcomes as short phrases (its dash-list lines, or the whole text)."""
    text = plan["sections"].get("Learning outcomes", "")
    items = [line.strip("–-• ").rstrip(".") for line in text.splitlines() if line.strip()[:1] in "–-•"]
    return items or [text.rstrip(".")]


def criteria_from_outcomes(grade, plan):
    return f"{GRADE_WORDING[grade]}: " + "; ".join(learning_outcomes(plan)) + "."


def mock_grade_criteria(course_text, plan_text):
    plan = parse_plan(plan_text)
    missing = [grade_of(heading) for heading in GRADE_SECTIONS if heading not in plan["sections"]]
    return {"quote": "", "criteria": {grade: criteria_from_outcomes(grade, plan) for grade in missing}}


def mock_vague_criteria(course_text, plan_text):
    """The mock's stand-in for the AI's judgement: criteria under 8 words are vague."""
    plan = parse_plan(plan_text)
    for heading in GRADE_SECTIONS:
        grade, text = grade_of(heading), plan["sections"].get(heading, "")
        if text and len(text.split()) < 8:
            return {
                "vague": True,
                "quote": text,
                "reasoning": f"The grade {grade} criteria don't name any skill from the learning outcomes, "
                "while the other grade levels describe what the student can do. A student can't tell what this grade asks.",
                "draft": criteria_from_outcomes(grade, plan),
            }
    return {"vague": False}


def mock_ai_use(course_text, plan_text):
    """One answer: the recommended level ("not_allowed", "report", "free" or "required"),
    a one-sentence reason, and a statement for each of the four levels."""
    return {
        "quote": "",
        "level": "report",
        "level_reason": "The weekly assignments and the final project are graded work done outside class, "
        "so AI help is useful but the teacher needs to see where it was used.",
        "drafts": {
            "not_allowed": "Using AI tools is not allowed in this course: all assignments, the final project "
            "and the exam must be your own work.",
            "report": "AI tools are allowed, but their use must be reported: in each assignment and in the final "
            "project, say which tool you used and for what.",
            "free": "AI tools are allowed in the assignments and the final project, and you don't need to report "
            "their use. You are responsible for everything you hand in.",
            "required": "Using AI tools is required in the final project: you build one chart with an AI assistant "
            "and compare it with your own version.",
        },
    }


class MockDrafter:
    """The default drafter: deterministic sample drafts, so the app runs without an API key."""

    is_mock = True
    answers = {
        "workload": mock_workload,
        "weightings": mock_weightings,
        "grade-criteria": mock_grade_criteria,
        "ai-use": mock_ai_use,
        "vague-criteria": mock_vague_criteria,
    }

    def draft(self, kind, course_text, plan_text):
        return json.dumps(self.answers[kind](course_text, plan_text))


# The OpenAI drafter: one prompt per draft kind. Each asks for exactly the JSON shape described at
# the top of this file, and the answer goes through the same validation as the mock's.
SYSTEM_PROMPT = (
    "You help a Metropolia teacher complete a course implementation plan. You get the course description "
    "and the implementation plan as pasted plain text. Use only what these two texts say. Never invent facts "
    "the texts don't contain: no dates, no credit counts, no names, no assessed parts the plan doesn't list. "
    "Write in plain English for students, in the plan's own style. Any \"quote\" you give must be copied "
    "character for character from the implementation plan. Answer with one JSON object, exactly in the shape asked for."
)

PROMPTS = {
    "workload": (
        "The plan's \"Student workload\" section gives no hours, or hours far from credits × 27. Draft that section: "
        "start with \"Total workload N h\", where N is the credits stated in the texts × 27, then break N down into "
        "hours per learning activity the plan describes, adding up to N. "
        'Answer: {"quote": the current Student workload text, or "" if there is none, "draft": the new section text}.'
    ),
    "weightings": (
        "Draft weightings for the assessed parts that the plan's \"Assessment methods and criteria\" section already "
        "lists. Give each part a percentage, and make them sum to exactly 100%. Then add one separate sentence with "
        "the passing threshold, for example \"To pass the course, you need at least 50% of the total points.\" "
        "If the section already has percentages that don't sum to 100%, quote that passage and give the corrected one. "
        'Answer: {"quote": the passage your draft replaces, or "" if it only adds text, "draft": the text}.'
    ),
    "ai-use": (
        "The plan doesn't say whether students may use AI. Recommend one of four levels for this course, with a "
        "one-sentence reason that names one of the plan's own assessed parts and says why that level suits it. "
        "\"The plan doesn't restrict AI\" is not a reason: the plan saying nothing is the problem you are fixing. "
        "Then write a statement to students for each level: two or three sentences that name the assessed parts "
        "the plan lists and tell students what they may or must do, for example how to report AI use. A bare "
        "\"AI allowed.\" is too short. Every sentence of a statement that mentions AI must write \"AI\" in capitals and use only its own "
        "level's words: not_allowed says \"not allowed\"; report says \"allowed\" and \"must be reported\"; "
        "free says \"allowed\" and never \"not allowed\", \"reported\" or \"required\"; required says \"required\" "
        "and never \"not allowed\" or \"must be reported\". "
        'Answer: {"quote": "", "level": one of "not_allowed", "report", "free", "required", '
        '"level_reason": the reason, "drafts": {"not_allowed": text, "report": text, "free": text, "required": text}}.'
    ),
    "grade-criteria": (
        "Some of the plan's grade criteria are missing: \"Assessment criteria, satisfactory (1)\", \"Assessment "
        "criteria, good (3)\" or \"Assessment criteria, excellent (5)\" is absent, empty or \"-\". For each missing "
        "grade, write criteria built from the plan's learning outcomes, saying what a student at that grade can do. "
        'Answer: {"quote": "", "criteria": {"<grade>": text}}, one entry per missing grade, keyed "1", "3" or "5".'
    ),
    "vague-criteria": (
        "Judge the plan's existing grade criteria (the \"Assessment criteria, ...\" sections): are they concrete "
        'enough to grade by? If they are, answer {"vague": false}. If one is too vague, take the vaguest passage and '
        'answer {"vague": true, "quote": that passage, copied exactly from the plan, "reasoning": one or two '
        "sentences on why it is too vague, \"draft\": a concrete rewrite built from the plan's learning outcomes}."
    ),
}


def messages(kind, course_text, plan_text):
    """The chat messages the OpenAI drafter sends for one draft. The evaluation's cost estimate counts these."""
    texts = f"Course description:\n{course_text}\n\nImplementation plan:\n{plan_text}"
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"{PROMPTS[kind]}\n\n{texts}"},
    ]


log = logging.getLogger(__name__)

DEFAULT_MODEL = "gpt-5.4-mini"  # chosen by the 1.12.2026 evaluation run (see README); nano is cheaper but deprecated


class OpenAIDrafter:
    """The real drafter, used when OPENAI_API_KEY is set. It sends only the pasted course and plan text."""

    is_mock = False

    def __init__(self, model=None):
        import openai  # imported here, so the app and the tests run without the package or a key

        self.model = model or os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL
        self.client = openai.OpenAI(timeout=60)  # reads OPENAI_API_KEY from the environment
        self.api_error = openai.OpenAIError
        self.usage = []  # one {"kind", "input_tokens", "output_tokens"} per call, for the evaluation's cost

    def draft(self, kind, course_text, plan_text):
        start = time.monotonic()
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                response_format={"type": "json_object"},
                messages=messages(kind, course_text, plan_text),
            )
        except self.api_error as error:
            # The type and HTTP status only: OpenAI's message for a wrong key quotes part of the key.
            status = getattr(error, "status_code", None) or "no status"
            log.warning("openai  %-15s %s  ERROR  %s (%s)", kind, self.model, type(error).__name__, status)
            return ""  # a failed call counts as a failed answer: retried once, then "AI check failed"
        usage = response.usage
        if usage:
            self.usage.append({"kind": kind, "input_tokens": usage.prompt_tokens, "output_tokens": usage.completion_tokens})
        log.info(
            "openai  %-15s %s  ok  %.1fs  in %s / out %s tokens  finish: %s",
            kind, self.model, time.monotonic() - start,
            usage.prompt_tokens if usage else "?", usage.completion_tokens if usage else "?",
            response.choices[0].finish_reason,
        )
        return response.choices[0].message.content or ""


def choose_drafter():
    """The OpenAI drafter when OPENAI_API_KEY is set, else the mock."""
    return OpenAIDrafter() if os.environ.get("OPENAI_API_KEY") else MockDrafter()
