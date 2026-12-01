"""The review orchestrator, test seam 1: review(course_text, plan_text) -> {"issues": [...], "passed": [...]}.

Steps today: parse, run the rules, order the issues. Later steps (drafts, the judgement check,
validation) slot in between the rules and the ordering.
"""

from course_plan.parser import parse_course, parse_plan
from course_plan.rules import CHECKS

SEVERITY_ORDER = {"must": 0, "should": 1, "suggestion": 2}


def order(issues):
    """AI-use first (the most common gap), then must fix, should fix, suggestion. Ties keep the CHECKS order."""
    return sorted(issues, key=lambda issue: (issue["id"] != "ai-use", SEVERITY_ORDER[issue["severity"]]))


def review(course_text, plan_text):
    course, plan = parse_course(course_text), parse_plan(plan_text)
    issues, passed = [], []
    for check in CHECKS:
        issue = check["rule"](course, plan)
        if issue:
            issues.append(issue)
        else:
            passed.append({"label": check["label"], "source": check["source"]})
    return {"issues": order(issues), "passed": passed}
