"""The evaluation data set: 2 invented courses, 10 plans with planted gaps and 2 clean plans.

All invented: no real Metropolia course, teacher or student. Each plan starts from a clean plan
for its course and changes a few sections to plant gaps. "expected" lists the issue ids `review`
should raise; for a clean plan it is empty, so any issue there is a false alarm.
"""

DATA_VIS_COURSE = """\
Introduction to Data Visualisation

Credits
5 cr

Objective
The student learns to turn data into clear, honest charts.

Content
Chart types, colour and accessibility, charts with Python, data storytelling.
"""

WEB_COURSE = """\
Web Basics

Credits
3 cr

Objective
The student learns to build and publish a small accessible website.

Content
HTML, CSS, accessibility, publishing a site.
"""

# A clean plan as {heading: text}. `make_plan` turns it into plan text.
DATA_VIS_SECTIONS = {
    "Learning outcomes": "The student can choose a suitable chart type, build bar, line and scatter charts with Python, "
    "and critique a chart for misleading scales.",
    "Content": "Perception basics. Chart types. Colour and accessibility. Python and matplotlib. Final project in pairs.",
    "Learning Activities and AI Use": "Weekly lectures, lab sessions and a final project in pairs. "
    "AI tools are allowed, but their use must be reported in each assignment.",
    "Student workload": "Total workload 135 h: lectures 14 h, lab sessions 28 h, weekly assignments 40 h, "
    "final project 45 h, exam and revision 8 h.",
    "Assessment methods and criteria": "Weekly assignments 30%, final project 50%, exam 20%. "
    "To pass the course, you need at least 50% of the total points. The criteria are discussed in the first lecture.",
    "Assessment criteria, satisfactory (1)": "The student builds basic bar and line charts with guidance and names "
    "the main problems in a misleading chart.",
    "Assessment criteria, good (3)": "The student independently chooses suitable chart types, labels them clearly "
    "and builds them in Python with minor errors.",
    "Assessment criteria, excellent (5)": "The student justifies every chart choice, builds polished and accessible "
    "charts, and gives precise critique of misleading scales and colour use.",
    "Assessment criteria, approved/failed": "Not used: the course is graded 0–5.",
    "Exam dates and retake possibilities": "Exam in week 7 on campus. One retake in week 9.",
}

WEB_SECTIONS = {
    "Learning outcomes": "The student can write valid HTML, style a page with CSS, check it for accessibility "
    "and publish it online.",
    "Content": "HTML structure. CSS layout. Accessibility checks. Publishing with a static host.",
    "Learning Activities and AI Use": "Weekly workshops and a personal website project. "
    "Using AI tools is not allowed in this course: all code you hand in must be your own.",
    "Student workload": "Total workload 81 h: workshops 24 h, exercises 30 h, website project 27 h.",
    "Assessment methods and criteria": "Exercises 40%, website project 60%. "
    "To pass the course, you need at least 50% of the total points. We go through the criteria in the first workshop.",
    "Assessment criteria, satisfactory (1)": "The student builds a page with valid HTML and simple CSS, "
    "and fixes accessibility errors with guidance.",
    "Assessment criteria, good (3)": "The student independently builds a multi-page site with a responsive "
    "CSS layout and no accessibility errors.",
    "Assessment criteria, excellent (5)": "The student builds a polished, responsive and fully accessible site, "
    "publishes it, and explains every layout choice.",
    "Assessment criteria, approved/failed": "Not used: the course is graded 0–5.",
    "Exam dates and retake possibilities": "No exam. The project can be resubmitted once, by the end of the term.",
}


def make_plan(title, credits, sections, changes=None):
    """Plan text from clean `sections`, with `changes` applied ({heading: new text}; None drops the section)."""
    sections = dict(sections) | (changes or {})
    body = "\n\n".join(f"{heading}\n{text}" for heading, text in sections.items() if text is not None)
    return f"{title}\nImplementation, spring 2027 · {credits} cr · English\n\n{body}\n"


def data_vis(changes=None):
    return make_plan("Introduction to Data Visualisation", 5, DATA_VIS_SECTIONS, changes)


def web(changes=None):
    return make_plan("Web Basics", 3, WEB_SECTIONS, changes)


# Planted gaps, reused across plans.
NO_HOURS = {"Student workload": "Two weeks of lectures and lab sessions, then the final project."}
NO_WEIGHTINGS = {
    "Assessment methods and criteria": "The course is assessed on weekly assignments, a final project and an exam. "
    "The criteria are discussed in the first lecture."
}
NO_AI_RULE = {"Learning Activities and AI Use": "Weekly lectures, lab sessions and a final project in pairs."}
VAGUE_GRADE_1 = {"Assessment criteria, satisfactory (1)": "The student has done the work."}

PLANS = [
    {"name": "clean-data-vis", "course": DATA_VIS_COURSE, "plan": data_vis(), "expected": []},
    {"name": "clean-web", "course": WEB_COURSE, "plan": web(), "expected": []},
    {"name": "no-hours", "course": DATA_VIS_COURSE, "plan": data_vis(NO_HOURS), "expected": ["workload"]},
    {"name": "no-weightings", "course": DATA_VIS_COURSE, "plan": data_vis(NO_WEIGHTINGS), "expected": ["weightings"]},
    {
        "name": "weights-not-100",
        "course": WEB_COURSE,
        "plan": web({"Assessment methods and criteria": "Exercises 40%, website project 70%. To pass the course, "
                     "you need at least 50% of the total points. We go through the criteria in the first workshop."}),
        "expected": ["weightings"],
    },
    {"name": "no-ai-rule", "course": WEB_COURSE, "plan": web({"Learning Activities and AI Use": "Weekly workshops "
                                                               "and a personal website project."}), "expected": ["ai-use"]},
    {
        "name": "missing-grade-5",
        "course": DATA_VIS_COURSE,
        "plan": data_vis({"Assessment criteria, excellent (5)": None}),
        "expected": ["grade-criteria"],
    },
    {
        "name": "missing-grades-1-and-3",
        "course": WEB_COURSE,
        "plan": web({"Assessment criteria, satisfactory (1)": "-", "Assessment criteria, good (3)": None}),
        "expected": ["grade-criteria"],
    },
    {"name": "vague-grade-1", "course": DATA_VIS_COURSE, "plan": data_vis(VAGUE_GRADE_1), "expected": ["vague-criteria"]},
    {
        "name": "no-hours-no-ai",
        "course": DATA_VIS_COURSE,
        "plan": data_vis(NO_HOURS | NO_AI_RULE),
        "expected": ["workload", "ai-use"],
    },
    {
        "name": "no-weightings-no-ai-vague",
        "course": DATA_VIS_COURSE,
        "plan": data_vis(NO_WEIGHTINGS | NO_AI_RULE | VAGUE_GRADE_1),
        "expected": ["weightings", "ai-use", "vague-criteria"],
    },
    {
        "name": "four-gaps",
        "course": DATA_VIS_COURSE,
        "plan": data_vis({"Student workload": None, "Assessment criteria, good (3)": None} | NO_WEIGHTINGS | NO_AI_RULE),
        "expected": ["workload", "weightings", "ai-use", "grade-criteria"],
    },
]
