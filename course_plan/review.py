"""The review orchestrator, test seam 1: review(course_text, plan_text) -> {"issues": [...], "passed": [...]}.

Steps today: parse, run the rules. Later steps (drafts, the judgement check, validation,
ordering) slot in after the rules.
"""

from course_plan.parser import parse_course, parse_plan
from course_plan.rules import CHECKS


def review(course_text, plan_text):
    course, plan = parse_course(course_text), parse_plan(plan_text)
    issues, passed = [], []
    for check in CHECKS:
        issue = check["rule"](course, plan)
        if issue:
            issues.append(issue)
        else:
            passed.append({"label": check["label"], "source": check["source"]})
    return {"issues": issues, "passed": passed}
