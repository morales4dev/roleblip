import sys
from types import ModuleType, SimpleNamespace

from roleblip.util.capture_page import capture_page, capture_pages


URLS = (
    "https://example.com/first",
    "https://example.com/second",
)


class FakePlaywrightError(Exception):
    pass


class FakePlaywrightTimeoutError(FakePlaywrightError):
    pass


def install_playwright_mock(monkeypatch, page):
    calls = {"connect": [], "manager_exit": 0}

    class Context:
        pages = [page]

        def close(self):
            calls["context_close"] = calls.get("context_close", 0) + 1

    context = Context()

    class Browser:
        contexts = [context]

    class Chromium:
        def connect_over_cdp(self, url):
            calls["connect"].append(url)
            return Browser()

    class Manager:
        def __enter__(self):
            return SimpleNamespace(chromium=Chromium())

        def __exit__(self, *args):
            calls["manager_exit"] += 1

    playwright_module = ModuleType("playwright")
    playwright_module.__path__ = []
    sync_api = ModuleType("playwright.sync_api")
    sync_api.Error = FakePlaywrightError
    sync_api.TimeoutError = FakePlaywrightTimeoutError
    sync_api.sync_playwright = Manager
    monkeypatch.setitem(sys.modules, "playwright", playwright_module)
    monkeypatch.setitem(sys.modules, "playwright.sync_api", sync_api)
    return calls


class FakePage:
    def __init__(self, failing_urls=()):
        self.failing_urls = set(failing_urls)
        self.visited = []
        self.selectors = []
        self.current_url = ""
        self.timeouts = []

    @property
    def url(self):
        return self.current_url

    def goto(self, url, *, wait_until):
        assert wait_until == "domcontentloaded"
        self.visited.append(url)
        self.current_url = url
        if url in self.failing_urls:
            raise FakePlaywrightTimeoutError("navigation timeout")
        return SimpleNamespace(status=200, url=url, headers={})

    def wait_for_selector(self, selector, *, timeout):
        self.selectors.append((selector, timeout))

    def wait_for_timeout(self, timeout):
        self.timeouts.append(timeout)

    def content(self):
        return f"<html>{self.current_url}</html>"


def test_capture_pages_reuses_one_persistent_context_and_page(monkeypatch):
    page = FakePage()
    calls = install_playwright_mock(monkeypatch, page)

    outcomes = list(capture_pages(URLS))

    assert calls["connect"] == ["http://localhost:9222"]
    assert page.visited == list(URLS)
    assert page.selectors == [
        ("main", 15000),
        ("main", 15000),
    ]
    assert [outcome.html for outcome in outcomes] == [
        f"<html>{url}</html>" for url in URLS
    ]
    assert all(outcome.error is None for outcome in outcomes)
    assert calls["context_close"] == 1
    assert calls["manager_exit"] == 1


def test_capture_pages_returns_individual_failure_and_continues(monkeypatch):
    page = FakePage(failing_urls=(URLS[0],))
    calls = install_playwright_mock(monkeypatch, page)

    outcomes = list(capture_pages(URLS))

    assert [outcome.url for outcome in outcomes] == list(URLS)
    assert outcomes[0].html is None
    assert outcomes[0].error is not None
    assert outcomes[1].html == f"<html>{URLS[1]}</html>"
    assert page.visited == list(URLS)
    assert calls["context_close"] == 1


def test_capture_pages_closes_context_when_iteration_stops(monkeypatch):
    page = FakePage()
    calls = install_playwright_mock(monkeypatch, page)
    outcomes = capture_pages(URLS)

    next(outcomes)
    outcomes.close()

    assert calls["context_close"] == 1
    assert calls["manager_exit"] == 1


def test_capture_page_preserves_single_url_file_output(tmp_path, monkeypatch):
    page = FakePage()
    calls = install_playwright_mock(monkeypatch, page)
    output = tmp_path / "nested" / "capture.html"

    saved = capture_page(URLS[0], output)

    assert saved == output
    assert output.read_text(encoding="utf-8") == f"<html>{URLS[0]}</html>"
    assert calls["context_close"] == 1
