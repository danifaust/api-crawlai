from mycrawler.utils import REDACTED_VALUE, redact_headers


def test_redaction_case_insensitive() -> None:
    headers = {
        "Authorization": "secret",
        "X-Other": "value",
        "cookie": "session",
    }
    redacted = redact_headers(headers, ["authorization", "COOKIE"])
    assert redacted["Authorization"] == REDACTED_VALUE
    assert redacted["cookie"] == REDACTED_VALUE
    assert redacted["X-Other"] == "value"


def test_redaction_stable_order() -> None:
    headers = {"b": "2", "A": "1"}
    redacted = redact_headers(headers, [])
    assert list(redacted.keys()) == ["A", "b"]
