import asyncio

import httpx
import pytest

from uzh_crawler.scrape import fetch

URL = "https://www.oec.uzh.ch/dam/plan.pdf"


def _download(*answers):
    """Download once; each request gets the next answer, an exception or a response."""
    left = list(answers)

    def handler(request: httpx.Request) -> httpx.Response:
        answer = left.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    async def go():
        async with fetch.make_client(concurrency=1, transport=httpx.MockTransport(handler), trust_env=False) as client:
            return await fetch.download(client, URL)

    return asyncio.run(go()), len(answers) - len(left)


def _pdf() -> httpx.Response:
    return httpx.Response(200, content=b"%PDF-1.7", headers={"content-type": "application/pdf"})


@pytest.mark.parametrize("cut", [httpx.RemoteProtocolError("ConnectionTerminated"), httpx.ReadError("reset")])
def test_a_download_whose_connection_is_cut_is_sent_once_more(cut):
    result, requests = _download(cut, _pdf())
    assert (result.kind, result.body, requests) == ("ok", b"%PDF-1.7", 2)
    result, requests = _download(cut, cut, _pdf())
    assert (result.kind, requests) == ("failed", 2) and type(cut).__name__ in result.error


def test_other_failures_are_not_sent_again():
    result, requests = _download(httpx.ConnectTimeout("slow"), _pdf())
    assert (result.kind, requests) == ("failed", 1)
    result, requests = _download(httpx.Response(404), _pdf())
    assert (result.kind, result.error, requests) == ("failed", "HTTP 404", 1)


@pytest.mark.parametrize("declared", [True, False])
def test_a_response_above_the_limit_is_refused(monkeypatch, declared):
    monkeypatch.setattr(fetch, "MAX_BYTES", 100)

    async def chunks():
        for _ in range(3):
            yield b"x" * 60

    big = httpx.Response(200, content=b"x" * 180 if declared else chunks(), headers={"content-type": "application/pdf"})
    result, _ = _download(big)
    assert (result.kind, result.body) == ("failed", None) and "larger than 100 bytes" in result.error
