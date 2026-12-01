import pytest


@pytest.fixture(autouse=True)
def no_openai_key(monkeypatch):
    """Tests never reach the live OpenAI API, even when the developer's shell has a key set."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
