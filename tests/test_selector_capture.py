from mycrawler.profile_create import build_profile_from_capture


def test_profile_build_from_capture() -> None:
    capture = [
        {"primary": "#user", "fallbacks": ["input[name=\"user\"]"]},
        {"primary": "#pass", "fallbacks": []},
        {"primary": "button[type=\"submit\"]", "fallbacks": ["form button"]},
    ]

    profile = build_profile_from_capture(
        "https://example.local/login", "https://example.local", capture
    )

    selectors = profile["login"]["selectors"]
    assert selectors["username"]["primary"] == "#user"
    assert selectors["password"]["primary"] == "#pass"
    assert selectors["submit"]["fallbacks"] == ["form button"]

    steps = profile["login"]["steps"]
    assert steps[0]["action"] == "fill"
    assert steps[2]["action"] == "click"
