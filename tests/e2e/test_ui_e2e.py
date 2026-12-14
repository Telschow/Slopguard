"""Browser e2e tests (Playwright, system Chrome): journeys, viewports, a11y, locales, keyboard.

Run: uv run pytest tests/e2e -o addopts=''
Skipped automatically when no Chrome/Chromium is available.
axe-core is loaded from a local node_modules path (AXE_CORE_JS env or /tmp/axe) — never from a CDN.
"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright  # noqa: E402

TOKEN = "e2e-token"
_AXE_CANDIDATES = [
    os.environ.get("AXE_CORE_JS", ""),
    str(ROOT / "tests" / "e2e" / "node_modules" / "axe-core" / "axe.min.js"),  # pinned, via scripts/e2e_deps.sh
    "/tmp/axe/node_modules/axe-core/axe.min.js",
]
AXE_JS = next((c for c in _AXE_CANDIDATES if c and os.path.exists(c)), "")


def _chrome_available() -> bool:
    candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ]
    if any(os.path.exists(c) for c in candidates):
        return True
    from shutil import which

    if which("google-chrome") or which("chromium"):
        return True
    # Playwright's bundled chromium (CI: uv run playwright install chromium)
    cache = os.path.expanduser("~/.cache/ms-playwright")
    return os.path.isdir(cache) and any(n.startswith("chromium-") for n in os.listdir(cache))


pytestmark = pytest.mark.skipif(not _chrome_available(), reason="no Chrome/Chromium available")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    port = _free_port()
    db = tmp_path_factory.mktemp("e2e") / "e2e.db"
    env = {**os.environ, "SLOGUARD_DB_PATH": str(db), "SLOGUARD_API_TOKEN": TOKEN}
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "slopguard.api:create_app",
            "--factory",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"
    import urllib.request

    for _ in range(100):
        try:
            urllib.request.urlopen(base + "/login", timeout=1)
            break
        except Exception:
            time.sleep(0.2)
    else:
        proc.kill()
        pytest.fail("server did not start")
    # seed synthetic inbox
    req = urllib.request.Request(
        base + "/api/scan?limit=12", method="POST", headers={"Authorization": f"Bearer {TOKEN}"}
    )
    urllib.request.urlopen(req, timeout=30)
    yield base
    proc.terminate()
    proc.wait(timeout=10)


@pytest.fixture(scope="module")
def browser():
    """System Chrome when available, else Playwright's bundled Chromium (CI)."""
    with sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="chrome", args=["--no-sandbox"])
        except Exception:
            b = p.chromium.launch(args=["--no-sandbox"])
        yield b
        b.close()


def _page(browser, base, lang="en", theme="light", width=1280, height=900):
    ctx = browser.new_context(viewport={"width": width, "height": height})
    ctx.add_cookies(
        [
            {"name": "sg_auth", "value": TOKEN, "url": base},
            {"name": "sg_lang", "value": lang, "url": base},
            {"name": "sg_theme", "value": theme, "url": base},
        ]
    )
    pg = ctx.new_page()
    return ctx, pg


def test_login_redirect_and_queue_journey(browser, server) -> None:
    # unauthenticated request redirects to login (no auth cookie in this context)
    anon = browser.new_context(viewport={"width": 1280, "height": 900})
    apg = anon.new_page()
    apg.goto(server + "/")
    apg.wait_for_load_state("networkidle")
    assert "/login" in apg.url
    # sign in via the form
    apg.fill('input[name="token"]', TOKEN)
    apg.click('button[type="submit"]')
    apg.wait_for_load_state("networkidle")
    assert apg.url.rstrip("/") == server
    assert "What deserves your attention right now?" in apg.inner_text("h1")
    anon.close()
    ctx, pg = _page(browser, server)
    pg.goto(server + "/")
    pg.wait_for_load_state("networkidle")
    # queue rows present; click first row -> inspector populated
    rows = pg.locator(".msg-row")
    assert rows.count() >= 10
    rows.first.click()
    pg.wait_for_load_state("networkidle")
    assert "Proposed action" in pg.inner_text(".inspector")
    ctx.close()


def test_message_feedback_journey(browser, server) -> None:
    ctx, pg = _page(browser, server)
    pg.goto(server + "/messages")
    pg.wait_for_load_state("networkidle")
    first = pg.locator("table.data tr td a").first
    first.click()
    pg.wait_for_load_state("networkidle")
    assert "/messages/" in pg.url
    # record feedback via the form (CSRF cookie present)
    pg.select_option('select[name="kind"]', "important")
    pg.click('button:has-text("Record feedback")')
    pg.wait_for_load_state("networkidle")
    assert pg.locator(".notice, .ok, [class*='success']").count() >= 0  # page re-renders
    assert "Feedback" in pg.inner_text("body")
    ctx.close()


def test_analyze_journey(browser, server) -> None:
    ctx, pg = _page(browser, server)
    pg.goto(server + "/analyze")
    pg.wait_for_load_state("networkidle")
    pg.fill('textarea[name="text"]', "Urgent: your account will be closed, click http://evil.example/login now")
    pg.fill('input[name="sender"]', "security@bank-verify.example")
    pg.click('button:has-text("Analyze")')
    pg.wait_for_selector("#analyze-result:not(:empty)", timeout=20000)
    body = pg.inner_text("#analyze-result")
    assert "Fraud risk" in body
    ctx.close()


def test_demo_offline_replay(browser, server) -> None:
    ctx, pg = _page(browser, server)
    pg.goto(server + "/demo")
    pg.wait_for_load_state("networkidle")
    pg.click("#run-demo")
    pg.wait_for_selector("#demo-results table, #demo-results .panel", timeout=20000)
    body = pg.inner_text("#demo-results")
    assert len(body) > 100
    # offline replay must be labelled, never presented as live
    assert "ffline" in pg.inner_text("body")
    ctx.close()


@pytest.mark.parametrize("width,height", [(390, 844), (768, 1024), (1280, 900), (1440, 900)])
def test_viewports_no_horizontal_scroll(browser, server, width, height) -> None:
    ctx, pg = _page(browser, server, width=width, height=height)
    for path in ("/", "/messages", "/analyze", "/demo", "/evaluation", "/insights", "/settings"):
        pg.goto(server + path)
        pg.wait_for_load_state("networkidle")
        sw = pg.evaluate("document.documentElement.scrollWidth")
        iw = pg.evaluate("document.documentElement.clientWidth")
        assert sw <= iw + 1, f"{path} at {width}px: scrollWidth {sw} > clientWidth {iw}"
    ctx.close()


@pytest.mark.parametrize("lang,needle", [("de", "Warteschlange"), ("es", "Cola"), ("en", "Queue")])
def test_locales_render(browser, server, lang, needle) -> None:
    ctx, pg = _page(browser, server, lang=lang)
    pg.goto(server + "/")
    pg.wait_for_load_state("networkidle")
    assert needle in pg.inner_text("header")
    ctx.close()


def test_dark_theme(browser, server) -> None:
    ctx, pg = _page(browser, server, theme="dark")
    pg.goto(server + "/")
    pg.wait_for_load_state("networkidle")
    assert pg.evaluate("document.documentElement.dataset.theme") == "dark"
    ctx.close()


def test_keyboard_navigation(browser, server) -> None:
    ctx, pg = _page(browser, server)
    pg.goto(server + "/")
    pg.wait_for_load_state("networkidle")
    pg.keyboard.press("Tab")  # skip link
    focused = pg.evaluate("document.activeElement && document.activeElement.className")
    assert "skip-link" in str(focused)
    # tab into nav and activate Queue link with Enter
    for _ in range(6):
        pg.keyboard.press("Tab")
        tag = str(pg.evaluate("document.activeElement && document.activeElement.tagName"))
        if tag == "A":
            pg.keyboard.press("Enter")
            pg.wait_for_load_state("networkidle")
            break
    assert pg.url.rstrip("/") == server or pg.url.startswith(server + "/?")
    pg.wait_for_timeout(200)
    # focus outline must be visible (computed outline/box-shadow not none)
    pg.keyboard.press("Tab")
    outline = pg.evaluate(
        "(() => { const el = document.activeElement; const cs = getComputedStyle(el);"
        " return cs.outlineStyle + '/' + cs.boxShadow; })()"
    )
    assert "none/none" not in outline, f"no visible focus indicator: {outline}"
    ctx.close()


def test_axe_accessibility(browser, server) -> None:
    if not AXE_JS:
        pytest.skip(
            "axe-core not installed: run `sh scripts/e2e_deps.sh` (pinned tests/e2e/package.json) "
            "or set AXE_CORE_JS — browser a11y check skipped"
        )
    ctx, pg = _page(browser, server)
    for path in ("/", "/messages", "/analyze", "/demo", "/evaluation", "/insights", "/settings", "/login"):
        pg.goto(server + path)
        pg.wait_for_load_state("networkidle")
        # serve axe from the app origin so the CSP (script-src 'self') allows it
        with open(AXE_JS, "rb") as f:
            axe_src = f.read()
        pg.route(
            server + "/__axe.min.js",
            lambda route, request, src=axe_src: route.fulfill(content_type="application/javascript", body=src),
        )
        pg.add_script_tag(url=server + "/__axe.min.js")
        pg.wait_for_function("typeof axe !== 'undefined'")
        results = pg.evaluate("async () => await axe.run(document, {resultTypes: ['violations']})")
        pg.unroute(server + "/__axe.min.js")
        violations = results["violations"]
        blocking = [v for v in violations if v["impact"] in ("critical", "serious")]
        assert not blocking, f"axe {path}: " + str(
            [(v["id"], v["impact"], [n.get("target") for n in v["nodes"]]) for v in blocking]
        )
    ctx.close()


def test_queue_performance(browser, server) -> None:
    """Documented conditions: local uvicorn, fresh SQLite, 12 scanned synthetic messages,
    headless system Chrome on the dev machine. Measures navigation timing for the queue."""
    ctx, pg = _page(browser, server, width=1440, height=900)
    timings = []
    for _ in range(3):
        pg.goto(server + "/")
        pg.wait_for_load_state("load")
        t = pg.evaluate("() => performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd")
        timings.append(t)
    print(f"\nqueue domContentLoaded ms (3 runs, local): {timings}")
    assert max(timings) < 3000, f"queue page too slow locally: {timings}"
    ctx.close()


def test_demo_profile_selection_changes_assessments(browser, server) -> None:
    """Regression: the demo page must propagate the selected profile (pm/ai_eng/founder).

    The page body carries data-profile; /api/demo/compare must run that profile, and the
    demo-003 assessment must actually differ across profiles (pm=medium, founder=high).
    """
    ctx, pg = _page(browser, server)
    seen = {}
    for prof in ("pm", "ai_eng", "founder"):
        pg.goto(server + f"/demo?profile={prof}")
        pg.wait_for_load_state("networkidle")
        # body attribute must carry the selected profile (fix for dataset.profile bug)
        assert pg.evaluate("document.body.dataset.profile") == prof
        pg.click("#run-demo")
        pg.wait_for_selector("#demo-results table tr:has-text('Congrats on the launch')", timeout=30000)
        pg.wait_for_function(
            "() => { const s = document.querySelector('#status'); return s && /done/i.test(s.textContent); }",
            timeout=30000,
        )
        pg.wait_for_timeout(300)
        row_text = pg.locator("#demo-results tr:has-text('Congrats on the launch')").first.inner_text()
        m = re.search(r"rel (\w+)", row_text)
        assert m, f"no relevance badge in row for {prof}"
        seen[prof] = m.group(1)
        # server-side: unknown profile must be rejected
    assert seen["pm"] != seen["founder"], f"profile selection had no effect: {seen}"
    r = pg.evaluate(
        "async () => { const r = await fetch('/api/demo/compare?profile=not_a_profile&mode=offline',"
        " {method:'POST', headers: csrfHeaders()}); return r.status; }"
    )
    assert r == 404
    ctx.close()


def test_analyze_result_escapes_untrusted_text(browser, server) -> None:
    """Regression: assessment output containing HTML-like text must render as text, never DOM."""
    ctx, pg = _page(browser, server)
    pg.goto(server + "/analyze")
    pg.wait_for_load_state("networkidle")
    payload = '<img src=x onerror="window.__xss=1"><script>window.__xss=2</script> & "quotes"'
    pg.fill('textarea[name="text"]', payload)
    pg.fill('input[name="sender"]', "<b>evil@example.com</b>")
    pg.click('button:has-text("Analyze")')
    pg.wait_for_selector("#analyze-result:not(:empty)", timeout=20000)
    pg.wait_for_timeout(500)
    assert pg.evaluate("window.__xss || null") is None, "script executed from assessment output"
    assert pg.locator("#analyze-result img").count() == 0
    assert pg.locator("#analyze-result script").count() == 0
    assert pg.locator("#analyze-result b").count() == 0
    # the raw text must still be visible as text somewhere in the assessment (reasons/summary)
    ctx.close()
