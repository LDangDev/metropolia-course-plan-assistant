"""Rule checks: plain functions over the parsed course and plan.

Each rule takes (course, plan) as returned by the parser and returns an issue dict
(shape: see the spec's "Issue shape") or None when the plan passes.
CHECKS lists every rule with the label and source shown on the input page and in "passed checks".
"""

import re
from functools import partial

from course_plan.parser import (
    AI_USE,
    APPROVED_FAILED,
    ASSESSMENT,
    CONTENT,
    CREDITS_HEADING,
    EXAM_DATES,
    LEARNING_OUTCOMES,
    WORKLOAD,
    missing_grades,
    read_credits,
)

SOURCES = {
    "study_13": {
        "label": "Study Guidelines §13: 1 credit = 27 hours",
        "url": "https://opiskelijan.metropolia.fi/en/guidelines-and-practises/rules-and-regulations/study-guidelines",
    },
    "assessment": {
        "label": "Assessment guidance: weightings and passing threshold",
        "url": "https://opiskelijan.metropolia.fi/en/guidelines-and-practises/assessment",
    },
    "ai": {
        "label": "AI guidelines: each course sets its level of AI use",
        "url": "https://opiskelijan.metropolia.fi/en/guidelines-and-practises/rules-and-regulations/guidelines-for-the-use-of-ai",
    },
    "degree_27": {
        "label": "Degree Regulations §27: assessment criteria belong in the implementation plan",
        "url": "https://opiskelijan.metropolia.fi/en/guidelines-and-practises/rules-and-regulations/degree-regulations",
    },
}

def make_issue(*, id, severity, section, mode, title, why, source, quote="", origin="rule"):
    """One issue dict (the spec's "Issue shape"). Drafts add "draft" and "check" later."""
    return {"id": id, "severity": severity, "origin": origin, "section": section, "mode": mode,
            "title": title, "quote": quote, "why": why, "source": source}


HOURS_PER_CREDIT = 27
TOLERANCE = 0.15  # working default from the spec: stated hours may be within ±15% of credits × 27

HOURS = re.compile(r"(\d+)\s*(?:h|hours?|hrs?)\b", re.IGNORECASE)
TOTAL_HOURS = re.compile(r"total\D*?(\d+)\s*(?:h|hours?|hrs?)\b", re.IGNORECASE)


def credits_of(course, plan):
    """The course's credits: the course description's, else the plan header's (None if neither gives any)."""
    return course["credits"] or plan["credits"]


def stated_hours(text):
    """Hours stated in a workload text: the total if one is given, else the sum of all hour figures."""
    total = TOTAL_HOURS.search(text)
    if total:
        return int(total.group(1))
    figures = [int(n) for n in HOURS.findall(text)]
    return sum(figures) if figures else None


def check_workload(course, plan):
    credits = credits_of(course, plan)
    text = plan["sections"].get(WORKLOAD, "")
    hours = stated_hours(text)
    new_issue = partial(make_issue, id="workload", section=WORKLOAD, mode="replace", quote=text, source=SOURCES["study_13"])
    course_size = ""  # stays empty when there are no credits anywhere
    if credits:
        expected = credits * HOURS_PER_CREDIT
        course_size = f"A {credits:g} cr course is {credits:g} × {HOURS_PER_CREDIT} = {expected:g} hours of student work. "
    if hours is None:
        return new_issue(
            severity="must",
            title="Workload has no hours",
            why=f"{course_size}The plan gives no hours, so students can't plan their time.",
        )
    if not credits:
        return None  # hours are stated, but there is nothing to compare them against
    if abs(hours - expected) > TOLERANCE * expected:
        low, high = round(expected * (1 - TOLERANCE)), round(expected * (1 + TOLERANCE))
        return new_issue(
            severity="should",
            title="Workload doesn't match the credits",
            why=f"{course_size}The plan states {hours} h, outside the accepted {low}–{high} h (± 15%).",
        )
    return None


# Sections every plan must fill. Workload, AI use and the grade criteria have their own rules,
# so they are left out here to avoid reporting the same gap twice.
REQUIRED_SECTIONS = [LEARNING_OUTCOMES, CONTENT, ASSESSMENT, EXAM_DATES]


def check_required_sections(course, plan):
    missing = [h for h in REQUIRED_SECTIONS if h not in plan["sections"]]
    if not missing:
        return None
    return make_issue(
        id="sections",
        severity="must",
        section=missing[0],
        mode="append",
        title="Required section missing: " + ", ".join(missing),
        why="Students rely on every section of the plan. These are missing or just \"-\": " + ", ".join(missing) + ".",
        source=SOURCES["degree_27"],
    )


def check_grade_criteria(course, plan):
    sections = plan["sections"]
    approved_failed = sections.get(APPROVED_FAILED, "")
    if approved_failed and not re.search(r"\bnot used\b", approved_failed, re.IGNORECASE):
        return None  # a pass/fail course needs no criteria for 1, 3 and 5
    missing = missing_grades(sections)
    if not missing:
        return None
    grades = ", ".join(missing)
    return make_issue(
        id="grade-criteria",
        severity="must",
        section=next(iter(missing.values())),
        mode="append",
        title=f"Grade criteria missing for grade {grades}",
        why=f"Students need to know what each grade asks of them. The plan has no criteria for grade {grades}.",
        source=SOURCES["degree_27"],
    )


PERCENT = re.compile(r"(\d+)\s*%")
THRESHOLD_WORDS = re.compile(r"pass|threshold|minimum|at least", re.IGNORECASE)


def sentences(text):
    """Split text into sentences and lines, roughly: enough to look for words that belong together."""
    return [s for s in re.split(r"(?<=[.!?])\s+|\n", text) if s.strip()]


def weightings(text):
    """The weighting percentages in an assessment text, leaving out passing thresholds ("To pass, at least 50%"):
    in each sentence, only the percentages before a threshold word count ("Exam 40%, project 60%, both must be passed")."""
    found = []
    for sentence in sentences(text):
        threshold = THRESHOLD_WORDS.search(sentence)
        found += [int(n) for n in PERCENT.findall(sentence[: threshold.start()] if threshold else sentence)]
    return found


def check_weightings(course, plan):
    text = plan["sections"].get(ASSESSMENT)
    if not text:
        return None  # no assessed parts listed; the required-sections rule reports the missing section
    new_issue = partial(
        make_issue, id="weightings", severity="must", section=ASSESSMENT, quote=text, source=SOURCES["assessment"]
    )
    weights = weightings(text)
    if not weights:
        return new_issue(
            mode="append",
            title="Assessed parts have no weightings",
            why="The plan lists what is assessed but not how much each part counts, so students can't tell how their grade is calculated.",
        )
    if sum(weights) != 100:
        return new_issue(
            mode="replace",  # the draft replaces the wrong weightings instead of adding a second set
            title="Weightings don't add up to 100%",
            why=f"The weightings add up to {' + '.join(map(str, weights))} = {sum(weights)}%, not 100%.",
        )
    return None


# Metropolia's four AI-use levels, keyed as in the issue shape's "drafts".
AI_LEVELS = {
    "not_allowed": "Not allowed",
    "report": "Allowed, must be reported",
    "free": "Allowed",
    "required": "Required",
}
# Short hints under each level in the results page's level picker.
AI_LEVEL_HINTS = {
    "not_allowed": "Students may not use AI",
    "report": "Use it and say how",
    "free": "No need to report",
    "required": "AI is part of the tasks",
}
MENTIONS_AI = re.compile(r"\bAI\b|[Aa]rtificial intelligence|\b(?i:chatgpt|copilot|gemini|claude|language models?|llms?)\b")
MUST_REPORT = re.compile(r"must (?:be )?report|required to report")


def ai_levels(text):
    """The AI-use levels named in `text`: one per sentence that mentions AI, checked from most to least specific."""
    found = set()
    for sentence in sentences(text):
        if not MENTIONS_AI.search(sentence):
            continue
        lower = sentence.lower()
        if "not allowed" in lower:
            found.add("not_allowed")
        elif MUST_REPORT.search(lower):  # before "required": "required to report" is the report level
            found.add("report")
        elif "required" in lower and "not required" not in lower:  # "AI is not required" names no level
            found.add("required")
        elif "allowed" in lower:
            found.add("free")
    return found


def check_ai_use(course, plan):
    text = plan["sections"].get(AI_USE, "")
    levels = ai_levels(text)
    if len(levels) == 1:
        return None
    return make_issue(
        id="ai-use",
        severity="must",
        section=AI_USE,
        mode="append",
        title="More than one AI-use level" if levels else "No AI-use level",
        quote=text,
        why=("The plan names more than one AI-use level, so students can't tell which one applies. " if levels
             else "The plan doesn't say whether students may use AI. Without a rule, a student can commit misconduct by accident. ")
        + "Name one level: " + " / ".join(level.lower() for level in AI_LEVELS.values()) + ".",
        source=SOURCES["ai"],
    )


def check_credits(course, plan):
    if course["credits"] is None or plan["credits"] is None or course["credits"] == plan["credits"]:
        return None
    header_line = next((line for line in plan["header"].splitlines() if read_credits(line)), "")
    return make_issue(
        id="credits",
        severity="must",
        section=CREDITS_HEADING,
        mode="replace",
        title="Credits don't match the course",
        quote=header_line,
        why=f"The course description gives {course['credits']:g} cr but the implementation gives {plan['credits']:g} cr. "
        "Only you know which is right, so there is no draft for this one.",
        source=SOURCES["study_13"],
    )


DISCUSSED = re.compile(r"discuss|go(?:es)? through|introduc", re.IGNORECASE)


def check_criteria_discussed(course, plan):
    """Degree Regulations §27: the criteria are discussed with students at the start. Look for a sentence saying so."""
    for text in plan["sections"].values():
        for sentence in sentences(text):
            if "criteri" in sentence.lower() and DISCUSSED.search(sentence):
                return None
    return make_issue(
        id="criteria-discussed",
        severity="suggestion",
        section=ASSESSMENT,
        mode="append",
        title="Say when the criteria are discussed",
        why="The assessment criteria should be discussed with students at the start of the course. "
        "One sentence saying when tells students they can ask about them.",
        source=SOURCES["degree_27"],
    )


CHECKS = [
    {"rule": check_workload, "label": "Workload hours stated, about credits × 27 (± 15%)", "source": SOURCES["study_13"]},
    {"rule": check_required_sections, "label": "Required sections filled in", "source": SOURCES["degree_27"]},
    {"rule": check_grade_criteria, "label": "Grade criteria for 1, 3 and 5 (or approved/failed)", "source": SOURCES["degree_27"]},
    {"rule": check_weightings, "label": "Weightings of the assessed parts, summing to 100%", "source": SOURCES["assessment"]},
    {"rule": check_ai_use, "label": "An AI-use level named", "source": SOURCES["ai"]},
    {"rule": check_credits, "label": "Credits match the course description", "source": SOURCES["study_13"]},
    {"rule": check_criteria_discussed, "label": "Says when the criteria are discussed", "source": SOURCES["degree_27"]},
]
