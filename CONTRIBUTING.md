# Working rules

These rules apply to everyone who works on this repository, people and AI agents alike. They sit alongside [`CLAUDE.md`](CLAUDE.md) and the spec, [issue #1](https://github.com/LDangDev/metropolia-course-plan-assistant/issues/1).

## The five rules

1. **Verdict before merge.** Every PR gets a review verdict before it merges, and it merges only when every check is green:
   - `test`: the pytest suite ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)),
   - `scan`: the Gitleaks secret scan ([`.github/workflows/gitleaks.yml`](.github/workflows/gitleaks.yml)),
   - `GitGuardian Security Checks`: the GitGuardian GitHub app.

   The author merges it once the verdict is in and all checks are green.
   - Before pushing the branch and opening the PR, the author runs `/code-review` on it. Without that plugin, run an equivalent review on the same two axes.
   - If a skill already ran that review on this branch (for example `/mattpocock-skills:implement` ends with one), don't run a separate `/code-review`. Use that review's result.
   - One reviewer checks the diff against the repo's documented standards (`CLAUDE.md`, this file and [`CODING_STANDARDS.md`](CODING_STANDARDS.md)). Another checks it against the issue it closes, if it closes one.
   - The author fixes what the review finds inside the issue's scope and opens a new issue for the rest. The verdict goes in the PR description: what each reviewer found, what was fixed, and what became a new issue. This holds for a review a skill ran too: write its result and what it fixed into the PR description. If later commits change code the review covered, run the review again.
   - No paid review service runs on PRs, because the project has no budget for one.
2. **Branch from `main`.** After every merge, start the next branch from the updated `main`, never from someone else's branch.
   - The exception is a spec built with `/mattpocock-skills:implement-spec`. There, each ticket branches from the spec's integration branch (`spec/<n>-<short-kebab>`), and the integration branch merges into `main` as one PR.
3. **Mock mode by default.** Real model calls cost money and send text to OpenAI.
   - **Live** means calling OpenAI with a real `OPENAI_API_KEY`: running the app with the key set, or running `python -m evaluation.evaluate` without `--mock`. Use only the author's own key, never the school's key from another project.
   - **Mock** is the default: the mock drafter (used whenever no key is set), the invented example course in `course_plan/example.py` and the invented plans in `evaluation/plans.py`. The tests always run in mock mode.
   - All data is invented. No real teacher, student or implementation text goes into examples, tests or the evaluation. The evidence table in `docs/evidence.md` holds public implementation codes only.
4. **No live run without a budget cap.** Before the first live call, set a monthly budget limit on the OpenAI project the key belongs to. That limit is the spending brake.
   - The app has no budget of its own, so the OpenAI limit is the only cap on the app.
   - The evaluation script also prints a cost estimate before any call and stops at `--cap`. Always pass a cap you're willing to spend.
5. **When you fix something, break the fix.** Put the bug back and watch a test go red before you call the fix done. A protection that has never failed in front of you is decoration.
   - The test goes through a seam: `review` or `apply` in `tests/test_review.py`, `tests/test_drafts.py` or `tests/test_apply.py`, or the Flask test client in `tests/test_app.py`.

## Branch naming

```
feat/<short-kebab>       # New feature
fix/<short-kebab>        # Bug fix
chore/<short-kebab>      # Tooling, deps, cleanup, refactor
docs/<short-kebab>       # Documentation only
hotfix/<short-kebab>     # Urgent fix to the submitted version (rare)
spec/<n>-<short-kebab>   # Integration branch for spec issue #n (implement-spec only)
```

Examples:

```
feat/finnish-plans
fix/crlf-quotes
docs/evaluation-score
chore/ci-secret-scan
```

Keep branches short-lived and aim to merge within a week.

## Before you commit

- Turn on the pre-commit hook once in each fresh clone: `git config core.hooksPath .githooks`. Before every commit, [`.githooks/pre-commit`](.githooks/pre-commit) runs Gitleaks on the staged changes, then the test suite on the staged files. If either fails, it refuses the commit and nothing is committed.
  - The hook needs Gitleaks and the `.venv` from the README's "Run it". A linked worktree uses the main clone's `.venv` unless it has its own. Without Gitleaks it refuses every commit, so a missing scanner can't let a secret through. Install it with `brew install gitleaks`, or from the [Gitleaks releases](https://github.com/gitleaks/gitleaks/releases), then check that `gitleaks version` works.
  - The hook doesn't read `.env`. Don't skip it with `git commit --no-verify`, and don't pipe its output: a pipe hides the exit code, which is how a Gitleaks warning was once ignored.
- Run `.venv/bin/python -m pytest`. It must pass.
- Secrets stay out of git. Keys live in your shell environment or in `.env`, which git ignores. `.env.example` holds the variable names with empty values.
- Real names, emails and other personal data stay out of git, in code, test data and docs alike.
- Commit messages have no `Co-Authored-By` trailer. This is the author's standing preference.

## Running the app

- To run your own copy without touching a server that is already running, use another port and keep its log: see "Run it" in [`README.md`](README.md).
- The dev server reloads on save, so install a new dependency before importing it. An import added before the install crashed the author's running server.
