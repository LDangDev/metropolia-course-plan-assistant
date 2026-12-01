# Course Plan Assistant

**16 of 20 sampled Metropolia course plans don't say whether students may use AI.** ([How this was counted](docs/evidence.md))

The same sample shows 16 of 20 plans give no weighting for the assessed parts and 9 of 20 give no workload in hours. Teachers write these implementation plans every term with little time, and the rules they must follow are spread over several regulation pages.

Course Plan Assistant is a small Flask app for Metropolia teachers. It finds the missing parts of an implementation plan and **drafts** them, and then **the rules check the AI**:

1. Rule checks in plain Python find what's missing (workload hours, grade weightings, an AI-use level, grade criteria). Each issue cites the Metropolia rule it comes from, with a link.
2. An LLM drafts each missing part. The main one is an AI-use statement in Metropolia's four levels. The LLM also makes one judgement call: are the existing grade criteria concrete enough to grade by?
3. The same Python rules check every draft: drafted hours must be within ±15% of credits × 27, weightings must sum to 100%, the AI statement must name exactly one level, and any quoted passage must exist in the plan. A draft that fails is retried once, then flagged "AI check failed" instead of shown.
4. The teacher accepts, edits or rejects each draft, then copies the revised plan into Peppi.

Facts only the teacher knows (exam dates, the right number of credits) get a flag, never a draft.

## Screenshots

All screenshots use the invented example course and the mock drafter.

**1. Input.** Paste the course description and the plan, or click **Load example**. The checks and their sources are listed on the right.

![Input page with the example course loaded](docs/screenshots/1-input.png)

**2. An issue with a draft.** One issue at a time: why it matters, its severity and source, the current text next to the AI draft, and the re-check result in green.

![The workload issue with a drafted breakdown that adds up to 135 hours](docs/screenshots/2-issue-with-draft.png)

**3. The AI-use level picker.** The AI-use issue comes first. The AI recommends a level with a reason; switching level shows that level's statement at once, with no new AI call.

![The AI-use issue with four levels and "Allowed, must be reported" picked](docs/screenshots/3-ai-use-picker.png)

**4. Review.** Counts of the decisions and the revised plan, with accepted AI text tinted. **Copy revised plan** copies it as plain text.

![The review screen with the revised plan and accepted drafts tinted](docs/screenshots/4-review.png)

## Run it

No API key is needed.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py        # then open http://127.0.0.1:5001
```

Run the tests with `.venv/bin/python -m pytest`. They never call OpenAI.

Without a key the app uses a mock drafter and says so ("Mock AI: sample drafts"). To use OpenAI, copy `.env.example` to `.env` and fill in your own key. The app and the evaluation script read `.env` when they start (git ignores it):

```sh
OPENAI_API_KEY=...           # your own key
OPENAI_MODEL=gpt-5.4-mini    # optional; this is the default
```

Variables already set in your shell take precedence over `.env`.

## Evaluation

The evaluation script runs the real drafter on 12 invented plans: 10 with planted gaps and 2 clean ones (`evaluation/plans.py`). For each model it measures:

- **first-try pass rate:** the share of AI requests whose first answer passes validation without a retry. The requests include the vague-criteria judgement, asked once per plan with grade criteria; a `{"vague": false}` answer counts as a pass,
- **retries** and **flags** ("AI check failed" after both tries),
- **false alarms:** issues raised on the 2 clean plans,
- **missed gaps:** planted gaps that weren't raised,
- **tokens, cost and seconds** per check.

It prints a cost estimate before any call and stops at a cost cap. Each run is saved in `evaluation/results/`.

```sh
.venv/bin/python -m evaluation.evaluate gpt-5.4-nano gpt-5.4-mini --cap 1.00
```

Real run on 1.12.2026: 12 plans and 26 AI requests per model (14 drafts and 12 vague-criteria judgements, 10 of which are on plans with concrete criteria, where `{"vague": false}` is the right answer), $0.025 for the whole run. Results: [`evaluation/results/2026-12-01-204001-gpt-5.4-nano-gpt-5.4-mini.json`](evaluation/results/2026-12-01-204001-gpt-5.4-nano-gpt-5.4-mini.json).

| Model | First-try pass rate | Retries | Flags | False alarms (2 clean plans) | Missed gaps | Tokens in / out | Cost (USD) | Seconds per check |
|---|---|---|---|---|---|---|---|---|
| gpt-5.4-nano | 85% | 4 | 2 | 0 | 0 | 16,206 / 2,329 | 0.0062 | 3.5 |
| gpt-5.4-mini | 88% | 3 | 2 | 0 | 0 | 15,588 / 1,668 | 0.0192 | 2.5 |

Both models found every planted gap and raised nothing on the clean plans. When a first draft broke a rule, the re-check caught it: some passed on the retry, and the rest were shown as "AI check failed" instead of a wrong draft. **The default is `gpt-5.4-mini`.** By the "cheapest that passes" rule nano would win, but OpenAI's model page marks gpt-5.4-nano as deprecated. mini is also faster and scores slightly higher, at about $0.002 per check.

Two validation fixes came after this run and are not in its numbers: a weightings draft that corrects wrong percentages must now quote the passage it replaces (an empty quote is retried), and an AI-use statement must name exactly one level ("must report" and "required to report" read as the report level). They change which drafts pass, so the pass rates, retries and flags above may differ on the next real run. The rules still raise the same issues on these 12 plans (the mock run below still finds every gap with 0 false alarms).

**Mock smoke test only (not an AI score).** `python -m evaluation.evaluate --mock` runs the same script with the mock drafter and no API calls. It checks that the script and rules work end to end: 12 of 12 plans, 26 requests, 100% first-try pass, 0 retries, 0 flags, 0 false alarms, 0 missed gaps. The mock's canned drafts are written to pass, so this says nothing about a real model. A sample is in `evaluation/results/sample-mock-run.json`.

## Privacy

- Only the pasted course description and plan text are sent to OpenAI, and only when you set your own key. The app stores nothing: no database, no login.
- All examples, tests and evaluation plans are invented. The evidence sample records public implementation codes only, with no teacher or student names.
- The drafter is one small interface (`course_plan/drafter.py`), so a local model (for example through Ollama) could replace OpenAI and keep plan text on the teacher's machine.
- This is a teacher's helper, not an official Metropolia tool, and it uses no Metropolia logo.

## What I'd do next

- **Finnish plans.** About 80% of implementations are in Finnish; the parser and the prompts would need Finnish headings and wording.
- **A student view.** "What this course really asks of you": hours, weightings and the AI rule in one place.
- **The AI-consistency check.** Flag a plan that says "AI not allowed" next to an assignment that uses ChatGPT.
- **Fetching from the Study Guide.** Load a plan by its implementation code instead of pasting it.
