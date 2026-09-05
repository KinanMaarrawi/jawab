"""The rate limit guards the endpoints that spend money, so its edges are worth pinning."""

import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))

import ratelimit  # noqa: E402
from fastapi import HTTPException  # noqa: E402


class FakeClient:
    def __init__(self, host):
        self.host = host


class FakeRequest:
    def __init__(self, host="1.2.3.4", forwarded=None):
        self.client = FakeClient(host)
        self.headers = {"x-forwarded-for": forwarded} if forwarded else {}


@pytest.fixture(autouse=True)
def clean_state():
    ratelimit._hits.clear()
    yield
    ratelimit._hits.clear()


def test_requests_under_the_limit_pass(monkeypatch):
    monkeypatch.setattr(ratelimit, "LIMIT", 3)
    for _ in range(3):
        ratelimit.rate_limit(FakeRequest())


def test_the_request_over_the_limit_is_refused(monkeypatch):
    monkeypatch.setattr(ratelimit, "LIMIT", 3)
    for _ in range(3):
        ratelimit.rate_limit(FakeRequest())
    with pytest.raises(HTTPException) as caught:
        ratelimit.rate_limit(FakeRequest())
    assert caught.value.status_code == 429
    assert int(caught.value.headers["Retry-After"]) > 0


def test_clients_are_counted_separately(monkeypatch):
    monkeypatch.setattr(ratelimit, "LIMIT", 1)
    ratelimit.rate_limit(FakeRequest(host="1.1.1.1"))
    ratelimit.rate_limit(FakeRequest(host="2.2.2.2"))  # must not inherit the first client's count


def test_the_window_slides(monkeypatch):
    monkeypatch.setattr(ratelimit, "LIMIT", 2)
    monkeypatch.setattr(ratelimit, "WINDOW_SECONDS", 0.05)
    ratelimit.rate_limit(FakeRequest())
    ratelimit.rate_limit(FakeRequest())
    with pytest.raises(HTTPException):
        ratelimit.rate_limit(FakeRequest())
    time.sleep(0.06)
    ratelimit.rate_limit(FakeRequest())  # the window has moved past the first two


def test_a_limit_of_zero_disables_it(monkeypatch):
    monkeypatch.setattr(ratelimit, "LIMIT", 0)
    for _ in range(50):
        ratelimit.rate_limit(FakeRequest())


def test_only_the_first_forwarded_hop_identifies_the_client():
    assert ratelimit.client_key(FakeRequest(forwarded="9.9.9.9, 10.0.0.1, 10.0.0.2")) == "9.9.9.9"


def test_socket_address_is_used_when_there_is_no_proxy_header():
    assert ratelimit.client_key(FakeRequest(host="5.5.5.5")) == "5.5.5.5"


def test_idle_clients_are_pruned(monkeypatch):
    monkeypatch.setattr(ratelimit, "LIMIT", 5)
    monkeypatch.setattr(ratelimit, "MAX_TRACKED_CLIENTS", 2)
    monkeypatch.setattr(ratelimit, "WINDOW_SECONDS", 0.01)
    for i in range(5):
        ratelimit.rate_limit(FakeRequest(host=f"10.0.0.{i}"))
    time.sleep(0.02)
    ratelimit.rate_limit(FakeRequest(host="10.0.0.99"))
    assert len(ratelimit._hits) < 5, "stale clients were never dropped"
