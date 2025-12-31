from mycrawler.utils import detect_json_bytes, is_json_like


def test_detect_json_with_content_type() -> None:
    body = b"{\"a\": 1}"
    result = detect_json_bytes(body, "application/json")
    assert result.parsed_ok is True
    assert result.parsed == {"a": 1}


def test_detect_json_with_bracket_prefix() -> None:
    body = b"  [1, 2, 3]"
    assert is_json_like(body, None) is True
    result = detect_json_bytes(body, None)
    assert result.parsed_ok is True


def test_detect_json_negative() -> None:
    body = b"not json"
    assert is_json_like(body, "text/plain") is False
    result = detect_json_bytes(body, "text/plain")
    assert result.parsed_ok is False
