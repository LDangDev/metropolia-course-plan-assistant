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

To run a second copy (an agent's own, say) without touching a server that is already running, set `PORT` (the default is 5001). To keep a copy of the terminal log, which shows each OpenAI call and whether it succeeded, pipe the output through `tee` into the git-ignored `logs/` folder. The terminal output stays the same:

```sh
mkdir -p logs
PORT=5055 .venv/bin/python app.py 2>&1 | tee logs/app-5055.log   # http://127.0.0.1:5055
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

Real run on 1.12.2026 at 20:59 (later commits changed the AI-mention rule and refactored the code): 12 plans and 26 AI requests per model (14 drafts and 12 vague-criteria judgements, 10 of which are on plans labelled concrete, where `{"vague": false}` is expected), $0.032 for the whole run. Results: [`evaluation/results/2026-12-01-205910-gpt-5.4-nano-gpt-5.4-mini.json`](evaluation/results/2026-12-01-205910-gpt-5.4-nano-gpt-5.4-mini.json).

| Model | First-try pass rate | Retries | Flags | False alarms (2 clean plans) | Missed gaps | Tokens in / out | Cost (USD) | Seconds per check |
|---|---|---|---|---|---|---|---|---|
| gpt-5.4-nano | 69% | 8 | 1 | 1 | 1 | 18,819 / 4,474 | 0.0094 | 4.9 |
| gpt-5.4-mini | 88% | 3 | 2 | 0 | 0 | 15,977 / 2,343 | 0.0225 | 2.8 |

**The default is `gpt-5.4-mini`.** In this run it missed no gap and raised nothing on the 2 clean plans. Three of its first answers failed validation: one passed on the retry, and two, both on plans with missing grade criteria, were shown as "AI check failed". nano is cheaper, but it called a clean plan's criteria vague, missed a vague one and needed more than twice the retries. mini costs about $0.002 per check. The run is too small to show that mini is better; [Limits](#limits) says why it's still the default.

An earlier run the same day, before two validation fixes and a fuller AI-use prompt, gave mini the same score (88%, 3 retries, 2 flags) and nano 85% with no false alarms on the 2 clean plans ([results](evaluation/results/2026-12-01-204001-gpt-5.4-nano-gpt-5.4-mini.json)).

**Mock smoke test only (not an AI score).** `python -m evaluation.evaluate --mock` runs the same script with the mock drafter and no API calls. It checks that the script and rules work end to end: 12 of 12 plans, 26 requests, 100% first-try pass, 0 retries, 0 flags, 0 false alarms, 0 missed gaps. The mock's canned drafts are written to pass, so this says nothing about a real model. A sample is in `evaluation/results/sample-mock-run.json`.

## Privacy

- Only the pasted course description and plan text are sent to OpenAI, and only when you set your own key. The app stores nothing: no database, no login.
- All examples, tests and evaluation plans are invented. The evidence sample records public implementation codes only, with no teacher or student names.
- The drafter is one small interface (`course_plan/drafter.py`), so a local model (for example through Ollama) could replace OpenAI and keep plan text on the teacher's machine.
- This is a teacher's helper, not an official Metropolia tool, and it uses no Metropolia logo.

## Limits

- **English plans only.** The parser recognises only Metropolia's English headings, each on its own line. A Finnish plan, or one with reworded headings, is reported as missing sections. See "What I'd do next".
- **A pass is not a compliance certificate.** There are seven rule checks, not the whole regulations. They match patterns (hours, percentages, AI-level keywords), so unusual phrasing can be missed or misread.
- **The AI check tests the rules, not the teaching.** It checks that drafted hours are within ±15%, that weightings sum to 100%, that one AI level is named and that quoted text exists. It can't tell whether a draft suits the course, so read every draft before accepting it.
- **Small samples.** The evaluation is 12 invented plans, run twice on 1.12.2026, the second time after fixes. The evidence is 20 hand-picked English plans, not a random sample. Treat the numbers as signals, not measurements.
- **The model choice isn't proven.** The evaluation doesn't show that mini drafts better than nano.
  - 26 requests from 12 variations of 2 invented courses can't separate 88% from 69%, and nano alone went from 85% to 69% between two runs (with code changes in between).
  - Code rules find 14 of the 16 planted gaps, so for missed gaps, only the 2 vague-criteria gaps test the model. The script also counts a failed vague-criteria check as a found gap.
  - False alarms are counted on 2 plans, although 10 are labelled concrete. In the final run the AI raised a vague-criteria issue (a judgement or a failed check) on 3 of those 10 plans with nano and 1 with mini. One of them, the same plan for both, has "-" as a grade's criteria, so "vague" is arguable there.
  - It compared only two models, at their default reasoning levels. `gpt-5.4-nano` shuts down on 1 April 2027 ([OpenAI](https://developers.openai.com/api/docs/deprecations)), and its suggested replacement, `gpt-6-luna`, wasn't tested.
  - mini stays the default because nano is being retired. A wrong choice costs little, because `OPENAI_MODEL` changes it. A reliable choice needs more plans, more courses and several runs per model.

## What I'd do next

- **Finnish plans.** About 80% of implementations are in Finnish; the parser and the prompts would need Finnish headings and wording.
- **A student view.** "What this course really asks of you": hours, weightings and the AI rule in one place.
- **The AI-consistency check.** Flag a plan that says "AI not allowed" next to an assignment that uses ChatGPT.
- **Fetching from the Study Guide.** Load a plan by its implementation code instead of pasting it.
