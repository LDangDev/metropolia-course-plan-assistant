"""Seam 1, drafts: `review` with a fake drafter that returns scripted answers."""

import json

from course_plan.review import review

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


class FakeDrafter:
    """Returns scripted answers per draft kind, in order, and records every request."""

    is_mock = False

    def __init__(self, **answers):
        self.answers = {kind: list(scripted) for kind, scripted in answers.items()}
        self.requests = []

    def draft(self, kind, course_text, plan_text):
        self.requests.append(kind)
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


def test_no_draft_is_requested_for_exam_dates_or_credits():
    plan = PLAN.replace("5 cr", "3 cr").replace("Exam in week 7. One retake in week 9.", "-")
    drafter = FakeDrafter(workload=[GOOD_WORKLOAD], weightings=[GOOD_WEIGHTINGS])

    result = review(COURSE, plan, drafter)

    assert sorted(set(drafter.requests)) == ["weightings", "workload"]
    for flag in (issue(result, "credits"), issue(result, "sections")):
        assert "draft" not in flag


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


def test_the_ai_use_issue_is_first_even_with_drafts():
    result = review(COURSE, NO_AI_PLAN.replace("Exam in week 7. One retake in week 9.", "-"), ai_use_drafter(GOOD_AI_USE))

    assert [i["id"] for i in result["issues"]][0] == "ai-use"
