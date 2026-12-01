# Coding standards

Judgement calls only: rules a reviewer applies by reading the diff, because no test or automated check can enforce them. Anything mechanical goes to a test or a check instead.

The review in [`CONTRIBUTING.md`](CONTRIBUTING.md) rule 1 checks every diff against this file.

## What is validated is what is delivered

A draft must be checked by the same code that later puts it into the revised plan.

**Why:** the review of [spec #1](https://github.com/LDangDev/metropolia-course-plan-assistant/issues/1) found draft validation and the revised-plan builder inserting text in different ways, so the plan the teacher copied could differ from the one that was checked. `with_draft` in `course_plan/drafts.py` now calls `apply`, so there is one insertion path.

## Never log third-party error messages or pasted plan text

Log the error type and status only.

**Why:** the review of PR #13 found OpenAI's error text for a wrong key quoting part of the key. An error message from outside the app, or any text a teacher pasted, can carry a secret or personal data into the terminal.
