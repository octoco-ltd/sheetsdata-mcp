from __future__ import annotations

import asyncio
import inspect
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

import sheetsdata
from sheetsdata import AsyncSheetsData, NotReadyError, SheetsData, SheetsDataError, _client

Handler = Callable[[httpx.Request], httpx.Response]


def said(body: dict[str, Any], *, error: bool = False, structured: bool = True) -> httpx.Response:
    """A tool's answer as the server sends it: one server-sent event."""
    result: dict[str, Any] = {"content": [{"type": "text", "text": json.dumps(body)}]}
    if structured:
        result["structuredContent"] = body
    if error:
        result["isError"] = True
    message = json.dumps({"jsonrpc": "2.0", "id": 1, "result": result})
    return httpx.Response(
        200,
        text=f"event: message\r\ndata: {message}\r\n\r\n",
        headers={"content-type": "text/event-stream"},
    )


def client(handler: Handler, **options: Any) -> SheetsData:
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return SheetsData(http_client=http, **options)


def sent(request: httpx.Request) -> tuple[str, dict[str, Any]]:
    params = json.loads(request.content)["params"]
    return params["name"], params["arguments"]


@pytest.fixture(autouse=True)
def _no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SHEETSDATA_API_KEY", raising=False)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Time that passes only while the client sleeps."""
    now = [0.0]

    async def later(seconds: float) -> None:
        now[0] += seconds

    monkeypatch.setattr("sheetsdata._client.time.monotonic", lambda: now[0])
    monkeypatch.setattr("sheetsdata._client.time.sleep", lambda s: now.__setitem__(0, now[0] + s))
    monkeypatch.setattr("sheetsdata._client.asyncio.sleep", later)
    return now


@pytest.mark.parametrize("structured", [True, False])
def test_sends_what_was_given_and_returns_the_answer(structured: bool) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return said({"parts": ["LM358"]}, structured=structured)

    assert client(handler).search_parts("LM358 µ", limit=3) == {"parts": ["LM358"]}
    assert sent(requests[0]) == ("search_parts", {"query": "LM358 µ", "limit": 3})
    assert requests[0].headers["user-agent"] == f"sheetsdata-python/{sheetsdata.__version__}"
    assert "authorization" not in requests[0].headers


def test_the_key_is_the_argument_or_the_environments(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers.get("authorization"))
        return said({})

    monkeypatch.setenv("SHEETSDATA_API_KEY", " from-env\n")
    client(handler).search_parts("x")
    client(handler, api_key="given").search_parts("x")
    assert seen == ["Bearer from-env", "Bearer given"]


def test_a_refusal_is_an_error_with_its_type() -> None:
    body = {
        "error": "Too many calls",
        "error_type": "rate_limit",
        "retry_after": 30,
        "_meta": {"status_code": 429},
    }
    with pytest.raises(SheetsDataError, match="Too many calls") as caught:
        client(lambda _: said(body, error=True)).search_parts("x")
    error = caught.value
    assert (error.type, error.status_code, error.retry_after) == ("rate_limit", 429, 30.0)
    assert error.body == body


@pytest.mark.parametrize(
    ("response", "type_", "words"),
    [
        (httpx.Response(401, json={"error": "invalid_token"}), "invalid_api_key", "dashboard/keys"),
        (httpx.Response(502, text="<h1>Bad gateway</h1>"), "unavailable", "HTTP 502"),
        (httpx.Response(200, text=""), "unavailable", "without data"),
        (
            httpx.Response(400, json={"error": {"code": -32600, "message": "Bad request"}}),
            "error",
            "Bad request",
        ),
    ],
)
def test_an_answer_from_before_the_tool(response: httpx.Response, type_: str, words: str) -> None:
    with pytest.raises(SheetsDataError, match=words) as caught:
        client(lambda _: response).search_parts("x")
    assert caught.value.type == type_


def test_no_connection() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    with pytest.raises(SheetsDataError, match="Could not reach") as caught:
        client(handler).search_parts("x")
    assert caught.value.type == "unreachable"


EXTRACTING = {"status": "extracting", "message": "Reading it."}


def reading(times: int, waits: list[Any]) -> Handler:
    """The datasheet is ready after ``times`` answers that it is not."""

    def handler(request: httpx.Request) -> httpx.Response:
        waits.append(sent(request)[1].get("wait_seconds"))
        return said(EXTRACTING if len(waits) <= times else {"content": "pins"})

    return handler


def test_waits_for_a_datasheet_being_read(clock: list[float]) -> None:
    waits: list[Any] = []
    assert client(reading(3, waits)).read_datasheet("X", section="pinout") == {"content": "pins"}
    assert waits == [45, 45, 45, 45]
    assert clock[0] == 15  # answered at once each time: still 5 s apart


def test_gives_up_when_told_to(clock: list[float]) -> None:
    waits: list[Any] = []
    with pytest.raises(NotReadyError, match="Reading it") as caught:
        client(reading(99, waits)).read_datasheet("X", wait=12)
    assert waits == [12, 7, 2, 0]
    assert clock[0] == 12
    assert caught.value.body == EXTRACTING

    waits.clear()
    with pytest.raises(NotReadyError):
        client(reading(99, waits)).read_datasheet("X", wait=0)
    assert waits == [0]


def test_a_query_searches_the_datasheet() -> None:
    calls: list[tuple[str, dict[str, Any]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(sent(request))
        return said({})

    client(handler).read_datasheet("X", query="I2C address", wait=0)
    assert calls == [
        (
            "read_datasheet",
            {"part_number": "X", "mode": "search", "query": "I2C address", "wait_seconds": 0},
        )
    ]


def upload(calls: list[Any], *, stored: int = 200) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PUT":
            # The key is for SheetsData, not for the storage it points to.
            calls.append(("PUT", request.content, "authorization" in request.headers))
            return httpx.Response(stored)
        tool, arguments = sent(request)
        calls.append((tool, arguments))
        if tool == "request_datasheet_upload":
            return said(
                {
                    "upload_url": "https://files.example/x",
                    "upload_headers": {"Content-Type": "application/pdf"},
                    "upload_token": "t",
                }
            )
        return said({"status": "queued"})

    return handler


SHA = "739b9d664d77db3ee3cab40737c6386fb7b6ef9e00b31a434fd7680e69482ba0"  # of b"hai"


def test_uploads_a_pdf(tmp_path: Path) -> None:
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"hai")
    calls: list[Any] = []
    assert client(upload(calls), api_key="k").upload_datasheet("X", pdf) == {"status": "queued"}
    asked = {"part_number": "X", "expected_sha256": SHA, "size_bytes": 3}
    assert calls == [
        ("request_datasheet_upload", asked),
        ("PUT", b"hai", False),
        ("confirm_datasheet_upload", {"upload_token": "t"}),
    ]

    calls.clear()
    with pytest.raises(SheetsDataError):
        client(upload(calls, stored=403)).upload_datasheet("X", pdf)
    assert calls[-1][0] == "PUT"  # nothing to confirm


def test_the_async_client_does_the_same(clock: list[float], tmp_path: Path) -> None:
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"hai")
    calls: list[Any] = []
    waits: list[Any] = []

    async def main() -> None:
        def over(handler: Handler) -> httpx.AsyncClient:
            return httpx.AsyncClient(transport=httpx.MockTransport(handler))

        async with AsyncSheetsData(http_client=over(reading(2, waits))) as sd:
            assert await sd.read_datasheet("X") == {"content": "pins"}
        async with AsyncSheetsData("k", http_client=over(upload(calls))) as sd:
            assert await sd.upload_datasheet("X", pdf) == {"status": "queued"}
        async with AsyncSheetsData(
            http_client=over(lambda _: said({"error": "No"}, error=True))
        ) as sd:
            with pytest.raises(SheetsDataError, match="No"):
                await sd.compare_parts(["A", "B"])

    asyncio.run(main())
    assert len(waits) == 3
    assert [call[0] for call in calls] == [
        "request_datasheet_upload",
        "PUT",
        "confirm_datasheet_upload",
    ]


#: What the client itself fills in, or offers under another name.
FILLED_IN = {"read_datasheet": {"mode", "wait_seconds"}}
OWN = {"read_datasheet": {"wait"}}
WRAPPED = {"request_datasheet_upload", "confirm_datasheet_upload"}  # upload_datasheet


@pytest.mark.live
def test_the_methods_are_the_servers_tools() -> None:
    response = httpx.post(
        _client.BASE_URL,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers=_client._headers(None),
        timeout=60,
    )
    line = next(line for line in response.text.splitlines() if line.startswith("data:"))
    tools = {tool["name"]: tool["inputSchema"] for tool in json.loads(line[5:])["result"]["tools"]}
    methods = {
        name: set(inspect.signature(method).parameters) - {"self"}
        for name, method in inspect.getmembers(SheetsData, inspect.isfunction)
        if not name.startswith("_") and name not in {"call", "close", "upload_datasheet"}
    }
    assert methods.keys() | WRAPPED == tools.keys()
    for name, parameters in methods.items():
        offered = set(tools[name]["properties"]) - FILLED_IN.get(name, set())
        assert parameters - OWN.get(name, set()) == offered, name
