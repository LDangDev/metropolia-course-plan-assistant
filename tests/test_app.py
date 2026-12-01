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


@pytest.mark.parametrize("course, plan", [("", EXAMPLE_PLAN), (EXAMPLE_COURSE, "  "), ("", "")])
def test_an_empty_box_shows_a_clear_message(client, course, plan):
    response = client.post("/check", data={"course": course, "plan": plan})
    page = response.get_data(as_text=True)

    assert response.status_code == 400
    assert "Paste both the course description and the implementation plan" in page
