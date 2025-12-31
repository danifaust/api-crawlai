from mycrawler.utils import normalize_path


def test_normalize_path_with_int_segment() -> None:
    url = "https://example.local/users/123/profile"
    assert normalize_path(url) == "/users/{id}/profile"


def test_normalize_path_with_uuid_segment() -> None:
    url = "https://example.local/items/550e8400-e29b-41d4-a716-446655440000"
    assert normalize_path(url) == "/items/{uuid}"


def test_normalize_path_root() -> None:
    assert normalize_path("https://example.local") == "/"
