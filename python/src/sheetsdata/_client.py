"""The client: one method per SheetsData tool, as a blocking and an async class.

Each call is one POST to the hosted MCP endpoint, which keeps no session.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from abc import ABC, abstractmethod
from collections.abc import Coroutine, Iterable, Iterator, Mapping
from types import TracebackType
from typing import Any, Generic, Literal, TypeAlias, TypeVar

import httpx

BASE_URL = "https://mcp.sheetsdata.com/mcp"

#: How long the server holds a call open for a datasheet still being read.
_MAX_WAIT = 45
#: A new datasheet takes about 2.5 minutes, 12 at worst.
_DEFAULT_WAIT = 900.0
#: For the client made here; one that is passed in keeps its own.
_OPTIONS: dict[str, Any] = {
    "timeout": httpx.Timeout(_MAX_WAIT + 120.0, connect=15.0),
    "follow_redirects": True,
}
#: What a datasheet's status may be before it can be read.
_NOT_READY = frozenset({"extracting", "queued", "pending", "resolving", "in_progress"})
#: JSON-RPC's codes for a call that reached no tool, as HTTP has them.
_RPC = {-32700: 400, -32600: 400, -32602: 400, -32601: 404}
#: The type of a refusal that names none.
_TYPES = {
    400: "validation_error",
    402: "payment_required",
    403: "forbidden",
    404: "not_found",
    429: "rate_limit",
}

Json: TypeAlias = dict[str, Any]
#: What a call returns: the answer, or a coroutine of it.
R = TypeVar("R")

Distributor: TypeAlias = Literal["jlcpcb", "digikey", "mouser"]
Distributors: TypeAlias = Literal["all", "jlcpcb", "digikey", "mouser"]


class SheetsDataError(Exception):
    """A call that was refused or failed.

    ``type`` is a stable name (``not_found``, ``validation_error``,
    ``rate_limit``, ``account_required`` ...), ``status_code`` its HTTP
    equivalent (0 when nothing answered), ``retry_after`` the seconds to wait
    before trying again, when the server says, and ``body`` the whole answer.
    """

    def __init__(
        self,
        message: str,
        *,
        type: str = "error",
        status_code: int = 0,
        retry_after: float | None = None,
        body: Json | None = None,
    ) -> None:
        super().__init__(message)
        self.type = type
        self.status_code = status_code
        self.retry_after = retry_after
        self.body: Json = body or {}


class NotReadyError(SheetsDataError):
    """The datasheet is still being read. Ask again later: it goes on meanwhile.

    ``body["status"]`` says how far it is.
    """


def _headers(api_key: str | None) -> dict[str, str]:
    from sheetsdata import __version__

    headers = {
        "Accept": "application/json, text/event-stream",
        "User-Agent": f"sheetsdata-python/{__version__}",
    }
    if key := (api_key or os.environ.get("SHEETSDATA_API_KEY") or "").strip():
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _request(tool: str, arguments: Mapping[str, Any]) -> Json:
    given = {name: value for name, value in arguments.items() if value is not None}
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": given},
    }


def _messages(response: httpx.Response) -> Iterator[Any]:
    """The JSON messages of an answer: the body, or a stream's events."""
    text = response.content.decode("utf-8", "replace")
    if response.headers.get("content-type", "").startswith("text/event-stream"):
        # Not splitlines(): a datasheet's text may hold other line separators.
        lines = text.replace("\r\n", "\n").replace("\r", "\n")
        events = [
            "\n".join(
                line[5:].removeprefix(" ") for line in event.split("\n") if line[:5] == "data:"
            )
            for event in lines.split("\n\n")
        ]
    else:
        events = [text]
    for event in events:
        try:
            yield json.loads(event)
        except ValueError:
            continue


def _dict(value: Any) -> Json:
    return value if isinstance(value, dict) else {}


def _seconds(value: Any) -> float | None:
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return None
    return seconds if 0 <= seconds < float("inf") else None


def _wait_said(body: Json) -> float | None:
    """A limit says ``retry_after_seconds``, a datasheet being read ``retry_after``."""
    seconds = _seconds(body.get("retry_after_seconds"))
    return _seconds(body.get("retry_after")) if seconds is None else seconds


def _refusal(response: httpx.Response, body: Json, status: int = 0) -> SheetsDataError:
    status = status or response.status_code
    error = body.get("error")
    said = _dict(error).get("message") or error or body.get("message")
    type_ = body.get("error_type") or _TYPES.get(status) or "error"
    if status == 401:
        if "authorization" in response.request.headers:
            type_ = "invalid_api_key"
            said = "This API key is not valid. Create one at https://sheetsdata.com/dashboard/keys."
        else:
            type_ = "account_required"
            # The server gives one answer for both.
            said = (
                "This needs an API key, or the few calls without one are used up for now. "
                "A key is free: https://sheetsdata.com/dashboard/keys. "
                "Set it as SHEETSDATA_API_KEY."
            )
    elif status >= 500 and not said:
        type_ = "unavailable"
        said = f"SheetsData is not available (HTTP {status}). Try again later."
    retry = _wait_said(body)
    return SheetsDataError(
        str(said or f"SheetsData refused the call (HTTP {status})."),
        type=str(type_),
        status_code=status,
        retry_after=_seconds(response.headers.get("retry-after")) if retry is None else retry,
        body=body,
    )


def _answer(response: httpx.Response, not_ready: frozenset[str]) -> Json:
    """The tool's answer. Raises for a refusal, wherever it is said."""
    messages = [message for message in _messages(response) if isinstance(message, dict)]
    # A stream may send progress first.
    message = next((m for m in messages if "result" in m or "error" in m), None)
    if message is None or "result" not in message:
        if message is None and response.is_success:
            raise _unexpected(response)
        refused = message or {}
        code: Any = _dict(refused.get("error")).get("code")
        raise _refusal(response, refused, _RPC.get(code, 0))

    result = _dict(message["result"])
    body: Any = result.get("structuredContent")
    if not isinstance(body, dict):
        texts = [_dict(item).get("text") for item in result.get("content") or ()]
        text = next((text for text in texts if isinstance(text, str)), "")
        try:
            body = json.loads(text)
        except ValueError:
            body = {"error": text} if text and result.get("isError") else None
    if not isinstance(body, dict):
        raise _unexpected(response)
    if result.get("isError") or (body.get("error") and body.get("error_type")):
        status = _dict(body.get("_meta")).get("status_code")
        raise _refusal(response, body, status if isinstance(status, int) else 0)
    if body.get("status") in not_ready:
        raise NotReadyError(
            str(body.get("message") or "The datasheet is still being read."),
            type="not_ready",
            status_code=202,
            retry_after=_wait_said(body),
            body=body,
        )
    return body


def _unexpected(response: httpx.Response) -> SheetsDataError:
    return SheetsDataError(
        "SheetsData sent an answer this package does not understand.",
        type="invalid_response",
        status_code=response.status_code,
    )


def _unreachable(error: httpx.HTTPError) -> SheetsDataError:
    return SheetsDataError(f"Could not reach SheetsData: {error!r}", type="unreachable")


def _many(values: Iterable[Any] | None) -> list[Any] | None:
    if isinstance(values, str | bytes | Mapping):  # would be sent as its letters or keys
        raise TypeError(f"Expected a list, not {values!r}")
    return None if values is None else list(values)


class _Tools(ABC, Generic[R]):
    """The tools. Arguments left out are left to the server's defaults."""

    @abstractmethod
    def call(self, tool: str, /, **arguments: Any) -> R:
        """Call any tool by its name, also one newer than this package."""

    @abstractmethod
    def _call_waiting(self, wait: float, tool: str, arguments: Json) -> R: ...

    # --- find parts -------------------------------------------------------

    def search_parts(
        self,
        query: str,
        *,
        limit: int | None = None,
        providers: Distributors | None = None,
        verbose: bool | None = None,
    ) -> R:
        """Look up a part number, LCSC number or keyword at JLCPCB, Mouser and DigiKey."""
        return self.call(
            "search_parts", query=query, limit=limit, providers=providers, verbose=verbose
        )

    def find_parts(
        self,
        query: str | None = None,
        *,
        constraints: Iterable[str | Mapping[str, str]] | None = None,
        package: str | None = None,
        in_stock: bool | None = None,
        distributor: Distributor | None = None,
        limit: int | None = None,
        verbose: bool | None = None,
    ) -> R:
        """Find parts by function and limits, e.g. ``constraints=["vin_max>=24 V"]``."""
        return self.call(
            "find_parts",
            query=query,
            constraints=_many(constraints),
            package=package,
            in_stock=in_stock,
            distributor=distributor,
            limit=limit,
            verbose=verbose,
        )

    def get_part_details(
        self,
        part_number: str,
        *,
        provider: Distributors | None = None,
        prefetch_datasheet: bool | None = None,
        compact: bool | None = None,
        verbose: bool | None = None,
    ) -> R:
        """One part's parameters, package, price, stock, lifecycle and datasheet status."""
        return self.call(
            "get_part_details",
            part_number=part_number,
            provider=provider,
            prefetch_datasheet=prefetch_datasheet,
            compact=compact,
            verbose=verbose,
        )

    def find_alternative(
        self,
        part_number: str,
        *,
        constraints: Iterable[str] | None = None,
        limit: int | None = None,
        compact: bool | None = None,
        include_original_summary: bool | None = None,
    ) -> R:
        """Substitutes for a part. ``constraints``: ``"in_stock"``, ``"same_package"`` ..."""
        return self.call(
            "find_alternative",
            part_number=part_number,
            constraints=_many(constraints),
            limit=limit,
            compact=compact,
            include_original_summary=include_original_summary,
        )

    def check_bom(
        self,
        lines: Iterable[Mapping[str, Any]] | None = None,
        *,
        text: str | None = None,
        boards: int | None = None,
        verbose: bool | None = None,
    ) -> R:
        """Lifecycle, stock, sourcing, compliance and cost of up to 50 BOM lines.

        ``lines`` such as ``{"mpn": "TPS54302DDCR", "qty": 2}``, or ``text``: a
        BOM as KiCad, a spreadsheet or JLCPCB exports it.
        """
        return self.call(
            "check_bom",
            lines=_many(lines),
            text=text,
            boards=boards,
            verbose=verbose,
        )

    # --- read datasheets --------------------------------------------------

    def read_datasheet(
        self,
        part_number: str,
        *,
        section: str | None = None,
        query: str | None = None,
        limit: int | None = None,
        format: Literal["markdown", "json", "kicad_sym"] | None = None,
        max_chars: int | None = None,
        offset: int | None = None,
        wait: float = _DEFAULT_WAIT,
    ) -> R:
        """Read a section (``summary``, ``pinout``, ``abs_max``, ``application`` ...), or
        search the datasheet with ``query``.

        ``format="json"`` gives tables as columns and rows. ``format="kicad_sym"``, with
        ``section="pinout"``, gives a KiCad symbol library in ``content``, to save as
        ``file_name``; where the pins aren't certain enough for one, it raises a
        :class:`SheetsDataError` of type ``symbol_refused`` that says why.

        A datasheet nobody has read before takes a few minutes. The call waits up to
        ``wait`` seconds for it, then raises :class:`NotReadyError`.
        """
        return self._call_waiting(
            wait,
            "read_datasheet",
            {
                "part_number": part_number,
                "mode": "search" if query is not None else None,
                "section": section,
                "query": query,
                "limit": limit,
                "format": format,
                "max_chars": max_chars,
                "offset": offset,
            },
        )

    def search_datasheets(
        self, query: str, *, section_type: str | None = None, limit: int | None = None
    ) -> R:
        """Search the text of every datasheet already read."""
        return self.call("search_datasheets", query=query, section_type=section_type, limit=limit)

    def analyze_image(self, part_number: str, image_key: str, question: str | None = None) -> R:
        """Read a graph or drawing: an ``image_key`` that ``read_datasheet`` returned."""
        return self.call(
            "analyze_image", part_number=part_number, image_key=image_key, question=question
        )

    def prefetch_datasheets(self, part_numbers: Iterable[str]) -> R:
        """Start reading up to 20 datasheets, and return at once."""
        return self.call("prefetch_datasheets", part_numbers=_many(part_numbers))

    def check_extraction_status(
        self, part_numbers: Iterable[str], *, wait_seconds: int | None = None
    ) -> R:
        """How far the reading of up to 20 datasheets is."""
        return self.call(
            "check_extraction_status", part_numbers=_many(part_numbers), wait_seconds=wait_seconds
        )

    # --- decide -----------------------------------------------------------

    def compare_parts(
        self,
        part_numbers: Iterable[str],
        *,
        compact: bool | None = None,
        include_summaries: bool | None = None,
    ) -> R:
        """Two to five parts side by side."""
        return self.call(
            "compare_parts",
            part_numbers=_many(part_numbers),
            compact=compact,
            include_summaries=include_summaries,
        )

    def check_design_fit(
        self,
        part_number: str,
        *,
        input_voltage: float | None = None,
        output_voltage: float | None = None,
        output_current: float | None = None,
        supply_voltage: float | None = None,
        ambient_temp: float | None = None,
        switching_frequency: float | None = None,
        efficiency: float | None = None,
        power_dissipation: float | None = None,
        derating_pct: float | None = None,
    ) -> R:
        """Your conditions against the datasheet's ratings. Volts, amperes, watts, °C, kHz."""
        return self.call(
            "check_design_fit",
            part_number=part_number,
            input_voltage=input_voltage,
            output_voltage=output_voltage,
            output_current=output_current,
            supply_voltage=supply_voltage,
            ambient_temp=ambient_temp,
            switching_frequency=switching_frequency,
            efficiency=efficiency,
            power_dissipation=power_dissipation,
            derating_pct=derating_pct,
        )


class SheetsData(_Tools[Json]):
    """The blocking client.

    ``api_key`` defaults to the environment's ``SHEETSDATA_API_KEY``. Without
    one you can find parts and read datasheets already read, a few calls a day.
    ``http_client`` is for a proxy, a timeout or certificates of your own.
    """

    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str = BASE_URL,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._url = base_url
        self._headers = _headers(api_key)
        self._http = http_client or httpx.Client(**_OPTIONS)

    def call(self, tool: str, /, **arguments: Any) -> Json:
        return self._send(tool, arguments, frozenset({"extracting"}))

    def _send(self, tool: str, arguments: Json, not_ready: frozenset[str]) -> Json:
        try:
            response = self._http.post(
                self._url, json=_request(tool, arguments), headers=self._headers
            )
        except httpx.HTTPError as error:
            raise _unreachable(error) from error
        return _answer(response, not_ready)

    def _call_waiting(self, wait: float, tool: str, arguments: Json) -> Json:
        end = time.monotonic() + wait
        while True:
            left = max(0.0, end - time.monotonic())
            asked = time.monotonic()
            try:
                asking = {**arguments, "wait_seconds": int(min(_MAX_WAIT, left))}
                return self._send(tool, asking, _NOT_READY)
            except NotReadyError:
                if left < 1:
                    raise
            # The server may answer sooner than asked: not more than one call in 5 s.
            time.sleep(max(0.0, min(5.0, left) - (time.monotonic() - asked)))

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> SheetsData:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()


class AsyncSheetsData(_Tools[Coroutine[Any, Any, Json]]):
    """:class:`SheetsData` for ``asyncio``: the same methods, awaited."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str = BASE_URL,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._url = base_url
        self._headers = _headers(api_key)
        self._http = http_client or httpx.AsyncClient(**_OPTIONS)

    async def call(self, tool: str, /, **arguments: Any) -> Json:
        return await self._send(tool, arguments, frozenset({"extracting"}))

    async def _send(self, tool: str, arguments: Json, not_ready: frozenset[str]) -> Json:
        try:
            response = await self._http.post(
                self._url, json=_request(tool, arguments), headers=self._headers
            )
        except httpx.HTTPError as error:
            raise _unreachable(error) from error
        return _answer(response, not_ready)

    async def _call_waiting(self, wait: float, tool: str, arguments: Json) -> Json:
        end = time.monotonic() + wait
        while True:
            left = max(0.0, end - time.monotonic())
            asked = time.monotonic()
            try:
                asking = {**arguments, "wait_seconds": int(min(_MAX_WAIT, left))}
                return await self._send(tool, asking, _NOT_READY)
            except NotReadyError:
                if left < 1:
                    raise
            await asyncio.sleep(max(0.0, min(5.0, left) - (time.monotonic() - asked)))

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> AsyncSheetsData:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.aclose()
