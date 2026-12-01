"""Which drafter the app picks. The OpenAI drafter itself is measured by the evaluation script, not here."""

from course_plan.drafter import MockDrafter, OpenAIDrafter, choose_drafter


def test_no_key_means_the_mock_drafter():
    assert isinstance(choose_drafter(), MockDrafter)


def test_a_key_means_the_openai_drafter_with_the_model_from_the_environment(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-a-real-key")
    monkeypatch.setenv("OPENAI_MODEL", "some-model")

    drafter = choose_drafter()

    assert isinstance(drafter, OpenAIDrafter)
    assert drafter.is_mock is False
    assert drafter.model == "some-model"


def test_the_model_has_a_default(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-a-real-key")
    monkeypatch.delenv("OPENAI_MODEL", raising=False)

    assert choose_drafter().model


def test_a_failed_call_logs_the_error_type_but_never_its_message(monkeypatch, caplog):
    """OpenAI's error text for a wrong key ends with part of the key, so it must not reach the log."""
    import openai

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-a-real-key")
    drafter = OpenAIDrafter()

    class FailingCompletions:
        def create(self, **kwargs):
            raise openai.OpenAIError("Incorrect API key provided: sk-proj-****abcd")

    drafter.client = type("Client", (), {"chat": type("Chat", (), {"completions": FailingCompletions()})()})()

    with caplog.at_level("INFO"):
        assert drafter.draft("workload", "course", "plan") == ""

    assert "ERROR  OpenAIError" in caplog.text
    assert "sk-" not in caplog.text
