"""Draft validation: the rules check the AI.

For each issue whose id is in VALIDATORS, `review` asks the drafter for a draft and passes the
answer through `add_draft`. The answer is a JSON text. It is kept only when:
  1. it parses as a JSON object,
  2. its "quote" (the plan text the draft replaces; "" for none) appears verbatim in the plan,
  3. it passes the validator for its kind, which re-runs the rule it fixes on the plan with the
     draft put in.
A failed answer is retried once. If that fails too, the issue gets no draft and an
"AI check failed" line instead.

To add a draft kind: write `validate_<kind>(answer, course, plan, issue)` returning the issue fields
to add ({"draft", "check", ...}) or None when the answer fails, and add it to VALIDATORS under the
issue id. The drafters then need an answer for that kind.
"""

import json

from course_plan.rules import (
    AI_LEVELS,
    GRADE_SECTIONS,
    HOURS_PER_CREDIT,
    THRESHOLD_WORDS,
    ai_levels,
    check_ai_use,
    check_grade_criteria,
    check_weightings,
    check_workload,
    sentences,
    stated_hours,
    weightings,
)

ATTEMPTS = 2  # the first try and one retry
FAILED = "AI check failed: the AI's draft didn't pass the rules twice, so no draft is shown. Please write this part yourself."


def with_draft(plan, issue, draft):
    """A copy of the parsed plan with `draft` put into the issue's section, by the issue's mode."""
    sections = dict(plan["sections"])
    current = sections.get(issue["section"], "")
    if issue["mode"] == "replace" and issue["quote"]:
        sections[issue["section"]] = current.replace(issue["quote"], draft)
    elif issue["mode"] == "replace" or not current:
        sections[issue["section"]] = draft
    else:
        sections[issue["section"]] = current + "\n" + draft
    return plan | {"sections": sections}


def validate_workload(answer, course, plan, issue):
    draft = answer.get("draft")
    if not isinstance(draft, str) or check_workload(course, with_draft(plan, issue, draft)):
        return None
    expected = (course["credits"] or plan["credits"]) * HOURS_PER_CREDIT
    return {"draft": draft, "check": f"Draft re-checked: {stated_hours(draft)} h, within {expected:g} h ± 15% ✓"}


def validate_weightings(answer, course, plan, issue):
    draft = answer.get("draft")
    if not isinstance(draft, str) or check_weightings(course, with_draft(plan, issue, draft)):
        return None
    if not any(THRESHOLD_WORDS.search(s) for s in sentences(draft)):
        return None  # the assessment guidance also asks for a passing threshold
    weights = weightings(draft)
    return {"draft": draft, "check": f"Draft re-checked: {' + '.join(map(str, weights))} = {sum(weights)}% ✓"}


def validate_grade_criteria(answer, course, plan, issue):
    """The answer gives "criteria": {"1": text, "3": text, ...}, one text for each missing grade."""
    criteria = answer.get("criteria")
    if not isinstance(criteria, dict):
        return None
    missing = [h for h in GRADE_SECTIONS if h not in plan["sections"]]
    texts = [criteria.get(h[-2]) for h in missing]  # "Assessment criteria, good (3)" -> "3"
    if not all(isinstance(t, str) and t.strip() not in ("", "-") for t in texts):
        return None
    if check_grade_criteria(course, plan | {"sections": plan["sections"] | dict(zip(missing, texts))}):
        return None
    # The draft goes into the first missing section. Any further grades follow with their own
    # headings, so the revised plan reads (and parses) as one section per grade.
    draft = "\n\n".join([texts[0]] + [f"{h}\n{t}" for h, t in zip(missing[1:], texts[1:])])
    return {"draft": draft, "check": "Draft re-checked: criteria for grades 1, 3 and 5 are present ✓"}


def validate_ai_use(answer, course, plan, issue):
    """One answer holds the recommended level, a reason and a statement for each of the four levels.
    Every statement must name exactly its own level, so switching level in the page swaps in a valid draft."""
    level, reason, drafts = answer.get("level"), answer.get("level_reason"), answer.get("drafts")
    if level not in AI_LEVELS or not isinstance(reason, str) or not reason.strip():
        return None
    if not isinstance(drafts, dict) or set(drafts) != set(AI_LEVELS):
        return None
    for key, statement in drafts.items():
        if not isinstance(statement, str) or ai_levels(statement) != {key}:
            return None
    if check_ai_use(course, with_draft(plan, issue, drafts[level])):
        return None
    return {
        "draft": drafts[level],
        "check": "Draft re-checked: each of the four statements names exactly its own level ✓",
        "level": level,
        "level_reason": reason,
        "drafts": drafts,
    }


VALIDATORS = {
    "workload": validate_workload,
    "weightings": validate_weightings,
    "grade-criteria": validate_grade_criteria,
    "ai-use": validate_ai_use,
}


def check_answer(raw, issue, course, plan, plan_text):
    """The issue fields from one drafter answer, or None when the answer fails validation."""
    try:
        answer = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(answer, dict):
        return None
    quote = answer.get("quote", "")
    if not isinstance(quote, str) or quote not in plan_text:
        return None
    if quote:
        issue = issue | {"quote": quote}  # the drafter named the exact passage its draft replaces
    fields = VALIDATORS[issue["id"]](answer, course, plan, issue)
    return fields and {"quote": issue["quote"]} | fields


def check_vague_answer(raw, course, plan, plan_text):
    """One answer to the vague-criteria question: the AI issue, {} when the criteria are concrete,
    or None when the answer fails validation."""
    try:
        answer = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(answer, dict) or not isinstance(answer.get("vague"), bool):
        return None
    if not answer["vague"]:
        return {}
    quote, reasoning, draft = answer.get("quote"), answer.get("reasoning"), answer.get("draft")
    if not all(isinstance(x, str) and x.strip() for x in (quote, reasoning, draft)) or quote not in plan_text:
        return None
    # The quote must come from one of the grade criteria; that is the section the rewrite goes into.
    section = next((h for h in GRADE_SECTIONS if quote in plan["sections"].get(h, "")), None)
    if not section:
        return None
    issue = VAGUE_ISSUE | {"section": section, "quote": quote, "reasoning": reasoning}
    if check_grade_criteria(course, with_draft(plan, issue, draft)):
        return None
    return issue | {"draft": draft, "check": "Draft re-checked: the quoted text is in the plan, and the rewrite replaces it ✓"}


VAGUE_ISSUE = {
    "id": "vague-criteria",
    "severity": "should",
    "origin": "ai",
    "section": GRADE_SECTIONS[0],
    "mode": "replace",
    "title": "Grade criteria are vague",
    "quote": "",
    "why": "Students can't tell from these criteria what the grade asks of them, so grading can feel unfair.",
    "source": None,  # the AI's judgement, not a rule: the issue shows its reasoning instead
}


def judge_criteria(drafter, course_text, plan_text, course, plan):
    """The one AI judgement check: are the existing grade criteria concrete enough to grade by?
    Returns the AI issue (with a rewrite), None when they are, or an "AI check failed" issue."""
    if not any(h in plan["sections"] for h in GRADE_SECTIONS):
        return None  # nothing to judge; a missing grade is the grade-criteria rule's job
    for _ in range(ATTEMPTS):
        verdict = check_vague_answer(drafter.draft("vague-criteria", course_text, plan_text), course, plan, plan_text)
        if verdict is not None:
            return verdict or None
    return VAGUE_ISSUE | {"title": "Grade criteria couldn't be checked", "draft": None, "check": FAILED}


def add_draft(issue, drafter, course_text, plan_text, course, plan):
    """Ask the drafter for this issue's draft (one retry) and return the issue with "draft" and "check" set."""
    for _ in range(ATTEMPTS):
        fields = check_answer(drafter.draft(issue["id"], course_text, plan_text), issue, course, plan, plan_text)
        if fields:
            return issue | fields
    return issue | {"draft": None, "check": FAILED}
