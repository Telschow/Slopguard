"""CSRF regression tests for the local API and UI.

Rules under test:
- Mutating /api/* endpoints called with cookie auth (no Authorization header) MUST present
  a valid X-CSRF-Token matching the sg_csrf cookie, else 403.
- Bearer-header auth is exempt (non-browser clients).
- HTML form POSTs (/ui/prefs, /analyze, /messages/<id>/feedback) require the form csrf field.
- The sg_csrf cookie is only (re)issued when the request carried no valid cookie, so a form
  rendered by page N still validates against the cookie sent with the POST from page N.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from slopguard.api import create_app


def _client(settings, with_bearer: bool = True) -> TestClient:
    headers = {"Authorization": "Bearer test-token"} if with_bearer else {}
    return TestClient(create_app(settings), headers=headers)


def test_api_post_cookie_auth_requires_csrf(settings) -> None:
    client = _client(settings, with_bearer=False)
    client.cookies.set("sg_auth", "test-token")
    r = client.post("/api/analyze", json={"text": "hello"})
    assert r.status_code == 403
    # with a valid token it passes
    client.get("/")
    cookie = client.cookies.get("sg_csrf")
    assert cookie
    r = client.post("/api/analyze", json={"text": "hello"}, headers={"X-CSRF-Token": cookie.split(".")[0]})
    assert r.status_code == 200


def test_api_post_bearer_auth_exempt_from_csrf(settings) -> None:
    client = _client(settings, with_bearer=True)
    r = client.post("/api/analyze", json={"text": "hello"})
    assert r.status_code == 200


def test_csrf_cookie_not_rotated_on_valid_cookie(settings) -> None:
    client = _client(settings, with_bearer=False)
    client.cookies.set("sg_auth", "test-token")
    r1 = client.get("/")
    cookie1 = r1.headers.get_list("set-cookie")
    sg1 = [c for c in cookie1 if c.startswith("sg_csrf=")]
    assert sg1, "first page render must issue sg_csrf"
    # second render with the valid cookie must NOT rotate it
    r2 = client.get("/messages")
    sg2 = [c for c in r2.headers.get_list("set-cookie") if c.startswith("sg_csrf=")]
    assert not sg2, "valid sg_csrf cookie must not be rotated (would break in-flight forms)"


def test_form_posts_require_csrf(settings) -> None:
    client = _client(settings, with_bearer=False)
    client.cookies.set("sg_auth", "test-token")
    client.get("/")
    cookie = client.cookies.get("sg_csrf")
    nonce = cookie.split(".")[0]
    # /ui/prefs without csrf -> 403
    assert client.post("/ui/prefs", data={"lang": "de", "csrf": ""}).status_code == 403
    # with valid nonce -> 303 and cookie set
    r = client.post("/ui/prefs", data={"lang": "de", "theme": "light", "csrf": nonce}, follow_redirects=False)
    assert r.status_code == 303
    assert any("sg_lang=de" in c for c in r.headers.get_list("set-cookie"))
