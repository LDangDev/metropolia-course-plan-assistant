"""Split pasted plain text into sections by Metropolia's real headings.

A heading is a line that equals one of the known headings, ignoring case and surrounding
whitespace. A section's text is everything up to the next heading. A section that is
absent, empty or just "-" is left out of the result, so callers treat it as missing.
"""

import re

LEARNING_OUTCOMES = "Learning outcomes"
CONTENT = "Content"
AI_USE = "Learning Activities and AI Use"
WORKLOAD = "Student workload"
ASSESSMENT = "Assessment methods and criteria"
GRADE_HEADINGS = {  # grade -> its criteria heading
    "1": "Assessment criteria, satisfactory (1)",
    "3": "Assessment criteria, good (3)",
    "5": "Assessment criteria, excellent (5)",
}
APPROVED_FAILED = "Assessment criteria, approved/failed"
EXAM_DATES = "Exam dates and retake possibilities"

PLAN_HEADINGS = [
    LEARNING_OUTCOMES,
    CONTENT,
    AI_USE,
    WORKLOAD,
    ASSESSMENT,
    *GRADE_HEADINGS.values(),
    APPROVED_FAILED,
    EXAM_DATES,
]

CREDITS_HEADING = "Credits"  # the course description's credits section
COURSE_HEADINGS = [CREDITS_HEADING, "Objective", "Content"]

CREDITS = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:cr|credits?|op)\b", re.IGNORECASE)


def heading_of(line, headings):
    """The heading in `headings` that `line` equals, ignoring case and surrounding whitespace, or None."""
    key = line.strip().lower()
    return next((h for h in headings if h.lower() == key), None)


def split_sections(text, headings):
    """Return (header, sections): the text before the first heading, and {heading: text}."""
    header, sections, current = [], {}, None
    for line in text.splitlines():
        heading = heading_of(line, headings)
        if heading:
            current = heading
            sections[current] = []
        elif current:
            sections[current].append(line)
        else:
            header.append(line)
    sections = {h: "\n".join(lines).strip() for h, lines in sections.items()}
    sections = {h: t for h, t in sections.items() if t not in ("", "-")}
    return "\n".join(header).strip(), sections


def read_credits(text):
    """The first credit count in `text`, e.g. 5 from "Implementation, spring 2027 · 5 cr". None if absent."""
    match = CREDITS.search(text or "")
    return float(match.group(1).replace(",", ".")) if match else None


def parse_course(text):
    _, sections = split_sections(text, COURSE_HEADINGS)
    return {"credits": read_credits(sections.get(CREDITS_HEADING)), "sections": sections}


def missing_grades(sections):
    """{grade: heading} for each of the grade criteria sections that `sections` lacks."""
    return {grade: h for grade, h in GRADE_HEADINGS.items() if h not in sections}


def parse_plan(text):
    header, sections = split_sections(text, PLAN_HEADINGS)
    return {"header": header, "credits": read_credits(header), "sections": sections}
