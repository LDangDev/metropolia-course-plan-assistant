"""Seam 2: the Flask app through Flask's test client."""

import json
import re
from pathlib import Path

import pytest

from app import create_app
from course_plan.drafter import MockDrafter
from course_plan.example import EXAMPLE_COURSE, EXAMPLE_PLAN
from course_plan.review import review


@pytest.fixture
def client():
    return create_app().test_client()


def post_as_browser(client, url, fields):
    """Post a form the way a browser does: the course and plan text with "\r\n" line endings. Every test that posts goes through here."""
    text_fields = ("course", "plan")
    return client.post(url, data={
        name: value.replace("\r\n", "\n").replace("\n", "\r\n") if name in text_fields else value
        for name, value in fields.items()
    })


def test_input_page_lists_the_checks_with_their_sources(client):
    page = client.get("/").get_data(as_text=True)

    assert "Implementation plan checker for Metropolia teachers" in page
    assert "Workload hours stated, about credits × 27 (± 15%)" in page
    assert "Study Guidelines §13" in page
    assert "Check the plan" in page


def test_input_page_carries_the_load_example_data(client):
    page = client.get("/").get_data(as_text=True)

    assert "Load example" in page
    assert "Introduction to Data Visualisation" in page
    assert "Two weeks of lectures and assignments." in page


def test_posting_the_example_renders_the_workload_issue(client):
    response = post_as_browser(client, "/check", {"course": EXAMPLE_COURSE, "plan": EXAMPLE_PLAN})
    page = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Workload has no hours" in page
    assert "Must fix" in page
    assert "Rule" in page
    assert "https://opiskelijan.metropolia.fi/en/guidelines-and-practises/rules-and-regulations/study-guidelines" in page


def test_posting_the_example_renders_the_ai_use_issue_first_and_the_passed_checks(client):
    page = post_as_browser(client, "/check", {"course": EXAMPLE_COURSE, "plan": EXAMPLE_PLAN}).get_data(as_text=True)

    assert page.index('id="issue-ai-use"') == page.index('id="issue-')
    assert "No AI-use level" in page
    assert "Passed checks" in page
    assert "Credits match the course description" in page
    assert "Grade criteria for 1, 3 and 5 (or approved/failed)" in page
    assert "https://opiskelijan.metropolia.fi/en/guidelines-and-practises/rules-and-regulations/degree-regulations" in page


def test_in_mock_mode_the_example_renders_drafts_and_the_mock_label(client):
    page = post_as_browser(client, "/check", {"course": EXAMPLE_COURSE, "plan": EXAMPLE_PLAN}).get_data(as_text=True)

    assert "Mock AI: sample drafts" in page
    assert "AI draft" in page
    assert "Total workload 135 h" in page
    assert "Draft re-checked: 135 h, within 135 h ± 15% ✓" in page
    assert "Draft re-checked: 30 + 50 + 20 = 100% ✓" in page
    assert "AI check failed" not in page


def test_the_examples_vague_grade_1_is_an_ai_issue_with_reasoning_instead_of_a_source(client):
    page = post_as_browser(client, "/check", {"course": EXAMPLE_COURSE, "plan": EXAMPLE_PLAN}).get_data(as_text=True)
    start = page.index('id="issue-vague-criteria"')
    vague = page[start:page.index("</section>", start)]

    assert "Should fix" in vague
    assert '<span class="origin origin-ai">AI</span>' in vague
    assert "Reasoning" in vague
    assert 'class="source"' not in vague
    assert "The student has done the work." in vague
    assert "AI draft" in vague
    assert "Draft re-checked" in vague


def test_the_example_renders_the_ai_use_picker_with_four_levels_and_the_recommended_one_selected(client):
    page = post_as_browser(client, "/check", {"course": EXAMPLE_COURSE, "plan": EXAMPLE_PLAN}).get_data(as_text=True)
    ai_use = page[page.index('id="issue-ai-use"'):page.index('id="issue-', page.index('id="issue-ai-use"') + 1)]

    assert "Most important" in ai_use
    assert ai_use.count('name="ai-level"') == 4
    for label in ("Not allowed", "Allowed, must be reported", "Allowed", "Required"):
        assert label in ai_use
    assert 'value="report" checked' in ai_use
    assert ai_use.count(" checked") == 1
    assert "AI tools are allowed, but their use must be reported" in ai_use  # the recommended draft is shown
    assert "Using AI tools is not allowed in this course" in ai_use  # the other statements travel with the page


def test_the_mock_label_is_on_the_input_page_too(client):
    assert "Mock AI: sample drafts" in client.get("/").get_data(as_text=True)


def test_ai_check_failed_is_shown_with_no_draft():
    class BrokenDrafter:
        is_mock = False

        def draft(self, kind, course_text, plan_text):
            return "not json"

    client = create_app(BrokenDrafter()).test_client()
    page = post_as_browser(client, "/check", {"course": EXAMPLE_COURSE, "plan": EXAMPLE_PLAN}).get_data(as_text=True)

    assert "AI check failed" in page
    assert "Draft re-checked" not in page
    assert "Mock AI" not in page


def test_input_page_lists_every_check(client):
    page = client.get("/").get_data(as_text=True)

    for label in ("Required sections filled in", "An AI-use level named", "Weightings of the assessed parts, summing to 100%"):
        assert label in page


def test_posting_decisions_for_the_example_renders_the_review_with_counts_and_the_revised_plan(client):
    issues = review(EXAMPLE_COURSE, EXAMPLE_PLAN, MockDrafter())["issues"]
    edited = "Weekly assignments 20%, final project 60%, exam 20%. To pass, you need 50% of the points."
    decisions = {
        "workload": {"action": "accept", "text": "Total workload 135 h (5 cr × 27 h): lectures 14 h, project 121 h."},
        "weightings": {"action": "edit", "text": edited},
        "ai-use": {"action": "reject"},
        "criteria-discussed": {"action": "seen"},
    }

    response = post_as_browser(client, "/review", {
        "plan": EXAMPLE_PLAN, "issues": json.dumps(issues), "decisions": json.dumps(decisions),
    })
    page = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "<strong>1</strong> accepted" in page
    assert "<strong>1</strong> edited" in page
    assert "<strong>1</strong> rejected" in page
    assert '<mark class="ai">Total workload 135 h (5 cr × 27 h): lectures 14 h, project 121 h.</mark>' in page
    assert f'<mark class="ai">{edited}</mark>' in page
    assert "Two weeks of lectures and assignments." not in page
    assert "Introduction to Data Visualisation" in page
    assert "Copy revised plan" in page
    assert "paste it into the implementation in Peppi" in page


def test_the_results_page_carries_what_the_review_needs(client):
    page = post_as_browser(client, "/check", {"course": EXAMPLE_COURSE, "plan": EXAMPLE_PLAN}).get_data(as_text=True)

    assert 'action="/review"' in page
    assert "Accept draft" in page and "Edit draft" in page and "Reject draft" in page
    assert "Mark as seen" in page
    assert '<span id="decided">0</span> of ' in page and " decided" in page


@pytest.mark.parametrize("course, plan",[("", EXAMPLE_PLAN), (EXAMPLE_COURSE, "  "), ("", "")])
def test_an_empty_box_shows_a_clear_message(client, course, plan):
    response = post_as_browser(client, "/check", {"course": course, "plan": plan})
    page = response.get_data(as_text=True)

    assert response.status_code == 400
    assert "Paste both the course description and the implementation plan" in page


def test_without_a_key_the_app_uses_the_mock_drafter():
    assert "Mock AI: sample drafts" in create_app().test_client().get("/").get_data(as_text=True)


def test_with_a_key_the_app_uses_openai_and_hides_the_mock_label(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-a-real-key")  # no request is made: the page needs no draft

    page = create_app().test_client().get("/").get_data(as_text=True)

    assert "Mock AI" not in page


def test_a_quote_spanning_two_lines_of_a_posted_plan_is_found(client):
    # Every post here carries \r\n like a browser's; this plan's quote crosses a line break, so it only matches if the app normalises.
    plan = EXAMPLE_PLAN.replace("Two weeks of lectures and assignments.", "Two weeks of lectures\nand assignments.")

    page = post_as_browser(client, "/check", {"course": EXAMPLE_COURSE, "plan": plan}).get_data(as_text=True)

    assert "AI check failed" not in page
    assert "Total workload 135 h" in page


def test_a_quote_spanning_two_lines_of_a_posted_plan_is_replaced_in_the_revised_plan(client):
    plan = EXAMPLE_PLAN.replace("Two weeks of lectures and assignments.", "Two weeks of lectures\nand assignments.")
    issues = [{
        "id": "workload", "section": "Student workload", "mode": "replace",
        "quote": "Two weeks of lectures\nand assignments.", "draft": "Total workload 135 h.",
    }]
    decisions = {"workload": {"action": "accept"}}

    page = post_as_browser(client, "/review", {
        "plan": plan, "issues": json.dumps(issues), "decisions": json.dumps(decisions),
    }).get_data(as_text=True)

    assert '<mark class="ai">Total workload 135 h.</mark>' in page
    assert "and assignments." not in page


def test_every_post_in_this_file_goes_through_the_browser_helper():
    assert len(re.findall(r"\.post\(", Path(__file__).read_text())) == 1  # the one inside post_as_browser


@pytest.mark.parametrize("issues, decisions", [
    ("[]", "not json"),
    ("[]", "[]"),
    ('[{"id": "workload"}]', '{"workload": {"action": "accept", "text": "x"}}'),
    ('{"id": "workload"}', "{}"),
    ("[]", '{"workload": "accept"}'),
])
def test_malformed_review_data_is_a_clear_400(client, issues, decisions):
    response = post_as_browser(client, "/review", {"plan": EXAMPLE_PLAN, "issues": issues, "decisions": decisions})

    assert response.status_code == 400
    assert "couldn't be read" in response.get_data(as_text=True)
