# SheetsData

**Electronic component datasheets for AI agents** — pinouts, specs, package info and design checks from manufacturer PDFs.

This plugin connects Claude to [SheetsData](https://sheetsdata.com), a hosted MCP server. Claude finds parts across JLCPCB, Mouser and DigiKey, by part number or by spec, reads any section of a part's datasheet as text and tables, compares parts, checks a BOM, and checks your operating conditions against the datasheet's ratings. You don't have to find or paste a PDF.

## Install

In Claude Code:

```
/plugin marketplace add octoco-ltd/sheetsdata-mcp
/plugin install sheetsdata@sheetsdata
```

Then sign in: run `/mcp`, choose **plugin:sheetsdata:sheetsdata** and **Authenticate**. A browser tab opens for you to sign in to SheetsData or create a free account.

## Use it

Ask about parts the way you would ask a colleague:

- "Is the TPS54302 fine with 24 V in and 2.5 A out?"
- "Find buck converters that take 24 V in and give at least 2 A."
- "What's the pinout of the ADS1115?"
- "Check this BOM for parts that are obsolete or out of stock."

Plans and prices are on [sheetsdata.com/pricing](https://sheetsdata.com/pricing).

## What it runs and sends

The plugin runs nothing on your computer. It adds one remote MCP server, `https://mcp.sheetsdata.com/mcp`, over Streamable HTTP, and signs you in with OAuth 2.1. It also adds one skill, `datasheet-lookup`: written instructions that tell Claude when to look a part up and how to quote its datasheet. What Claude passes to a tool goes to SheetsData: part numbers, search text, operating conditions, BOM lines, and a datasheet PDF if you choose to upload one. The server answers with part and datasheet data, and counts your usage against your SheetsData plan.

To sign in with an API key instead, add the server yourself as the [main README](https://github.com/octoco-ltd/sheetsdata-mcp#claude-code) shows, rather than through this plugin.

## Links

- Docs: [sheetsdata.com/help](https://sheetsdata.com/help)
- Support: [support@sheetsdata.com](mailto:support@sheetsdata.com), or [open an issue](https://github.com/octoco-ltd/sheetsdata-mcp/issues)
- [Privacy policy](https://sheetsdata.com/privacy) and [terms of use](https://sheetsdata.com/terms)

Data is extracted from manufacturer datasheets by automated tools, including AI, and may contain errors. Check critical specifications against the manufacturer's datasheet.

MIT licence (this plugin). The hosted service is covered by the [terms of use](https://sheetsdata.com/terms).
