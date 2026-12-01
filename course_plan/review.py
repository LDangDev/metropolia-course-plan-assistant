"""The review orchestrator, test seam 1: review(course_text, plan_text, drafter) -> {"issues": [...], "passed": [...]}.

Steps today: parse, run the rules, ask the drafter for a validated draft for each issue that has
a draft kind (course_plan/drafts.py), run the AI judgement check on the grade criteria, order the issues.
"""

from course_plan.parser import parse_course, parse_plan
from course_plan.drafts import VALIDATORS, Submission, add_draft, judge_criteria
from course_plan.rules import CHECKS

SEVERITY_ORDER = {"must": 0, "should": 1, "suggestion": 2}


def order(issues):
    """AI-use first (the most common gap), then must fix, should fix, suggestion. Ties keep the CHECKS order."""
    return sorted(issues, key=lambda issue: (issue["id"] != "ai-use", SEVERITY_ORDER[issue["severity"]]))


def review(course_text, plan_text, drafter=None):
    """Without a drafter, only the rules run (no drafts are requested)."""
    course, plan = parse_course(course_text), parse_plan(plan_text)
    submission = Submission(course_text, plan_text, course, plan)
    issues, passed = [], []
    for check in CHECKS:
        issue = check["rule"](course, plan)
        if not issue:
            passed.append({"label": check["label"], "source": check["source"]})
        elif drafter and issue["id"] in VALIDATORS:
            issues.append(add_draft(issue, drafter, submission))
        else:
            issues.append(issue)  # a flag only: no draft kind for it (exam dates, credits, ...)
    vague = drafter and judge_criteria(drafter, submission)
    if vague:
        issues.append(vague)
    return {"issues": order(issues), "passed": passed}
