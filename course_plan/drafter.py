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
"""

import json

from course_plan.parser import parse_course, parse_plan
from course_plan.rules import GRADE_SECTIONS, HOURS_PER_CREDIT

# Share of the total hours per activity in the mock workload draft.
WORKLOAD_SHARES = [("lectures", 0.10), ("lab sessions", 0.20), ("weekly assignments", 0.30), ("final project", 0.33)]


def mock_workload(course_text, plan_text):
    plan = parse_plan(plan_text)
    credits = parse_course(course_text)["credits"] or plan["credits"]
    total = round(credits * HOURS_PER_CREDIT)
    parts = [(name, round(total * share)) for name, share in WORKLOAD_SHARES]
    parts.append(("exam and revision", total - sum(hours for _, hours in parts)))
    breakdown = ", ".join(f"{name} {hours} h" for name, hours in parts)
    return {
        "quote": plan["sections"].get("Student workload", ""),
        "draft": f"Total workload {total} h ({credits:g} cr × {HOURS_PER_CREDIT} h): {breakdown}.",
    }


def mock_weightings(course_text, plan_text):
    return {
        "quote": "",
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
    missing = [heading[-2] for heading in GRADE_SECTIONS if heading not in plan["sections"]]  # "... good (3)" -> "3"
    return {"quote": "", "criteria": {grade: criteria_from_outcomes(grade, plan) for grade in missing}}


def mock_vague_criteria(course_text, plan_text):
    """The mock's stand-in for the AI's judgement: criteria under 8 words are vague."""
    plan = parse_plan(plan_text)
    for heading in GRADE_SECTIONS:
        grade, text = heading[-2], plan["sections"].get(heading, "")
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
        "grade-criteria": mock_grade_criteria,
        "vague-criteria": mock_vague_criteria,
    }

    def draft(self, kind, course_text, plan_text):
        return json.dumps(self.answers[kind](course_text, plan_text))


def choose_drafter():
    """The mock drafter. (The OpenAI drafter, used when OPENAI_API_KEY is set, comes with ticket #4.)"""
    return MockDrafter()
