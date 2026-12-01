"""Rule checks: plain functions over the parsed course and plan.

Each rule takes (course, plan) as returned by the parser and returns an issue dict
(shape: see the spec's "Issue shape") or None when the plan passes.
CHECKS lists every rule with the label and source shown on the input page and in "passed checks".
"""

import re

SOURCES = {
    "study_13": {
        "label": "Study Guidelines §13: 1 credit = 27 hours",
        "url": "https://opiskelijan.metropolia.fi/en/guidelines-and-practises/rules-and-regulations/study-guidelines",
    },
}

HOURS_PER_CREDIT = 27
TOLERANCE = 0.15  # working default from the spec: stated hours may be within ±15% of credits × 27

HOURS = re.compile(r"(\d+)\s*(?:h|hours?|hrs?)\b", re.IGNORECASE)
TOTAL_HOURS = re.compile(r"total\D*?(\d+)\s*(?:h|hours?|hrs?)\b", re.IGNORECASE)


def stated_hours(text):
    """Hours stated in a workload text: the total if one is given, else the sum of all hour figures."""
    total = TOTAL_HOURS.search(text)
    if total:
        return int(total.group(1))
    figures = [int(n) for n in HOURS.findall(text)]
    return sum(figures) if figures else None


def check_workload(course, plan):
    credits = course["credits"] or plan["credits"]
    text = plan["sections"].get("Student workload", "")
    hours = stated_hours(text)
    issue = {
        "id": "workload",
        "origin": "rule",
        "section": "Student workload",
        "mode": "replace",
        "quote": text,
        "source": SOURCES["study_13"],
    }
    if credits is None:
        return None  # nothing to compare against; the credits rule reports missing credits
    expected = credits * HOURS_PER_CREDIT
    course_size = f"A {credits:g} cr course is {credits:g} × {HOURS_PER_CREDIT} = {expected:g} hours of student work."
    if hours is None:
        return issue | {
            "severity": "must",
            "title": "Workload has no hours",
            "why": f"{course_size} The plan gives no hours, so students can't plan their time.",
        }
    if abs(hours - expected) > TOLERANCE * expected:
        low, high = round(expected * (1 - TOLERANCE)), round(expected * (1 + TOLERANCE))
        return issue | {
            "severity": "should",
            "title": "Workload doesn't match the credits",
            "why": f"{course_size} The plan states {hours} h, outside the accepted {low}–{high} h (± 15%).",
        }
    return None


CHECKS = [
    {"rule": check_workload, "label": "Workload hours stated, about credits × 27 (± 15%)", "source": SOURCES["study_13"]},
]
