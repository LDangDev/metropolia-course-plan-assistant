"""Seam 1, the revised-plan builder: apply(plan_text, issues, decisions) -> {"text", "parts"}."""

from course_plan.revise import apply

PLAN = """Test course
Implementation, spring 2027 · 5 cr · English

Learning Activities and AI Use
Weekly lectures and labs.

Student workload
Two weeks of lectures and assignments.

Assessment methods and criteria
Weekly assignments 40%, final project 40%, exam 30%. Grading scale 0–5.

Exam dates and retake possibilities
Exam in week 7.
"""

AI_USE = {
    "id": "ai-use", "section": "Learning Activities and AI Use", "mode": "append", "quote": "",
    "draft": "AI use is allowed, must be reported in each assignment.",
}
WORKLOAD = {
    "id": "workload", "section": "Student workload", "mode": "replace",
    "quote": "Two weeks of lectures and assignments.",
    "draft": "Total workload 135 h (5 cr × 27 h).",
}
WEIGHTINGS = {
    "id": "weightings", "section": "Assessment methods and criteria", "mode": "replace",
    "quote": "Weekly assignments 40%, final project 40%, exam 30%.",
    "draft": "Weekly assignments 30%, final project 50%, exam 20%.",
}
CREDITS = {"id": "credits", "section": "Credits", "mode": "replace", "quote": "Implementation, spring 2027 · 5 cr · English"}


def ai_text(revised):
    return [part["text"] for part in revised["parts"] if part["ai"]]


def test_accept_in_append_mode_adds_the_draft_after_the_section_text():
    revised = apply(PLAN, [AI_USE], {"ai-use": {"action": "accept"}})

    assert "Learning Activities and AI Use\nWeekly lectures and labs.\nAI use is allowed, must be reported in each assignment.\n\nStudent workload" in revised["text"]
    assert ai_text(revised) == ["AI use is allowed, must be reported in each assignment."]


def test_accept_in_replace_mode_swaps_the_quoted_passage_for_the_draft():
    revised = apply(PLAN, [WEIGHTINGS], {"weightings": {"action": "accept"}})

    assert "Assessment methods and criteria\nWeekly assignments 30%, final project 50%, exam 20%. Grading scale 0–5.\n" in revised["text"]
    assert "40%" not in revised["text"]
    assert ai_text(revised) == ["Weekly assignments 30%, final project 50%, exam 20%."]


def test_edit_puts_the_teachers_text_in_place_of_the_draft():
    edited = "Total workload 135 h: lectures 20 h, project 115 h."
    revised = apply(PLAN, [WORKLOAD], {"workload": {"action": "edit", "text": edited}})

    assert "Student workload\nTotal workload 135 h: lectures 20 h, project 115 h.\n\nAssessment" in revised["text"]
    assert "Two weeks" not in revised["text"]
    assert "(5 cr × 27 h)" not in revised["text"]
    assert ai_text(revised) == [edited]


def test_reject_leaves_the_draft_out_and_the_plan_unchanged():
    revised = apply(PLAN, [AI_USE, WORKLOAD], {"ai-use": {"action": "reject"}, "workload": {"action": "reject"}})

    assert revised["text"] == PLAN
    assert ai_text(revised) == []


def test_a_dash_section_is_replaced_by_the_draft_even_in_append_mode():
    plan = PLAN.replace("Weekly lectures and labs.", "-")
    revised = apply(plan, [AI_USE], {"ai-use": {"action": "accept"}})

    assert "Learning Activities and AI Use\nAI use is allowed, must be reported in each assignment.\n\nStudent workload" in revised["text"]


def test_a_missing_section_is_added_with_its_heading_in_the_plans_order():
    plan = PLAN.replace("Learning Activities and AI Use\nWeekly lectures and labs.\n\n", "")
    revised = apply(plan, [AI_USE], {"ai-use": {"action": "accept"}})

    assert "English\n\nLearning Activities and AI Use\nAI use is allowed, must be reported in each assignment.\n\nStudent workload\n" in revised["text"]
    assert ai_text(revised) == ["AI use is allowed, must be reported in each assignment."]


def test_a_mix_of_decisions_marks_exactly_the_accepted_and_edited_text_as_ai():
    discussed = {
        "id": "criteria-discussed", "section": "Assessment methods and criteria", "mode": "append", "quote": "",
        "draft": "The criteria are discussed in the first lecture.",
    }
    issues = [AI_USE, WORKLOAD, WEIGHTINGS, discussed, CREDITS]
    decisions = {
        "ai-use": {"action": "accept", "text": "AI use is not allowed in this course."},  # the level the teacher picked
        "workload": {"action": "reject"},
        "weightings": {"action": "accept"},
        "criteria-discussed": {"action": "edit", "text": "We discuss the criteria in week 1."},
        "credits": {"action": "seen"},
    }

    revised = apply(PLAN, issues, decisions)

    assert revised["text"] == """Test course
Implementation, spring 2027 · 5 cr · English

Learning Activities and AI Use
Weekly lectures and labs.
AI use is not allowed in this course.

Student workload
Two weeks of lectures and assignments.

Assessment methods and criteria
Weekly assignments 30%, final project 50%, exam 20%. Grading scale 0–5.
We discuss the criteria in week 1.

Exam dates and retake possibilities
Exam in week 7.
"""
    assert ai_text(revised) == [
        "AI use is not allowed in this course.",
        "Weekly assignments 30%, final project 50%, exam 20%.",
        "We discuss the criteria in week 1.",
    ]


def test_a_missing_last_section_is_added_at_the_end():
    plan = "Test course\n\nStudent workload\n135 h in total."
    issue = {"id": "dates", "section": "Exam dates and retake possibilities", "mode": "append", "quote": "", "draft": "Exam in week 7."}

    revised = apply(plan, [issue], {"dates": {"action": "accept"}})

    assert revised["text"] == "Test course\n\nStudent workload\n135 h in total.\n\nExam dates and retake possibilities\nExam in week 7.\n"


def test_replace_with_no_quote_swaps_the_whole_section_text():
    issue = WEIGHTINGS | {"quote": ""}
    revised = apply(PLAN, [issue], {"weightings": {"action": "accept"}})

    assert "Assessment methods and criteria\nWeekly assignments 30%, final project 50%, exam 20%.\n\nExam dates" in revised["text"]
    assert "Grading scale" not in revised["text"]
