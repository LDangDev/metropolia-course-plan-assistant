"""Seam 1, drafts: `review` with a fake drafter that returns scripted answers."""

import json

from course_plan.drafter import MockDrafter
from course_plan.example import EXAMPLE_COURSE, EXAMPLE_PLAN
from course_plan.review import review
from course_plan.revise import apply

COURSE = """Credits
5 cr
"""

PLAN = """Test course
Implementation, spring 2027 · 5 cr · English

Learning outcomes
The student can build a bar chart.

Content
Chart types, colour, Python.

Learning Activities and AI Use
Weekly lectures and labs. AI use is allowed, must be reported in each assignment.

Student workload
Two weeks of lectures and assignments.

Assessment methods and criteria
Weekly assignments, a final project and an exam. The criteria are discussed in the first lecture.

Assessment criteria, satisfactory (1)
The student builds a basic chart with help.

Assessment criteria, good (3)
The student builds clear charts on their own.

Assessment criteria, excellent (5)
The student builds polished, accessible charts and justifies every choice.

Exam dates and retake possibilities
Exam in week 7. One retake in week 9.
"""

GOOD_WORKLOAD = json.dumps({
    "quote": "Two weeks of lectures and assignments.",
    "draft": "Total workload 135 h (5 cr × 27 h): lectures 14 h, labs 28 h, weekly assignments 40 h, final project 45 h, exam and revision 8 h.",
})
GOOD_WEIGHTINGS = json.dumps({
    "quote": "",
    "draft": "Weekly assignments 30%, final project 50%, exam 20%. To pass, you need at least 50% of the total points.",
})

CONCRETE = json.dumps({"vague": False})


class FakeDrafter:
    """Returns scripted answers per draft kind, in order, and records every request."""

    is_mock = False

    def __init__(self, **answers):
        self.answers = {kind: list(scripted) for kind, scripted in answers.items()}
        self.requests = []

    def draft(self, kind, course_text, plan_text):
        self.requests.append(kind)
        if kind == "vague-criteria" and kind not in self.answers:
            return CONCRETE  # most tests aren't about the judgement check
        return self.answers[kind].pop(0)


def issue(result, issue_id):
    [found] = [i for i in result["issues"] if i["id"] == issue_id]
    return found


def test_a_good_workload_draft_is_kept_with_its_recheck_line():
    drafter = FakeDrafter(workload=[GOOD_WORKLOAD], weightings=[GOOD_WEIGHTINGS])

    workload = issue(review(COURSE, PLAN, drafter), "workload")

    assert workload["draft"].startswith("Total workload 135 h")
    assert workload["mode"] == "replace"
    assert workload["check"] == "Draft re-checked: 135 h, within 135 h ± 15% ✓"


def test_a_good_weightings_draft_is_kept_with_its_recheck_line():
    drafter = FakeDrafter(workload=[GOOD_WORKLOAD], weightings=[GOOD_WEIGHTINGS])

    weightings = issue(review(COURSE, PLAN, drafter), "weightings")

    assert weightings["draft"].startswith("Weekly assignments 30%")
    assert weightings["mode"] == "append"
    assert weightings["check"] == "Draft re-checked: 30 + 50 + 20 = 100% ✓"


FAILED = "AI check failed"


def test_malformed_json_is_retried_once_then_ai_check_failed():
    drafter = FakeDrafter(workload=["Sure! Here is your workload:", '{"draft": '], weightings=[GOOD_WEIGHTINGS])

    workload = issue(review(COURSE, PLAN, drafter), "workload")

    assert drafter.requests.count("workload") == 2
    assert workload["draft"] is None
    assert workload["check"].startswith(FAILED)


def test_a_good_answer_on_the_retry_is_kept():
    drafter = FakeDrafter(workload=["not json", GOOD_WORKLOAD], weightings=[GOOD_WEIGHTINGS])

    workload = issue(review(COURSE, PLAN, drafter), "workload")

    assert workload["draft"].startswith("Total workload 135 h")


def test_a_quote_not_found_in_the_plan_is_rejected():
    invented = json.dumps({"quote": "Three weeks of lectures.", "draft": json.loads(GOOD_WORKLOAD)["draft"]})
    drafter = FakeDrafter(workload=[invented, invented], weightings=[GOOD_WEIGHTINGS])

    workload = issue(review(COURSE, PLAN, drafter), "workload")

    assert workload["draft"] is None
    assert workload["check"].startswith(FAILED)


def test_the_log_says_why_each_try_was_rejected(caplog):
    invented = json.dumps({"quote": "Three weeks of lectures.", "draft": "Total workload 135 h."})
    drafter = FakeDrafter(workload=["not json", invented], weightings=["not json", GOOD_WEIGHTINGS])

    with caplog.at_level("INFO"):
        review(COURSE, PLAN, drafter)

    assert "draft   workload        rejected: not a JSON object" in caplog.text
    assert "draft   workload        rejected: quote not found in the plan" in caplog.text
    assert "draft   workload        AI check failed after 2 tries" in caplog.text
    assert "draft   weightings      accepted on try 2" in caplog.text


def test_drafted_hours_outside_the_tolerance_are_rejected():
    too_many = json.dumps({"quote": "Two weeks of lectures and assignments.", "draft": "Total workload 200 h: lectures 100 h, project 100 h."})
    drafter = FakeDrafter(workload=[too_many, too_many], weightings=[GOOD_WEIGHTINGS])

    workload = issue(review(COURSE, PLAN, drafter), "workload")

    assert workload["draft"] is None
    assert workload["check"].startswith(FAILED)


def test_drafted_weightings_not_summing_to_100_are_rejected():
    ninety = json.dumps({"quote": "", "draft": "Weekly assignments 30%, final project 40%, exam 20%. To pass, you need at least 50% of the points."})
    drafter = FakeDrafter(workload=[GOOD_WORKLOAD], weightings=[ninety, ninety])

    weightings = issue(review(COURSE, PLAN, drafter), "weightings")

    assert drafter.requests.count("weightings") == 2
    assert weightings["draft"] is None
    assert weightings["check"].startswith(FAILED)


def test_drafted_weightings_without_a_passing_threshold_are_rejected():
    no_threshold = json.dumps({"quote": "", "draft": "Weekly assignments 30%, final project 50%, exam 20%."})
    drafter = FakeDrafter(workload=[GOOD_WORKLOAD], weightings=[no_threshold, no_threshold])

    assert issue(review(COURSE, PLAN, drafter), "weightings")["draft"] is None


def test_weightings_that_dont_add_up_are_replaced_by_the_draft():
    plan = PLAN.replace("Weekly assignments, a final project and an exam.", "Weekly assignments 30%, final project 40%, exam 20%.")
    fixed = json.dumps({
        "quote": "Weekly assignments 30%, final project 40%, exam 20%.",
        "draft": "Weekly assignments 30%, final project 50%, exam 20%. To pass, you need at least 50% of the points.",
    })
    drafter = FakeDrafter(workload=[GOOD_WORKLOAD], weightings=[fixed])

    weightings = issue(review(COURSE, plan, drafter), "weightings")

    assert weightings["mode"] == "replace"
    assert weightings["quote"] == "Weekly assignments 30%, final project 40%, exam 20%."
    assert weightings["check"] == "Draft re-checked: 30 + 50 + 20 = 100% ✓"


def test_wrong_weightings_need_a_quote_so_accepting_the_draft_keeps_the_rest_of_the_section():
    # An empty quote would replace the whole section, dropping "The criteria are discussed ...".
    plan = PLAN.replace("Weekly assignments, a final project and an exam.", "Weekly assignments 30%, final project 40%, exam 20%.")
    no_quote = json.dumps({"quote": "", "draft": json.loads(GOOD_WEIGHTINGS)["draft"]})
    quoted = json.dumps({"quote": "Weekly assignments 30%, final project 40%, exam 20%.", "draft": json.loads(GOOD_WEIGHTINGS)["draft"]})
    drafter = FakeDrafter(workload=[GOOD_WORKLOAD], weightings=[no_quote, quoted])

    weightings = issue(review(COURSE, plan, drafter), "weightings")
    revised = apply(plan, [weightings], {"weightings": {"action": "accept"}})["text"]

    assert drafter.requests.count("weightings") == 2
    assert "The criteria are discussed in the first lecture." in revised
    assert "exam 20%. To pass" in revised


def test_no_draft_is_requested_for_exam_dates_or_credits():
    plan = PLAN.replace("5 cr", "3 cr").replace("Exam in week 7. One retake in week 9.", "-")
    drafter = FakeDrafter(workload=[GOOD_WORKLOAD], weightings=[GOOD_WEIGHTINGS])

    result = review(COURSE, plan, drafter)

    assert sorted(set(drafter.requests)) == ["vague-criteria", "weightings", "workload"]
    for flag in (issue(result, "credits"), issue(result, "sections")):
        assert "draft" not in flag


# Grade criteria (ticket #9): drafts for missing levels and the vague-criteria judgement check.

GRADE_1 = "Assessment criteria, satisfactory (1)"
NO_GRADE_1 = PLAN.replace("The student builds a basic chart with help.", "-")
GOOD_GRADE_1 = json.dumps({
    "quote": "",
    "criteria": {"1": "With guidance, the student can build a simple bar chart that is mostly correct."},
})


def test_a_missing_grade_1_is_drafted_and_rechecked():
    drafter = FakeDrafter(workload=[GOOD_WORKLOAD], weightings=[GOOD_WEIGHTINGS], **{"grade-criteria": [GOOD_GRADE_1]})

    criteria = issue(review(COURSE, NO_GRADE_1, drafter), "grade-criteria")

    assert criteria["section"] == GRADE_1
    assert criteria["mode"] == "append"
    assert criteria["draft"] == "With guidance, the student can build a simple bar chart that is mostly correct."
    assert criteria["check"] == "Draft re-checked: criteria for grades 1, 3 and 5 are present ✓"


def test_criteria_drafts_that_leave_a_missing_grade_empty_are_rejected():
    plan = NO_GRADE_1.replace("The student builds clear charts on their own.", "-")
    drafter = FakeDrafter(workload=[GOOD_WORKLOAD], weightings=[GOOD_WEIGHTINGS], **{"grade-criteria": [GOOD_GRADE_1, GOOD_GRADE_1]})

    criteria = issue(review(COURSE, plan, drafter), "grade-criteria")

    assert criteria["draft"] is None
    assert criteria["check"].startswith(FAILED)


VAGUE_PLAN = PLAN.replace("The student builds a basic chart with help.", "The student has done the work.")
VAGUE_GRADE_1 = json.dumps({
    "vague": True,
    "quote": "The student has done the work.",
    "reasoning": "Grades 3 and 5 name concrete chart skills; grade 1 names none, so a student can't tell what a 1 needs.",
    "draft": "With guidance, the student can build a simple bar chart that is mostly correct.",
})


def test_vague_grade_1_criteria_are_flagged_by_the_ai_with_a_rewrite():
    drafter = FakeDrafter(workload=[GOOD_WORKLOAD], weightings=[GOOD_WEIGHTINGS], **{"vague-criteria": [VAGUE_GRADE_1]})

    vague = issue(review(COURSE, VAGUE_PLAN, drafter), "vague-criteria")

    assert vague["origin"] == "ai"
    assert vague["severity"] == "should"
    assert vague["mode"] == "replace"
    assert vague["section"] == GRADE_1
    assert vague["quote"] == "The student has done the work."
    assert vague["reasoning"].startswith("Grades 3 and 5 name concrete chart skills")
    assert vague["source"] is None
    assert vague["draft"] == "With guidance, the student can build a simple bar chart that is mostly correct."
    # No rule can say whether a rewrite is concrete, so the line claims only what was checked.
    assert vague["check"] == (
        "Draft re-checked: the quote is copied exactly from the grade 1 criteria, and grade 1 still has criteria ✓. "
        "Whether the rewrite is concrete enough is the AI's judgement."
    )


def test_concrete_criteria_are_not_flagged():
    drafter = FakeDrafter(workload=[GOOD_WORKLOAD], weightings=[GOOD_WEIGHTINGS], **{"vague-criteria": [CONCRETE]})

    result = review(COURSE, PLAN, drafter)

    assert "vague-criteria" in drafter.requests
    assert "vague-criteria" not in [i["id"] for i in result["issues"]]


def test_the_mock_drafter_flags_the_examples_grade_1_but_not_its_grade_3_and_5():
    vague = issue(review(EXAMPLE_COURSE, EXAMPLE_PLAN, MockDrafter()), "vague-criteria")

    assert vague["quote"] == "The student has done the work."
    assert vague["section"] == GRADE_1
    assert "AI check failed" not in vague["check"]


def test_an_invented_vague_quote_is_rejected_after_one_retry():
    invented = json.dumps(json.loads(VAGUE_GRADE_1) | {"quote": "The student did some work."})
    drafter = FakeDrafter(workload=[GOOD_WORKLOAD], weightings=[GOOD_WEIGHTINGS], **{"vague-criteria": [invented, invented]})

    vague = issue(review(COURSE, VAGUE_PLAN, drafter), "vague-criteria")

    assert drafter.requests.count("vague-criteria") == 2
    assert vague["origin"] == "ai"
    assert vague["draft"] is None
    assert vague["check"].startswith(FAILED)


# The AI-use statement: one call gives the recommended level, a reason and a statement per level.
NO_AI_PLAN = PLAN.replace(" AI use is allowed, must be reported in each assignment.", "")
FOUR_STATEMENTS = {
    "not_allowed": "Using AI tools is not allowed in this course.",
    "report": "AI tools are allowed, but their use must be reported in each assignment.",
    "free": "AI tools are allowed in all assignments; you don't need to report their use.",
    "required": "Using AI tools is required in the final project.",
}
GOOD_AI_USE = json.dumps({
    "quote": "",
    "level": "report",
    "level_reason": "The weekly assignments are individual work, so AI help should be visible to the teacher.",
    "drafts": FOUR_STATEMENTS,
})


def ai_use_drafter(*answers):
    return FakeDrafter(workload=[GOOD_WORKLOAD], weightings=[GOOD_WEIGHTINGS], **{"ai-use": list(answers)})


def test_a_good_four_level_ai_use_answer_is_kept_with_the_recommended_statement_as_the_draft():
    ai_use = issue(review(COURSE, NO_AI_PLAN, ai_use_drafter(GOOD_AI_USE)), "ai-use")

    assert ai_use["level"] == "report"
    assert ai_use["level_reason"].startswith("The weekly assignments are individual work")
    assert ai_use["drafts"] == FOUR_STATEMENTS
    assert ai_use["draft"] == "AI tools are allowed, but their use must be reported in each assignment."
    assert ai_use["mode"] == "append"
    assert ai_use["section"] == "Learning Activities and AI Use"
    assert ai_use["check"] == "Draft re-checked: each of the four statements names exactly its own level ✓"


def with_statement(level, statement):
    answer = json.loads(GOOD_AI_USE)
    answer["drafts"][level] = statement
    return json.dumps(answer)


def test_an_ai_use_statement_naming_two_levels_is_retried_then_ai_check_failed():
    two_levels = with_statement("free", "AI use is allowed. AI use is not allowed in the exam.")
    drafter = ai_use_drafter(two_levels, two_levels)

    ai_use = issue(review(COURSE, NO_AI_PLAN, drafter), "ai-use")

    assert drafter.requests.count("ai-use") == 2
    assert ai_use["draft"] is None
    assert ai_use["check"].startswith(FAILED)


def test_an_ai_use_statement_naming_no_level_or_the_wrong_level_is_rejected():
    no_level = with_statement("report", "Think carefully about AI tools.")
    wrong_level = with_statement("required", "AI tools are allowed.")
    drafter = ai_use_drafter(no_level, wrong_level)

    assert issue(review(COURSE, NO_AI_PLAN, drafter), "ai-use")["draft"] is None


def test_report_statements_saying_must_report_or_required_to_report_are_read_as_the_report_level():
    for statement in ("AI is allowed, but you must report it.", "AI is allowed, but you are required to report it."):
        ai_use = issue(review(COURSE, NO_AI_PLAN, ai_use_drafter(with_statement("report", statement))), "ai-use")

        assert ai_use["draft"] == statement


def test_the_ai_use_issue_is_first_even_with_drafts():
    result = review(COURSE, NO_AI_PLAN.replace("Exam in week 7. One retake in week 9.", "-"), ai_use_drafter(GOOD_AI_USE))

    assert [i["id"] for i in result["issues"]][0] == "ai-use"


def test_a_draft_is_validated_as_it_will_be_applied_replacing_only_the_first_match():
    # Applying replaces the first "20 h" only (60 -> 85 h), so this draft must not pass as 135 h.
    plan = PLAN.replace("Two weeks of lectures and assignments.", "Lectures 20 h, labs 20 h, project 20 h.")
    answer = json.dumps({"quote": "20 h", "draft": "45 h"})
    drafter = FakeDrafter(workload=[answer, answer], weightings=[GOOD_WEIGHTINGS])

    workload = issue(review(COURSE, plan, drafter), "workload")

    assert workload["draft"] is None
    assert workload["check"].startswith(FAILED)


def test_a_workload_draft_with_no_credits_anywhere_is_still_rechecked():
    plan = PLAN.replace(" · 5 cr", "")
    answer = json.dumps({"quote": "Two weeks of lectures and assignments.", "draft": "Total workload 135 h."})
    drafter = FakeDrafter(workload=[answer], weightings=[GOOD_WEIGHTINGS])

    workload = issue(review("", plan, drafter), "workload")

    assert workload["draft"] == "Total workload 135 h."
    assert workload["check"].startswith("Draft re-checked: 135 h")


def test_the_mock_gives_no_workload_draft_when_no_credits_are_given():
    workload = issue(review("", PLAN.replace(" · 5 cr", ""), MockDrafter()), "workload")

    assert workload["draft"] is None
    assert workload["check"].startswith(FAILED)
