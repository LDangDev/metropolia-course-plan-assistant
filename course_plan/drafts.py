"""Draft validation: the rules check the AI.

For each issue whose id is in VALIDATORS, `review` asks the drafter for a draft and passes the
answer through `add_draft`. The answer is a JSON text. It is kept only when:
  1. it parses as a JSON object,
  2. its "quote" (the plan text the draft replaces; "" for none) appears verbatim in the plan,
  3. it passes the validator for its kind, which re-runs the rule it fixes on the plan with the
     draft put in.
A failed answer is retried once. If that fails too, the issue gets no draft and an
"AI check failed" line instead.

To add a draft kind: write `validate_<kind>(answer, submission, issue)` returning the issue fields
to add ({"draft", "check", ...}) or None when the answer fails, and add it to VALIDATORS under the
issue id. The drafters then need an answer for that kind.
"""

import json
import logging
from typing import NamedTuple

from course_plan.parser import GRADE_HEADINGS, missing_grades, parse_plan
from course_plan.revise import apply
from course_plan.rules import (
    AI_LEVELS,
    HOURS_PER_CREDIT,
    THRESHOLD_WORDS,
    ai_levels,
    check_ai_use,
    check_grade_criteria,
    check_weightings,
    check_workload,
    credits_of,
    make_issue,
    sentences,
    stated_hours,
    weightings,
)

log = logging.getLogger(__name__)

ATTEMPTS = 2  # the first try and one retry
FAILED = "AI check failed: the AI's draft didn't pass the rules twice, so no draft is shown. Please write this part yourself."


class Submission(NamedTuple):
    """What the teacher pasted and what the parser made of it: they travel together through the checks."""

    course_text: str
    plan_text: str
    course: dict
    plan: dict


def with_draft(plan_text, issue, draft):
    """The parsed plan with `draft` accepted: put in exactly as `apply` puts it into the revised plan,
    so the text the rules re-check is the text the teacher gets."""
    return parse_plan(apply(plan_text, [issue], {issue["id"]: {"action": "accept", "text": draft}})["text"])


def fails_recheck(rule, sub, issue, draft):
    """The issue `rule` finds in the plan once `draft` is put in (None when the draft fixes it)."""
    return rule(sub.course, with_draft(sub.plan_text, issue, draft))


def validate_workload(answer, sub, issue):
    draft = answer.get("draft")
    if not isinstance(draft, str) or fails_recheck(check_workload, sub, issue, draft):
        return None
    credits = credits_of(sub.course, sub.plan)
    within = f", within {credits * HOURS_PER_CREDIT:g} h ± 15%" if credits else ""
    return {"draft": draft, "check": f"Draft re-checked: {stated_hours(draft)} h{within} ✓"}


def validate_weightings(answer, sub, issue):
    draft = answer.get("draft")
    if issue["mode"] == "replace" and not answer.get("quote"):
        return None  # wrong percentages: without the quoted passage the draft would replace the whole section
    if not isinstance(draft, str) or fails_recheck(check_weightings, sub, issue, draft):
        return None
    if not any(THRESHOLD_WORDS.search(s) for s in sentences(draft)):
        return None  # the assessment guidance also asks for a passing threshold
    weights = weightings(draft)
    return {"draft": draft, "check": f"Draft re-checked: {' + '.join(map(str, weights))} = {sum(weights)}% ✓"}


def validate_grade_criteria(answer, sub, issue):
    """The answer gives "criteria": {"1": text, "3": text, ...}, one text for each missing grade."""
    criteria = answer.get("criteria")
    if not isinstance(criteria, dict):
        return None
    missing = missing_grades(sub.plan["sections"])
    texts = [criteria.get(grade) for grade in missing]
    if not all(isinstance(t, str) and t.strip() not in ("", "-") for t in texts):
        return None
    # The draft goes into the first missing section. Any further grades follow with their own
    # headings, so the revised plan reads (and parses) as one section per grade.
    draft = "\n\n".join([texts[0]] + [f"{h}\n{t}" for h, t in zip(list(missing.values())[1:], texts[1:])])
    if fails_recheck(check_grade_criteria, sub, issue, draft):
        return None
    return {"draft": draft, "check": "Draft re-checked: criteria for grades 1, 3 and 5 are present ✓"}


def validate_ai_use(answer, sub, issue):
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
    if fails_recheck(check_ai_use, sub, issue, drafts[level]):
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


def rejected(kind, reason):
    """Log why one drafter answer failed validation, and return None (a failed answer)."""
    log.warning("draft   %-15s rejected: %s", kind, reason)
    return None


def json_object(raw):
    """The drafter's answer as a dict, or None when it isn't a JSON object."""
    try:
        answer = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return answer if isinstance(answer, dict) else None


def check_answer(raw, issue, sub):
    """The issue fields from one drafter answer, or None when the answer fails validation."""
    answer = json_object(raw)
    if answer is None:
        return rejected(issue["id"], "not a JSON object")
    quote = answer.get("quote", "")
    if not isinstance(quote, str) or quote not in sub.plan_text:
        return rejected(issue["id"], "quote not found in the plan")
    if quote:
        issue = issue | {"quote": quote}  # the drafter named the exact passage its draft replaces
    fields = VALIDATORS[issue["id"]](answer, sub, issue)
    if not fields:
        return rejected(issue["id"], "the draft failed the rule re-check")
    return {"quote": issue["quote"]} | fields


def check_vague_answer(raw, sub):
    """One answer to the vague-criteria question: the AI issue, {} when the criteria are concrete,
    or None when the answer fails validation."""
    answer = json_object(raw)
    if answer is None or not isinstance(answer.get("vague"), bool):
        return rejected("vague-criteria", "not a JSON object with true/false \"vague\"")
    if not answer["vague"]:
        return {}
    quote, reasoning, draft = answer.get("quote"), answer.get("reasoning"), answer.get("draft")
    if not all(isinstance(x, str) and x.strip() for x in (quote, reasoning, draft)):
        return rejected("vague-criteria", "quote, reasoning or draft is missing")
    if quote not in sub.plan_text:
        return rejected("vague-criteria", "quote not found in the plan")
    # The quote must come from one of the grade criteria; that is the section the rewrite goes into.
    found = next(((g, h) for g, h in GRADE_HEADINGS.items() if quote in sub.plan["sections"].get(h, "")), None)
    if not found:
        return rejected("vague-criteria", "quote is not from the grade criteria")
    grade, section = found
    issue = VAGUE_ISSUE | {"section": section, "quote": quote, "reasoning": reasoning}
    if fails_recheck(check_grade_criteria, sub, issue, draft):
        return rejected("vague-criteria", "the draft failed the rule re-check")
    return issue | {
        "draft": draft,
        "check": f"Draft re-checked: the quote is copied exactly from the grade {grade} criteria, and grade {grade} still has criteria ✓. "
        "Whether the rewrite is concrete enough is the AI's judgement.",
    }


VAGUE_ISSUE = make_issue(
    id="vague-criteria",
    severity="should",
    origin="ai",
    section=GRADE_HEADINGS["1"],
    mode="replace",
    title="Grade criteria are vague",
    why="Students can't tell from these criteria what the grade asks of them, so grading can feel unfair.",
    source=None,  # the AI's judgement, not a rule: the issue shows its reasoning instead
)


def first_valid(kind, drafter, sub, check):
    """Ask the drafter for `kind` up to ATTEMPTS times. Returns (what `check` made of the first answer it
    accepted, the try number), or (None, None) after the last try. `check` returns None for a failed answer."""
    for attempt in range(1, ATTEMPTS + 1):
        result = check(drafter.draft(kind, sub.course_text, sub.plan_text))
        if result is not None:
            return result, attempt
    log.warning("draft   %-15s AI check failed after %d tries", kind, ATTEMPTS)
    return None, None


def judge_criteria(drafter, sub):
    """The one AI judgement check: are the existing grade criteria concrete enough to grade by?
    Returns the AI issue (with a rewrite), None when they are, or an "AI check failed" issue."""
    if not any(h in sub.plan["sections"] for h in GRADE_HEADINGS.values()):
        return None  # nothing to judge; a missing grade is the grade-criteria rule's job
    verdict, attempt = first_valid("vague-criteria", drafter, sub, lambda raw: check_vague_answer(raw, sub))
    if attempt is None:
        return VAGUE_ISSUE | {"title": "Grade criteria couldn't be checked", "draft": None, "check": FAILED}
    log.info("draft   %-15s accepted on try %d (%s)", "vague-criteria", attempt, "vague" if verdict else "concrete")
    return verdict or None


def add_draft(issue, drafter, sub):
    """Ask the drafter for this issue's draft (one retry) and return the issue with "draft" and "check" set."""
    fields, attempt = first_valid(issue["id"], drafter, sub, lambda raw: check_answer(raw, issue, sub))
    if attempt is None:
        return issue | {"draft": None, "check": FAILED}
    log.info("draft   %-15s accepted on try %d", issue["id"], attempt)
    return issue | fields
