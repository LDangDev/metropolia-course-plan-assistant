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

    assert [i for i in review("", plan)["issues"] if i["id"] == "workload"] == []


# --- The other rules. CLEAN_PLAN passes every check; each test breaks one thing. ---

DEGREE_REGULATIONS = "https://opiskelijan.metropolia.fi/en/guidelines-and-practises/rules-and-regulations/degree-regulations"
ASSESSMENT = "https://opiskelijan.metropolia.fi/en/guidelines-and-practises/assessment"
AI_GUIDELINES = "https://opiskelijan.metropolia.fi/en/guidelines-and-practises/rules-and-regulations/guidelines-for-the-use-of-ai"

CLEAN_PLAN = """Test course
Implementation, spring 2027 · 5 cr · English

Learning outcomes
The student can build a bar chart.

Content
Chart types, colour, Python.

Learning Activities and AI Use
Weekly lectures and labs. AI use is allowed, must be reported in each assignment.

Student workload
Total workload 135 h: lectures 28 h, labs 42 h, project 65 h.

Assessment methods and criteria
Weekly assignments 30%, final project 50%, exam 20%. To pass, you need at least 50% of the points. The criteria are discussed in the first lecture.

Assessment criteria, satisfactory (1)
The student builds a basic chart with help.

Assessment criteria, good (3)
The student builds clear charts on their own.

Assessment criteria, excellent (5)
The student builds polished, accessible charts and justifies every choice.

Exam dates and retake possibilities
Exam in week 7. One retake in week 9.
"""


def issues_with_id(plan_text, issue_id, course_text=COURSE):
    return [i for i in review(course_text, plan_text)["issues"] if i["id"] == issue_id]


def drop_section(plan_text, heading):
    """Remove a section (heading and its one-line text) from CLEAN_PLAN-shaped text."""
    start = plan_text.index(heading)
    end = plan_text.find("\n\n", start)
    return plan_text[:start] + ("" if end == -1 else plan_text[end + 2 :])


def test_the_clean_plan_raises_no_issues_and_passes_every_check():
    result = review(COURSE, CLEAN_PLAN)

    assert result["issues"] == []
    assert len(result["passed"]) == 7


def test_a_missing_required_section_is_a_must_fix_citing_degree_regulations_27():
    [issue] = issues_with_id(drop_section(CLEAN_PLAN, "Exam dates and retake possibilities"), "sections")

    assert issue["severity"] == "must"
    assert issue["origin"] == "rule"
    assert issue["section"] == "Exam dates and retake possibilities"
    assert "Exam dates and retake possibilities" in issue["title"]
    assert issue["source"]["url"] == DEGREE_REGULATIONS
    assert "§27" in issue["source"]["label"]


def test_a_required_section_of_just_a_dash_counts_as_missing():
    plan = CLEAN_PLAN.replace("Chart types, colour, Python.", "-")

    [issue] = issues_with_id(plan, "sections")
    assert issue["section"] == "Content"


def test_missing_grade_criteria_are_a_must_fix():
    plan = drop_section(drop_section(CLEAN_PLAN, "Assessment criteria, satisfactory (1)"), "Assessment criteria, excellent (5)")

    [issue] = issues_with_id(plan, "grade-criteria")
    assert issue["severity"] == "must"
    assert issue["section"] == "Assessment criteria, satisfactory (1)"
    assert "1" in issue["title"] and "5" in issue["title"]
    assert issue["source"]["url"] in (STUDY_GUIDELINES, DEGREE_REGULATIONS)


def test_an_approved_failed_course_passes_without_criteria_for_1_3_5():
    plan = CLEAN_PLAN
    for grade in ("satisfactory (1)", "good (3)", "excellent (5)"):
        plan = drop_section(plan, f"Assessment criteria, {grade}")
    plan += "\nAssessment criteria, approved/failed\nApproved: the student returns every assignment and the project.\n"

    assert issues_with_id(plan, "grade-criteria") == []


def test_approved_failed_marked_not_used_still_needs_1_3_5():
    plan = drop_section(CLEAN_PLAN, "Assessment criteria, good (3)")
    plan += "\nAssessment criteria, approved/failed\nNot used: the course is graded 0–5.\n"

    [issue] = issues_with_id(plan, "grade-criteria")
    assert issue["section"] == "Assessment criteria, good (3)"


def with_assessment(text):
    old = "Weekly assignments 30%, final project 50%, exam 20%. To pass, you need at least 50% of the points."
    return CLEAN_PLAN.replace(old, text)


def test_assessed_parts_with_no_weightings_are_a_must_fix_citing_the_assessment_guidance():
    [issue] = issues_with_id(with_assessment("Weekly assignments, a final project and an exam."), "weightings")

    assert issue["severity"] == "must"
    assert issue["section"] == "Assessment methods and criteria"
    assert issue["quote"].startswith("Weekly assignments, a final project and an exam.")
    assert issue["source"]["url"] == ASSESSMENT


def test_weightings_summing_to_90_percent_are_a_must_fix():
    [issue] = issues_with_id(with_assessment("Weekly assignments 30%, final project 40%, exam 20%."), "weightings")

    assert issue["severity"] == "must"
    assert "90%" in issue["why"]
    assert issue["source"]["url"] == ASSESSMENT


def test_weightings_summing_to_100_percent_pass_and_the_passing_threshold_is_not_counted():
    plan = with_assessment("Weekly assignments 30%, final project 50%, exam 20%. Passing threshold 50%.")

    assert issues_with_id(plan, "weightings") == []


def with_ai_use(text):
    return CLEAN_PLAN.replace("AI use is allowed, must be reported in each assignment.", text)


def test_no_ai_use_level_is_a_must_fix_citing_the_ai_guidelines():
    [issue] = issues_with_id(with_ai_use("Attendance at the labs is required."), "ai-use")

    assert issue["severity"] == "must"
    assert issue["section"] == "Learning Activities and AI Use"
    assert issue["quote"] == "Weekly lectures and labs. Attendance at the labs is required."
    assert issue["source"]["url"] == AI_GUIDELINES


def test_a_missing_ai_use_section_is_a_must_fix():
    [issue] = issues_with_id(drop_section(CLEAN_PLAN, "Learning Activities and AI Use"), "ai-use")

    assert issue["quote"] == ""


def test_each_of_the_four_levels_passes():
    for statement in (
        "The use of AI is not allowed.",
        "AI use is allowed, must be reported.",
        "Using AI tools is allowed.",
        "AI is required in the final project.",
    ):
        assert issues_with_id(with_ai_use(statement), "ai-use") == [], statement


def test_a_credits_mismatch_is_a_must_fix_citing_study_guidelines_13():
    [issue] = issues_with_id(CLEAN_PLAN.replace("5 cr", "3 cr"), "credits")

    assert issue["severity"] == "must"
    assert issue["quote"] == "Implementation, spring 2027 · 3 cr · English"
    assert "5" in issue["why"] and "3" in issue["why"]
    assert issue["source"]["url"] == STUDY_GUIDELINES


def test_credits_found_in_only_one_place_pass():
    assert issues_with_id(CLEAN_PLAN, "credits", course_text="") == []
    assert issues_with_id(CLEAN_PLAN.replace(" · 5 cr", ""), "credits") == []


def test_not_saying_when_criteria_are_discussed_is_a_suggestion_citing_degree_regulations_27():
    plan = CLEAN_PLAN.replace(" The criteria are discussed in the first lecture.", "")

    [issue] = issues_with_id(plan, "criteria-discussed")
    assert issue["severity"] == "suggestion"
    assert issue["section"] == "Assessment methods and criteria"
    assert issue["source"]["url"] == DEGREE_REGULATIONS


def test_issues_are_ordered_ai_use_first_then_must_should_suggestion():
    plan = (
        CLEAN_PLAN.replace("Total workload 135 h", "Total workload 200 h")  # should fix
        .replace(" The criteria are discussed in the first lecture.", "")  # suggestion
        .replace("AI use is allowed, must be reported in each assignment.", "")  # AI-use, must fix
    )
    plan = drop_section(plan, "Exam dates and retake possibilities")  # must fix

    ids = [i["id"] for i in review(COURSE, plan)["issues"]]
    assert ids == ["ai-use", "sections", "workload", "criteria-discussed"]


def test_a_negated_ai_level_does_not_count_as_that_level():
    [issue] = issues_with_id(with_ai_use("Use of AI tools is not required."), "ai-use")

    assert issue["title"] == "No AI-use level"


def test_a_plan_naming_two_ai_levels_is_a_must_fix():
    [issue] = issues_with_id(with_ai_use("AI use is allowed. AI is not allowed in the exam."), "ai-use")

    assert issue["severity"] == "must"
    assert issue["title"] == "More than one AI-use level"


def test_report_phrasings_and_a_capitalised_artificial_intelligence_name_one_level():
    for statement in (
        "AI is allowed, but you must report it.",
        "AI is allowed, but you are required to report it.",
        "Artificial intelligence tools are not allowed.",
    ):
        assert issues_with_id(with_ai_use(statement), "ai-use") == [], statement


def test_a_level_stated_without_the_word_ai_but_naming_a_tool_counts():
    for statement in (
        "ChatGPT is not allowed.",
        "Using ChatGPT is allowed, but you must report it.",
        "Copilot is allowed.",
        "chatgpt is allowed.",
        "Gemini is not allowed.",
        "Claude is allowed.",
        "Using a language model is allowed, but you must report it.",
        "Large language models are not allowed.",
    ):
        assert issues_with_id(with_ai_use(statement), "ai-use") == [], statement


def test_a_tool_name_inside_another_word_is_not_an_ai_mention():
    statement = "AI use is allowed. Hallmark tasks are not allowed to be late."  # "llm" inside "Hallmark"

    assert issues_with_id(with_ai_use(statement), "ai-use") == []


def test_weightings_in_a_sentence_that_mentions_passing_still_count():
    plan = with_assessment("Exam 40%, project 60% (both must be passed).")

    assert issues_with_id(plan, "weightings") == []


def test_no_hours_is_a_must_fix_even_when_no_credits_are_given():
    plan = plan_with_workload("Two weeks of lectures and assignments.").replace(" · 5 cr", "")

    [issue] = [i for i in review("", plan)["issues"] if i["id"] == "workload"]

    assert issue["severity"] == "must"
    assert issue["title"] == "Workload has no hours"
