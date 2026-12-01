# Metropolia Course Plan Assistant

A small Flask app that helps Metropolia teachers complete their course implementation plans: rule checks in Python find the missing parts (workload hours, grade weightings, AI-use statement, grade criteria), an LLM drafts each one, the same rules check the draft, and the teacher accepts, edits or rejects it.

Work in progress.

## Run it

No API key is needed.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py        # then open http://127.0.0.1:5001
```

Run the tests with `.venv/bin/python -m pytest`. They never call OpenAI.

Without a key the app uses a mock drafter and says so ("Mock AI: sample drafts"). To use OpenAI, set your own key before starting the app (see `.env.example`):

```sh
export OPENAI_API_KEY=...           # your own key
export OPENAI_MODEL=gpt-5.4-mini    # optional; this is the default
```

Only the pasted course description and plan text are sent to OpenAI.
