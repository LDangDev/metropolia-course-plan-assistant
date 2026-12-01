"""Course Plan Assistant: the web layer (test seam 2).

Run:  python app.py   then open http://127.0.0.1:5001  (5000 is often taken by macOS AirPlay; set PORT to use another)
"""

import json
import logging
import os
from collections import Counter

from dotenv import load_dotenv
from flask import Flask, render_template, request

from course_plan.drafter import choose_drafter
from course_plan.example import EXAMPLE_COURSE, EXAMPLE_PLAN
from course_plan.review import review
from course_plan.revise import apply
from course_plan.rules import AI_LEVEL_HINTS, AI_LEVELS, CHECKS

SEVERITY_LABELS = {"must": "Must fix", "should": "Should fix", "suggestion": "Suggestion"}


def posted_text(field):
    """A form field with "\n" line endings: browsers post textarea text with "\r\n", and quotes are matched verbatim."""
    return request.form.get(field, "").replace("\r\n", "\n")


def well_formed(issues, decisions):
    """The shape /review needs: a list of issues with id, section and mode, and {issue id: {decision}}."""
    return (
        isinstance(issues, list)
        and all(isinstance(issue, dict) and {"id", "section", "mode"} <= issue.keys() for issue in issues)
        and isinstance(decisions, dict)
        and all(isinstance(decision, dict) for decision in decisions.values())
    )


def create_app(drafter=None):
    """`drafter` defaults to choose_drafter(); tests pass their own."""
    app = Flask(__name__)
    drafter = drafter or choose_drafter()
    app.jinja_env.globals.update(ai_levels=AI_LEVELS, ai_level_hints=AI_LEVEL_HINTS)  # the AI-use level picker

    @app.context_processor
    def mock_label():
        return {"mock": drafter.is_mock}

    def input_page(course="", plan="", error=None):
        return render_template(
            "input.html",
            checks=CHECKS,
            course=course,
            plan=plan,
            error=error,
            example_course=EXAMPLE_COURSE,
            example_plan=EXAMPLE_PLAN,
        )

    @app.get("/")
    def index():
        return input_page()

    @app.post("/check")
    def check():
        course, plan = posted_text("course"), posted_text("plan")
        if not course.strip() or not plan.strip():
            error = "Paste both the course description and the implementation plan, then check again."
            return input_page(course, plan, error), 400
        result = review(course, plan, drafter)
        return render_template("results.html", result=result, plan=plan, severity_labels=SEVERITY_LABELS)

    @app.post("/review")
    def review_plan():
        """The page sends the plan, the issues and the decisions; nothing is kept on the server."""
        plan = posted_text("plan")
        try:
            issues = json.loads(request.form.get("issues", "[]"))
            decisions = json.loads(request.form.get("decisions", "{}"))
        except ValueError:
            issues = decisions = None
        if not well_formed(issues, decisions):
            return "The review data couldn't be read. Go back to the results page and try again.", 400
        counts = Counter(decision.get("action") for decision in decisions.values())
        return render_template("review.html", revised=apply(plan, issues, decisions), counts=counts, total=len(issues))

    return app


if __name__ == "__main__":
    load_dotenv()  # read .env only when run by hand, so tests never see a real key
    logging.basicConfig(level=logging.INFO, format="%(message)s")  # OpenAI calls and draft checks in the terminal
    create_app().run(debug=True, port=int(os.environ.get("PORT", 5001)))
