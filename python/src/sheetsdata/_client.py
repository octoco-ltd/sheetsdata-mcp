"""The client: one method per SheetsData tool, as a blocking and an async class.

Each call is one POST to the hosted MCP endpoint, which keeps no session.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Mapping, Sequence
from pathlib import Path
from types import TracebackType
from typing import Any, Generic, Literal, TypeAlias, TypeVar

import httpx

BASE_URL = "https://mcp.sheetsdata.com/mcp"

#: How long the server holds a call open for a datasheet still being read.
_MAX_WAIT = 45
#: A new datasheet takes about 2.5 minutes, 12 at worst.
_DEFAULT_WAIT = 900.0

Json: TypeAlias = dict[str, Any]
#: What a call returns: the answer, or an awaitable of it.
R = TypeVar("R")

Distributor: TypeAlias = Literal["jlcpcb", "digikey", "mouser"]


class SheetsDataError(Exception):
    """A call that was refused or failed.

    ``type`` is a stable name (``not_found``, ``validation_error``,
    ``rate_limit``, ``account_required`` ...), ``status_code`` its HTTP
    equivalent (0 when nothing answered) and ``body`` the whole answer.
    """

    def __init__(
        self, message: str, *, type: str = "error", status_code: int = 0, body: Json | None = None
    ) -> None:
        super().__init__(message)
        self.type = type
        self.status_code = status_code
        self.body: Json = body or {}

    @property
    def retry_after(self) -> float | None:
        """Seconds to wait before trying again, when the server says."""
        value = self.body.get("retry_after")
        return float(value) if isinstance(value, int | float) else None


class NotReadyError(SheetsDataError):
    """The datasheet is still being read. Ask again later: it goes on meanwhile."""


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


def _answer(response: httpx.Response) -> Json:
    """The tool's answer. Raises for a refusal, wherever it is said."""
    text = response.text
    if response.headers.get("content-type", "").startswith("text/event-stream"):
        text = next((line[5:] for line in text.splitlines() if line.startswith("data:")), "")
    try:
        message = json.loads(text)
    except ValueError:
        message = None
    if not isinstance(message, dict):
        raise SheetsDataError(
            f"SheetsData answered HTTP {response.status_code} without data. Try again later.",
            type="unavailable",
            status_code=response.status_code,
        )
    if response.status_code == 401:
        raise SheetsDataError(
            "This API key is not valid. Create one at https://sheetsdata.com/dashboard/keys.",
            type="invalid_api_key",
            status_code=401,
            body=message,
        )
    if "result" not in message:  # refused before it reached a tool
        error = message.get("error")
        said = error.get("message") if isinstance(error, dict) else error
        raise SheetsDataError(str(said or message), status_code=response.status_code, body=message)
    result = message["result"]
    body = result.get("structuredContent")
    if body is None:
        body = json.loads(result["content"][0]["text"])
    if result.get("isError") or "error" in body:
        raise SheetsDataError(
            str(body.get("error") or body.get("message") or "The call failed."),
            type=str(body.get("error_type") or "error"),
            status_code=int(body.get("_meta", {}).get("status_code") or 0),
            body=body,
        )
    if body.get("status") == "extracting":
        raise NotReadyError(
            str(body.get("message") or "The datasheet is still being read."),
            type="extracting",
            status_code=202,
            body=body,
        )
    return dict(body)


def _timeout(arguments: Mapping[str, Any]) -> float:
    return 120.0 + float(arguments.get("wait_seconds") or 0)


def _unreachable(error: httpx.HTTPError) -> SheetsDataError:
    return SheetsDataError(f"Could not reach SheetsData: {error!r}", type="unreachable")


def _pdf(path: str | os.PathLike[str]) -> tuple[bytes, Json]:
    content = Path(path).read_bytes()
    return content, {
        "expected_sha256": hashlib.sha256(content).hexdigest(),
        "size_bytes": len(content),
    }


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
        providers: Distributor | None = None,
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
        constraints: Sequence[str | Mapping[str, str]] | None = None,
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
            constraints=None if constraints is None else list(constraints),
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
        provider: Distributor | None = None,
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
        constraints: Sequence[str] | None = None,
        limit: int | None = None,
        compact: bool | None = None,
        include_original_summary: bool | None = None,
    ) -> R:
        """Substitutes for a part. ``constraints``: ``"in_stock"``, ``"same_package"`` ..."""
        return self.call(
            "find_alternative",
            part_number=part_number,
            constraints=None if constraints is None else list(constraints),
            limit=limit,
            compact=compact,
            include_original_summary=include_original_summary,
        )

    def check_bom(
        self,
        lines: Sequence[Mapping[str, Any]] | None = None,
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
            lines=None if lines is None else [dict(line) for line in lines],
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
        format: Literal["markdown", "json"] | None = None,
        max_chars: int | None = None,
        offset: int | None = None,
        wait: float = _DEFAULT_WAIT,
    ) -> R:
        """Read a section (``summary``, ``pinout``, ``abs_max``, ``electrical`` ...), or
        search the datasheet with ``query``.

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

    def prefetch_datasheets(self, part_numbers: Sequence[str]) -> R:
        """Start reading up to 20 datasheets, and return at once."""
        return self.call("prefetch_datasheets", part_numbers=list(part_numbers))

    def check_extraction_status(
        self, part_numbers: Sequence[str], *, wait_seconds: int | None = None
    ) -> R:
        """How far the reading of up to 20 datasheets is."""
        return self.call(
            "check_extraction_status", part_numbers=list(part_numbers), wait_seconds=wait_seconds
        )

    # --- decide -----------------------------------------------------------

    def compare_parts(
        self,
        part_numbers: Sequence[str],
        *,
        compact: bool | None = None,
        include_summaries: bool | None = None,
    ) -> R:
        """Two to five parts side by side."""
        return self.call(
            "compare_parts",
            part_numbers=list(part_numbers),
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

    # --- your own PDF -----------------------------------------------------

    @abstractmethod
    def upload_datasheet(
        self, part_number: str, path: str | os.PathLike[str], *, manufacturer: str | None = None
    ) -> R:
        """Add a PDF of your own for a part. It is private to your organisation."""


class SheetsData(_Tools[Json]):
    """The blocking client.

    ``api_key`` defaults to the environment's ``SHEETSDATA_API_KEY``. Without
    one, a few calls a day work, for datasheets already read.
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
        self._http = http_client or httpx.Client()

    def call(self, tool: str, /, **arguments: Any) -> Json:
        try:
            response = self._http.post(
                self._url,
                json=_request(tool, arguments),
                headers=self._headers,
                timeout=_timeout(arguments),
            )
        except httpx.HTTPError as error:
            raise _unreachable(error) from error
        return _answer(response)

    def _call_waiting(self, wait: float, tool: str, arguments: Json) -> Json:
        end = time.monotonic() + wait
        while True:
            left = max(0.0, end - time.monotonic())
            asked = time.monotonic()
            try:
                return self.call(tool, **arguments, wait_seconds=min(_MAX_WAIT, int(left)))
            except NotReadyError:
                if left < 1:
                    raise
            # The server may answer sooner than asked: not more than one call in 5 s.
            time.sleep(max(0.0, min(5.0, left) - (time.monotonic() - asked)))

    def upload_datasheet(
        self, part_number: str, path: str | os.PathLike[str], *, manufacturer: str | None = None
    ) -> Json:
        content, facts = _pdf(path)
        ticket = self.call(
            "request_datasheet_upload",
            part_number=part_number,
            manufacturer=manufacturer,
            **facts,
        )
        try:
            self._http.put(
                ticket["upload_url"], content=content, headers=ticket["upload_headers"], timeout=600
            ).raise_for_status()
        except httpx.HTTPError as error:
            raise _unreachable(error) from error
        return self.call("confirm_datasheet_upload", upload_token=ticket["upload_token"])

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


class AsyncSheetsData(_Tools[Awaitable[Json]]):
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
        self._http = http_client or httpx.AsyncClient()

    async def call(self, tool: str, /, **arguments: Any) -> Json:
        try:
            response = await self._http.post(
                self._url,
                json=_request(tool, arguments),
                headers=self._headers,
                timeout=_timeout(arguments),
            )
        except httpx.HTTPError as error:
            raise _unreachable(error) from error
        return _answer(response)

    async def _call_waiting(self, wait: float, tool: str, arguments: Json) -> Json:
        end = time.monotonic() + wait
        while True:
            left = max(0.0, end - time.monotonic())
            asked = time.monotonic()
            try:
                return await self.call(tool, **arguments, wait_seconds=min(_MAX_WAIT, int(left)))
            except NotReadyError:
                if left < 1:
                    raise
            await asyncio.sleep(max(0.0, min(5.0, left) - (time.monotonic() - asked)))

    async def upload_datasheet(
        self, part_number: str, path: str | os.PathLike[str], *, manufacturer: str | None = None
    ) -> Json:
        content, facts = await asyncio.to_thread(_pdf, path)
        ticket = await self.call(
            "request_datasheet_upload",
            part_number=part_number,
            manufacturer=manufacturer,
            **facts,
        )
        try:
            stored = await self._http.put(
                ticket["upload_url"], content=content, headers=ticket["upload_headers"], timeout=600
            )
            stored.raise_for_status()
        except httpx.HTTPError as error:
            raise _unreachable(error) from error
        return await self.call("confirm_datasheet_upload", upload_token=ticket["upload_token"])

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
