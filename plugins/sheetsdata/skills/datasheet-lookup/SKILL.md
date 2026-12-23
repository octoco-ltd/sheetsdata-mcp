---
name: datasheet-lookup
description: Answer questions about a specific electronic component (pinout, ratings, electrical characteristics, package, register or interface details) from its datasheet with the SheetsData tools. Also checks operating conditions against datasheet limits, checks parts lists for lifecycle and stock, and finds alternative parts. Use when the user names a part number, shares a parts list, or asks for parts that meet a specification.
---

# Datasheet lookup

Use the SheetsData tools when the user asks about a specific electronic
component or wants parts that meet a specification. Don't use them for
general electronics theory, or for questions that don't involve looking up
a real part.

## Identify the part

- The tools need a manufacturer part number (for example `TPS54302`) or an
  LCSC number (for example `C2837938`). A value such as `100nF` or a
  reference designator such as `R1` is not a part number: ask the user which
  part they mean, or search for parts by value first.
- If the part number is ambiguous, say which part you looked up.

## Answer from the datasheet

- Read only the section that answers the question: pinout, absolute maximum
  ratings, electrical characteristics, package, or another heading.
- Quote the values the tool returns, with their units and test conditions.
  Don't fill gaps from memory; if the datasheet doesn't give a value, say so.
- Give the user the datasheet link the tool returns, and suggest checking
  critical values against it.
- A datasheet that hasn't been read before can take a few minutes. Tell the
  user, check its status, and answer once it's ready.

## Checks and comparisons

- For operating conditions, report each condition's result (pass, warning,
  fail or not enough data) with the limit and where it came from. Treat a
  condition without a matching limit as unchecked, never as a pass.
- For part searches, show which constraints each part meets, fails, or
  couldn't be checked.
- For a bill of materials, list each line's lifecycle and stock risks.
