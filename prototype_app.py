"""PROTOTYPE: throwaway, do not build on this.

Question it answers: what should the Course Plan Assistant's main (results) screen look like?

Three structurally different variants of the results screen, switchable via
/prototype/results?variant=a|b|c and the floating bottom bar (or the arrow keys):
  a  Side by side       plan on the left with highlighted passages, issue cards on the right
  b  Inline suggestions drafted fixes sit inside the plan text, accept/reject right there
  c  Step by step       one issue at a time, then a review screen with the revised plan

Everything is hard-coded mock data for one invented course: no LLM, no rule code, no
persistence (decisions live in the page and reset on reload).

Run:  .venv/bin/python prototype_app.py   then open http://127.0.0.1:5050/prototype
"""

from flask import Flask, redirect, render_template, request

app = Flask(__name__)

VARIANTS = {"a": "Side by side", "b": "Inline suggestions", "c": "Step by step"}

SRC = {
    "study": "https://opiskelijan.metropolia.fi/en/guidelines-and-practises/rules-and-regulations/study-guidelines",
    "degree": "https://opiskelijan.metropolia.fi/en/guidelines-and-practises/rules-and-regulations/degree-regulations",
    "assess": "https://opiskelijan.metropolia.fi/en/guidelines-and-practises/assessment",
    "ai": "https://opiskelijan.metropolia.fi/en/guidelines-and-practises/rules-and-regulations/guidelines-for-the-use-of-ai",
}

# Invented course. Not a real Metropolia course, teacher or student.
COURSE = {
    "title": "Introduction to Data Visualisation",
    "sections": [
        {"heading": "Credits", "text": "5 cr"},
        {"heading": "Objective", "text": "The student learns to turn data into clear, honest charts and to judge the quality of visualisations made by others."},
        {"heading": "Content", "text": "Perception basics, chart types, colour and accessibility, charts with Python, simple dashboards, data storytelling."},
    ],
}

PLAN = {
    "title": "Introduction to Data Visualisation",
    "meta": "Implementation, spring 2027 · 5 cr · English",
    "sections": [
        {"id": "lo", "heading": "Learning outcomes", "text": "After completing the course, the student can:\n– choose a suitable chart type for a given dataset and question\n– build clear bar, line and scatter charts with Python (matplotlib)\n– critique a visualisation for misleading scales, clutter and colour use\n– present a short data story to a non-expert audience"},
        {"id": "content", "heading": "Content", "text": "Perception basics. Chart types and when to use them. Colour and accessibility. Python and matplotlib. Simple dashboards. Final project in pairs."},
        {"id": "act", "heading": "Learning Activities and AI Use", "text": "Weekly lectures, hands-on lab sessions and a final project in pairs. Lab sessions are held on campus; lecture recordings are in Moodle."},
        {"id": "work", "heading": "Student workload", "text": "Two weeks of lectures and assignments."},
        {"id": "assess", "heading": "Assessment methods and criteria", "text": "The course is assessed on weekly assignments, a final project and a short exam. Grading scale 0–5."},
        {"id": "g1", "heading": "Assessment criteria, satisfactory (1)", "text": "The student has done the work."},
        {"id": "g3", "heading": "Assessment criteria, good (3)", "text": "The student chooses mostly suitable chart types and labels them clearly. Charts are built with Python with minor errors. The final project tells a coherent data story."},
        {"id": "g5", "heading": "Assessment criteria, excellent (5)", "text": "The student justifies every chart choice, builds polished and accessible charts, and gives precise critique of others' visualisations. The final project is clear, honest and engaging for a non-expert audience."},
        {"id": "pf", "heading": "Assessment criteria, approved/failed", "text": "Not used: the course is graded 0–5."},
        {"id": "exam", "heading": "Exam dates and retake possibilities", "text": "Exam in week 7 on campus. One retake in week 9; register in Moodle."},
    ],
}

LEVELS = [
    {"key": "not_allowed", "label": "Not allowed", "hint": "Students may not use AI", "color": "#c8321f"},
    {"key": "report", "label": "Allowed, must be reported", "hint": "Use it and say how", "color": "#d39200"},
    {"key": "free", "label": "Allowed", "hint": "No need to report", "color": "#2f8f4e"},
    {"key": "required", "label": "Required", "hint": "AI is part of the tasks", "color": "#2f5bd3"},
]

AI_DRAFTS = {
    "not_allowed": "AI use: not allowed. Generative AI tools may not be used in the weekly assignments, the final project or the exam, because the course assesses your own skill in choosing and building charts. Using AI counts as academic misconduct.",
    "report": "AI use: allowed, must be reported. You may use generative AI tools in the weekly assignments and the final project, for example to debug Python code or to improve the wording of your report. Add a short “AI use” note to each submission: which tool, what you used it for, and how you checked the output. AI is not allowed in the exam.",
    "free": "AI use: allowed, no need to report. You may use generative AI tools in the weekly assignments and the final project, for example to debug Python code. You are responsible for everything you submit being correct. AI is not allowed in the exam.",
    "required": "AI use: required. In the final project, each pair uses a generative AI tool to propose at least two alternative charts for their data and explains in the report why they kept or rejected each one. Report the tool and the prompts you used. AI is not allowed in the exam.",
}

# Order matters: the AI-use statement is always first and most prominent.
ISSUES = [
    {
        "id": "ai_use", "severity": "must", "origin": "rule", "section": "act", "mode": "append",
        "title": "No AI-use statement",
        "quote": "Weekly lectures, hands-on lab sessions and a final project in pairs.",
        "why": "The plan doesn't say whether students may use AI. Metropolia asks every implementation to name one of four levels, so students know what is allowed before they start.",
        "source": {"label": "AI guidelines: traffic-light levels", "url": SRC["ai"]},
        "level": "report", "drafts": AI_DRAFTS, "draft": AI_DRAFTS["report"],
        "level_reason": "Weekly Python assignments are where students most often use AI, and the exam already checks individual skill, so reporting keeps AI use visible without banning it.",
        "check": "Draft re-checked: names an AI-use level ✓",
        "missing": "AI-use statement",
    },
    {
        "id": "workload", "severity": "must", "origin": "rule", "section": "work", "mode": "replace",
        "title": "Workload has no hours",
        "quote": "Two weeks of lectures and assignments.",
        "why": "A 5 cr course is 5 × 27 = 135 hours of student work. The plan gives a duration but no hours, so students can't plan their time.",
        "source": {"label": "Study Guidelines §13: 1 credit = 27 hours", "url": SRC["study"]},
        "draft": "Total workload 135 h (5 cr × 27 h): lectures 14 h, lab sessions 28 h, weekly assignments 42 h, final project 45 h, exam and preparation 6 h.",
        "check": "Draft re-checked: 135 h, within 135 h ± 15% ✓",
    },
    {
        "id": "weights", "severity": "must", "origin": "rule", "section": "assess", "mode": "append",
        "title": "No grade weightings",
        "quote": "The course is assessed on weekly assignments, a final project and a short exam.",
        "why": "Three assessed parts are listed, but not how much each one counts toward the final grade or what is needed to pass.",
        "source": {"label": "Assessment guidance: weightings and passing threshold", "url": SRC["assess"]},
        "draft": "Weightings: weekly assignments 30%, final project 50%, exam 20%. Each part must be passed (at least grade 1) to pass the course.",
        "check": "Draft re-checked: 30 + 50 + 20 = 100% ✓",
        "missing": "Grade weightings",
    },
    {
        "id": "grade1", "severity": "should", "origin": "ai", "section": "g1", "mode": "replace",
        "title": "Grade 1 criteria are too vague",
        "quote": "The student has done the work.",
        "why": "“Has done the work” doesn't say what a student must be able to show. Students can't tell what grade 1 needs, and two teachers could grade the same work differently. Grades 3 and 5 name concrete skills; grade 1 should too.",
        "source": None,
        "reasoning": "AI judgement, compared with the plan's own grade 3 and 5 criteria and learning outcomes",
        "draft": "The student builds basic bar, line and scatter charts with Python that show the data correctly, though the chart choice or labelling may have clear flaws. The student can point out at least one obvious problem in a misleading chart. All assignments are returned and the final project meets the minimum requirements.",
        "check": "Draft re-checked: grade criteria present ✓ · quoted text found in plan ✓",
    },
    {
        "id": "discuss", "severity": "suggestion", "origin": "rule", "section": "assess", "mode": "append",
        "title": "Say when the criteria are discussed",
        "quote": "Grading scale 0–5.",
        "why": "The criteria in the plan should be discussed with students at the start of the course. The plan doesn't say when that happens.",
        "source": {"label": "Degree Regulations §27: criteria in the plan, discussed at the start", "url": SRC["degree"]},
        "draft": "The assessment criteria and weightings are discussed in the first lecture.",
        "check": "Draft re-checked ✓",
        "missing": "When criteria are discussed",
    },
]

PASSED = [
    {"label": "All 10 required sections are present", "source": "Degree Regulations §27", "url": SRC["degree"]},
    {"label": "Credits match: 5 cr on the course page and in the implementation", "source": "Study Guidelines §13", "url": SRC["study"]},
    {"label": "Grade criteria exist for 1, 3 and 5", "source": "Degree Regulations §27", "url": SRC["degree"]},
    {"label": "Grading scale is 0–5", "source": "Study Guidelines §20", "url": SRC["study"]},
]

CHECKS = [
    ("Workload hours stated, about credits × 27 (± 15%)", "Study Guidelines §13"),
    ("Required sections present", "Degree Regulations §27"),
    ("Grade criteria for 1 / 3 / 5, or approved / failed", "Study Guidelines §20"),
    ("Weightings present and summing to 100%", "Assessment guidance"),
    ("An AI-use level named", "AI guidelines"),
    ("Credits match between course and implementation", "Study Guidelines §13"),
]


def as_text(sections):
    return "\n\n".join(f"{s['heading']}\n{s['text']}" for s in sections)


@app.get("/")
def root():
    return redirect("/prototype")


@app.get("/prototype")
def prototype_input():
    return render_template(
        "prototype/input.html",
        variant=request.args.get("variant", "c"),
        checks=CHECKS,
        example_course=as_text(COURSE["sections"]),
        example_plan=f"{PLAN['title']}\n{PLAN['meta']}\n\n" + as_text(PLAN["sections"]),
    )


@app.route("/prototype/results", methods=["GET", "POST"])
def prototype_results():
    variant = request.values.get("variant", "c").lower()
    if variant not in VARIANTS:
        variant = "c"
    data = {"plan": PLAN, "issues": ISSUES, "passed": PASSED, "levels": LEVELS,
            "variant": variant, "variants": VARIANTS}
    return render_template(f"prototype/variant_{variant}.html", data=data, variant=variant, variants=VARIANTS)


if __name__ == "__main__":
    print("\n  PROTOTYPE running: http://127.0.0.1:5050/prototype\n")
    app.run(debug=True, port=5050)
