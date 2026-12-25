from __future__ import annotations

import asyncio
import inspect
import json
from collections.abc import Callable
from typing import Any, Literal, get_args, get_origin, get_type_hints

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
        "retry_after_seconds": 30,  # as services/usage_service.py on the server names it
        "_meta": {"status_code": 429},
    }
    with pytest.raises(SheetsDataError, match="Too many calls") as caught:
        client(lambda _: said(body, error=True)).search_parts("x")
    error = caught.value
    assert (error.type, error.status_code, error.retry_after) == ("rate_limit", 429, 30.0)
    assert error.body == body


def test_a_symbol_or_the_reason_there_is_none() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        _, arguments = sent(request)
        assert (arguments["section"], arguments["format"]) == ("pinout", "kicad_sym")
        if arguments["part_number"] == "TPS54302":
            return said({"file_name": "TPS54302.kicad_sym", "content": "(kicad_symbol_lib)"})
        refused = {"error": "No symbol: no pin table.", "error_type": "symbol_refused"}
        return said({**refused, "hint": "Read section='pinout'."}, error=True)

    sd = client(handler)
    symbol = sd.read_datasheet("TPS54302", section="pinout", format="kicad_sym")
    assert symbol["content"] == "(kicad_symbol_lib)"
    with pytest.raises(SheetsDataError, match="no pin table") as refusal:
        sd.read_datasheet("MBR120VLSFT1G", section="pinout", format="kicad_sym")
    assert refusal.value.type == "symbol_refused"
    assert refusal.value.body["hint"] == "Read section='pinout'."


def test_no_key_and_a_wrong_key_are_two_things() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "invalid_token"})

    with pytest.raises(SheetsDataError, match=r"needs an API key, or .* used up") as caught:
        client(handler).compare_parts(["A", "B"])
    assert caught.value.type == "account_required"
    with pytest.raises(SheetsDataError, match="not valid") as caught:
        client(handler, api_key="old").compare_parts(["A", "B"])
    assert (caught.value.type, caught.value.status_code) == ("invalid_api_key", 401)


HTML = "<h1>Bad gateway</h1>"


@pytest.mark.parametrize(
    ("response", "type_", "retry_after", "words"),
    [
        (httpx.Response(502, text=HTML), "unavailable", None, "HTTP 502"),
        (httpx.Response(503, text="", headers={"retry-after": "7"}), "unavailable", 7, "HTTP 503"),
        (httpx.Response(429, text="", headers={"retry-after": "9"}), "rate_limit", 9, "HTTP 429"),
        (httpx.Response(429, json={"error": "Slow", "retry_after": 5}), "rate_limit", 5, "Slow"),
        (httpx.Response(402, json={"error": "Cap", "error_type": "budget"}), "budget", None, "Cap"),
        (httpx.Response(400, json={"error": {"message": "Bad"}}), "validation_error", None, "Bad"),
        (
            httpx.Response(200, json={"error": {"code": -32601, "message": "What?"}}),
            "not_found",
            None,
            "What",
        ),
        (
            httpx.Response(
                200,
                json={"result": {"isError": True, "content": [{"type": "text", "text": "Boom"}]}},
            ),
            "error",
            None,
            "Boom",
        ),
        (httpx.Response(503, headers={"retry-after": "nan"}), "unavailable", None, "HTTP 503"),
        (httpx.Response(200, text=""), "invalid_response", None, "does not understand"),
        (httpx.Response(200, json=[1]), "invalid_response", None, "does not understand"),
        (httpx.Response(200, json={"result": None}), "invalid_response", None, "not understand"),
        (
            httpx.Response(200, json={"result": {"content": [{"type": "text", "text": "hi"}]}}),
            "invalid_response",
            None,
            "not understand",
        ),
    ],
)
def test_every_other_answer_is_one_kind_of_error(
    response: httpx.Response, type_: str, retry_after: float | None, words: str
) -> None:
    with pytest.raises(SheetsDataError, match=words) as caught:
        client(lambda _: response).search_parts("x")
    assert (caught.value.type, caught.value.retry_after) == (type_, retry_after)


def test_reads_the_stream_as_events() -> None:
    """Text with line separators of its own, progress first, an answer on two lines."""
    body = {"content": "a\u2028b\x85c", "error": None, "_meta": None}
    result = {"content": [{"type": "image"}, {"type": "text", "text": json.dumps(body)}]}
    answer = json.dumps({"result": result, "id": 1}, ensure_ascii=False, indent=1)
    lines = "\n".join(f"data: {line}" for line in answer.split("\n"))
    progress = 'data: {"method": "notifications/progress"}'
    stream = f": hello\n\nevent: message\n{progress}\n\nevent: message\n{lines}\n\n"
    response = httpx.Response(
        200, content=stream.encode(), headers={"content-type": "text/event-stream"}
    )
    assert client(lambda _: response).search_parts("x") == body


def test_follows_the_endpoint_when_it_moves() -> None:
    sd = SheetsData()
    sd._http._transport = httpx.MockTransport(
        lambda request: (
            said({"at": request.url.path})
            if request.url.path == "/new"
            else httpx.Response(307, headers={"location": "/new"})
        )
    )
    assert sd.search_parts("x") == {"at": "/new"}


def test_a_string_is_not_a_list_of_parts() -> None:
    sd = client(lambda _: said({}))
    with pytest.raises(TypeError, match="TPS54302"):
        sd.prefetch_datasheets("TPS54302")
    with pytest.raises(TypeError, match="mpn"):
        sd.check_bom({"mpn": "TPS54302"})  # type: ignore[dict-item]


def test_no_connection() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    with pytest.raises(SheetsDataError, match="Could not reach") as caught:
        client(handler).search_parts("x")
    assert caught.value.type == "unreachable"


EXTRACTING = {"status": "extracting", "message": "Reading it.", "retry_after": 60}
STAGES = ["resolving", "queued", "pending", "in_progress", "extracting"]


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


def test_waits_through_every_stage(clock: list[float]) -> None:
    left = [*STAGES]

    def handler(_: httpx.Request) -> httpx.Response:
        return said({"status": left.pop(0)} if left else {"content": "pins"})

    assert client(handler).read_datasheet("X") == {"content": "pins"}
    # Elsewhere such a word is the answer.
    assert client(lambda _: said({"status": "queued"})).call("x") == {"status": "queued"}


def test_gives_up_when_told_to(clock: list[float]) -> None:
    waits: list[Any] = []
    with pytest.raises(NotReadyError, match="Reading it") as caught:
        client(reading(99, waits)).read_datasheet("X", wait=12)
    assert waits == [12, 7, 2, 0]
    assert clock[0] == 12
    assert caught.value.body == EXTRACTING
    assert caught.value.retry_after == 60

    waits.clear()
    with pytest.raises(NotReadyError) as caught:
        client(reading(99, waits)).read_datasheet("X", wait=0)
    assert waits == [0]
    assert caught.value.type == "not_ready"

    waits.clear()
    client(reading(2, waits)).read_datasheet("X", wait=float("inf"))
    assert waits == [45, 45, 45]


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


def test_the_async_client_does_the_same(clock: list[float]) -> None:
    waits: list[Any] = []

    async def main() -> None:
        def over(handler: Handler) -> httpx.AsyncClient:
            return httpx.AsyncClient(transport=httpx.MockTransport(handler))

        async with AsyncSheetsData(http_client=over(reading(2, waits))) as sd:
            task = asyncio.create_task(sd.read_datasheet("X"))  # a coroutine, for the types too
            assert await task == {"content": "pins"}
        async with AsyncSheetsData(
            http_client=over(lambda _: said({"error": "No"}, error=True))
        ) as sd:
            with pytest.raises(SheetsDataError, match="No"):
                await sd.compare_parts(["A", "B"])

    asyncio.run(main())
    assert len(waits) == 3


#: What the client itself fills in, or offers under another name.
FILLED_IN = {"read_datasheet": {"mode", "wait_seconds"}}
OWN = {"read_datasheet": {"wait"}}
BY_CALL = {"request_datasheet_upload", "confirm_datasheet_upload"}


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
        if not name.startswith("_") and name not in {"call", "close"}
    }
    assert methods.keys() | BY_CALL == tools.keys()
    for name, parameters in methods.items():
        offered = set(tools[name]["properties"]) - FILLED_IN.get(name, set())
        assert parameters - OWN.get(name, set()) == offered, name
        for parameter, type_ in get_type_hints(getattr(SheetsData, name)).items():
            if choices := literals(type_):
                assert choices == set(tools[name]["properties"][parameter]["enum"]), parameter


def literals(type_: Any) -> set[Any]:
    if get_origin(type_) is Literal:
        return set(get_args(type_))
    return {choice for part in get_args(type_) for choice in literals(part)}
