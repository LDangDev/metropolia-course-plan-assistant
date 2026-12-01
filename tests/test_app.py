"""Seam 2: the Flask app through Flask's test client."""

import pytest

from app import create_app
from course_plan.example import EXAMPLE_COURSE, EXAMPLE_PLAN


@pytest.fixture
def client():
    return create_app().test_client()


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
    response = client.post("/check", data={"course": EXAMPLE_COURSE, "plan": EXAMPLE_PLAN})
    page = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Workload has no hours" in page
    assert "Must fix" in page
    assert "Rule" in page
    assert "https://opiskelijan.metropolia.fi/en/guidelines-and-practises/rules-and-regulations/study-guidelines" in page


def test_posting_the_example_renders_the_ai_use_issue_first_and_the_passed_checks(client):
    page = client.post("/check", data={"course": EXAMPLE_COURSE, "plan": EXAMPLE_PLAN}).get_data(as_text=True)

    assert page.index('id="issue-ai-use"') == page.index('id="issue-')
    assert "No AI-use level" in page
    assert "Passed checks" in page
    assert "Credits match the course description" in page
    assert "Grade criteria for 1, 3 and 5 (or approved/failed)" in page
    assert "https://opiskelijan.metropolia.fi/en/guidelines-and-practises/rules-and-regulations/degree-regulations" in page


def test_input_page_lists_every_check(client):
    page = client.get("/").get_data(as_text=True)

    for label in ("Required sections filled in", "An AI-use level named", "Weightings of the assessed parts, summing to 100%"):
        assert label in page


@pytest.mark.parametrize("course, plan",[("", EXAMPLE_PLAN), (EXAMPLE_COURSE, "  "), ("", "")])
def test_an_empty_box_shows_a_clear_message(client, course, plan):
    response = client.post("/check", data={"course": course, "plan": plan})
    page = response.get_data(as_text=True)

    assert response.status_code == 400
    assert "Paste both the course description and the implementation plan" in page
