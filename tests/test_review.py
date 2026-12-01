"""Seam 1: the plan review core. Give `review` a course and a plan, assert on what it returns."""

from course_plan.review import review

STUDY_GUIDELINES = "https://opiskelijan.metropolia.fi/en/guidelines-and-practises/rules-and-regulations/study-guidelines"

COURSE = """Credits
5 cr

Objective
The student learns to make clear charts.

Content
Chart types, colour, Python.
"""


def plan_with_workload(workload):
    """A 5 cr plan whose "Student workload" section holds `workload` (None drops the section)."""
    workload_section = "" if workload is None else f"Student workload\n{workload}\n\n"
    return f"""Test course
Implementation, spring 2027 · 5 cr · English

Learning outcomes
The student can build a bar chart.

{workload_section}Assessment methods and criteria
Weekly assignments and an exam.
"""


def workload_issues(plan_text):
    return [i for i in review(COURSE, plan_text)["issues"] if i["id"] == "workload"]


def test_no_hours_is_a_must_fix_citing_study_guidelines_13():
    [issue] = workload_issues(plan_with_workload("Two weeks of lectures and assignments."))

    assert issue["severity"] == "must"
    assert issue["origin"] == "rule"
    assert issue["section"] == "Student workload"
    assert issue["quote"] == "Two weeks of lectures and assignments."
    assert "135" in issue["why"]
    assert issue["source"] == {"label": "Study Guidelines §13: 1 credit = 27 hours", "url": STUDY_GUIDELINES}


def test_115_hours_is_within_tolerance_and_listed_as_passed():
    result = review(COURSE, plan_with_workload("Lectures 40 h, assignments 75 h."))

    assert [i for i in result["issues"] if i["id"] == "workload"] == []
    assert any(p["source"]["label"].startswith("Study Guidelines §13") for p in result["passed"])


def test_155_hours_is_within_tolerance():
    assert workload_issues(plan_with_workload("Total workload 155 hours.")) == []


def test_hours_outside_tolerance_are_a_should_fix():
    [issue] = workload_issues(plan_with_workload("Total workload 160 h: lectures 60 h, project 100 h."))

    assert issue["severity"] == "should"
    assert "160 h" in issue["why"]
    assert issue["source"]["url"] == STUDY_GUIDELINES


def test_too_few_hours_are_a_should_fix():
    [issue] = workload_issues(plan_with_workload("Lectures 20 h, assignments 60 h."))

    assert issue["severity"] == "should"
    assert "80 h" in issue["why"]


def test_missing_workload_section_is_a_must_fix():
    [issue] = workload_issues(plan_with_workload(None))

    assert issue["severity"] == "must"
    assert issue["quote"] == ""


def test_workload_of_just_a_dash_counts_as_missing():
    [issue] = workload_issues(plan_with_workload("-"))

    assert issue["severity"] == "must"


def test_headings_match_ignoring_case_and_whitespace():
    plan = plan_with_workload("Total workload 135 h.").replace("Student workload", "  STUDENT WORKLOAD  ")

    assert workload_issues(plan) == []


def test_credits_come_from_the_plan_header_when_the_course_has_none():
    plan = plan_with_workload("Total workload 81 h.").replace("5 cr", "3 cr")

    assert review("", plan)["issues"] == []
