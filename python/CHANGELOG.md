# Changelog

## 0.1.1

`SheetsDataError.retry_after` is filled in for rate limits: it looked for a
name the server uses only for datasheets being read.
Without an API key, a refusal now also says that the calls without one may be
used up, not only that the tool needs a key.

## 0.1.0

First release: `SheetsData` and `AsyncSheetsData`, with a method for each
SheetsData tool, and waiting for datasheets that are still being read.
