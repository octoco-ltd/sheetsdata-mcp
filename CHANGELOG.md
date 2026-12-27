# Changelog

User-facing changes to the `@sheetsdata/mcp` npm package, the Claude
Desktop bundle (`.mcpb`), the MCP Registry entry, and the plugin and
extension manifests in this repository. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions
follow [Semantic Versioning](https://semver.org/).

Each release's section becomes its GitHub Release notes (see
[RELEASING.md](RELEASING.md)). Notes for 1.3.2 and earlier are on the
[releases page](https://github.com/octoco-ltd/sheetsdata-mcp/releases).

## [Unreleased]

## [1.8.0] - 2026-12-27

### Added

- **A skill in the Claude Code plugin.** `datasheet-lookup` tells Claude
  when to look a part up and how to answer from its datasheet: read only
  the section that answers the question, quote values with their units
  and conditions, link the datasheet, and never fill a gap from memory.
  It is instructions only; the plugin still runs nothing on your
  computer.

### Changed

- **SheetsData's new logo** as the icon of the MCP Registry entry, the Claude
  Desktop bundle and the Claude Code plugin.
- **The Free plan is described as it now is:** for personal use, with 25
  datasheets and 100 answers a month after 14 days that are open to work too.
- **Claude starts from its connector directory.** SheetsData is listed
  in Claude's connector directory, so the README's one-click installs
  and its Claude section now lead with
  [Add to Claude](https://claude.ai/directory/connectors/sheetsdata):
  click **Connect** and sign in, on claude.ai or in the desktop and
  mobile apps. The custom connector steps stay as the fallback for
  Team and Enterprise organizations whose admin hasn't enabled
  directory connectors.

## [1.7.0] - 2026-12-23

### Added

- **Claude Code plugin.** `/plugin marketplace add octoco-ltd/sheetsdata-mcp`,
  then `/plugin install sheetsdata@sheetsdata`, adds the hosted server
  (`"type": "http"`) with OAuth sign-in. The plugin is in
  `plugins/sheetsdata/`, with its own README, and
  `.claude-plugin/marketplace.json` lists it. Its version moves with
  every release; Claude Code installs it on `claude plugin update
  sheetsdata@sheetsdata` (or *Update* in `/plugin` → *Marketplaces*), or
  by itself once the user turns on auto-update for the marketplace,
  which is off by default for marketplaces outside Anthropic's.
- **Gemini CLI extension.** `gemini-extension.json` at the root makes
  the repository a Gemini CLI extension:
  `gemini extensions install https://github.com/octoco-ltd/sheetsdata-mcp`
  adds the hosted server. The extension gallery lists repositories
  with the `gemini-cli-extension` topic, which is a one-time step in
  RELEASING.md. A hand-edited `~/.gemini/settings.json` entry takes
  `"type": "http"` with `"url"`; older Gemini CLI versions need
  `"httpUrl"`, which is what `gemini-extension.json` uses.
- **Bundle checksum.** Each GitHub Release carries
  `sheetsdata-X.Y.Z.mcpb.sha256` beside the bundle. This is what makes
  `gemini extensions install` work from this release on: with the bundle
  as a release's only asset, Gemini CLI tries to install the `.mcpb` as
  the extension, reports an error and offers to clone the default branch
  instead.

### Removed

- **`.well-known/mcp/server-card.json`.** The repository's own server
  card used a home-made shape (top-level `transport`, `authentication`
  and tool lists) that matches neither the MCP Server Card schema nor
  the card the hosted server serves. (The servers named "transport" and
  "authentication" in directory listings came from the old `mcp.json`,
  fixed in 1.6.1.) No host serves a file from this repository at `/.well-known/`; the
  hosted server serves its own card at
  `https://mcp.sheetsdata.com/mcp/server-card`. The README's Prompts and
  Resources tables are now the lists `npm run check-live` compares with
  the server.

### Fixed

- **Agent Plugins manifest location.** The plugin manifest is now
  `plugin.json` at the repository root, where the Agent Plugins
  specification requires it and where plugin directories look for it.
  It was in `.plugin/plugin.json`, which the specification does not
  name (OpenHands still reads it; others found no manifest). It targets
  specification 1.0.0, the version Codex, Hermes and OpenHands accept
  (a client rejects a version it does not support); `mcp.json` names
  the same specification version, as a client requires.
  `assets/icon.png` is the icon location specification 1.1.0 adds, for
  clients that move to it; under 1.0.0 nothing reads it.
- **Listings match the hosted server.** The `search_datasheets` example is a question a number can't answer
  ("LDO stable with ceramic output capacitors"), since numeric limits
  are the free `find_parts`'s job. `check_design_fit` can also answer
  INSUFFICIENT_DATA. The README and the Claude Desktop bundle say so.
  The README's `search_datasheets` row says Free, as the server does
  (searching never counts a datasheet).
- **README** no longer says each client's steps were checked on
  2026-10-16.
- **npm description** opens with the product name and carries the MCP
  Registry description, and says OAuth 2.1 (it said OAuth 2.0).

## [1.6.2] - 2026-12-21

### Changed

- **Per-datasheet pricing.** The hosted server prices by the datasheets
  your agent reads in a month, not by call, from 21 December 2026. The
  README, the Claude Desktop bundle's description and the MCP Registry
  entry say so:
  - Free: 25 datasheets a month.
  - Pro: $20 for 250, then 8¢.
  - Team: $25 a seat.
  - API: $499 for 5,000, then 6¢.
- **`sheetsdata://parameters`** is listed: every parameter name
  `find_parts` accepts, with its unit.

## [1.6.1] - 2026-12-20

### Fixed

- **`--api-key` parsing.** `--api-key=KEY` is now accepted (it was
  ignored, and the CLI silently fell back to OAuth). `--api-key` with
  no value, or followed by another flag such as `--api-key --foo`, now
  stops with an error and exit status 1 instead of taking the flag as
  the key.
- **`mcp.json`** is now an Agent Plugins (Open Plugins) MCP file: one
  `mcpServers` entry for the remote server. It held our own tool, prompt
  and resource lists, which Cursor's plugin directory (now Grok Build's)
  read as 12 servers, including ones named "transport" and
  "authentication". The plugin's name and version are in the new
  `.plugin/plugin.json`; the tool, prompt and resource lists remain in
  `manifest.json`, the server card and the README.

## [1.6.0] - 2026-12-20

### Changed

- **Registry title** is "SheetsData — Electronic Component Datasheets", so
  directories stop filing the server with Google Sheets tools.
- **README:** Claude's default "Use Claude's published identity" works.
  The server has accepted client ID metadata documents since October
  2026; the README still said to choose "Register automatically".

### Deprecated

- **`--api-key`** prints a warning when used. The CLI stays running for
  the whole session, so a key passed on the command line sits in the
  process list (any local user can read it with `ps`) and in shell
  history. Set `SHEETSDATA_API_KEY` instead, as every config example
  already does; the flag will be removed in a later major release.

## [1.5.0] - 2026-12-04

**OAuth users sign in once more after updating.** mcp-remote 0.17
keeps its client registration and tokens in a new folder
(`~/.mcp-auth/mcp-remote-v1/`, where 0.1.38 used
`~/.mcp-auth/mcp-remote-0.1.37/`) and does not read the old one, so
the first tool call that needs your account after the update opens the
browser sign-in again. API-key users are not affected.

### Changed

- **mcp-remote 0.17.4** (from 0.1.38) runs in `npx @sheetsdata/mcp`
  and the Claude Desktop bundle. It fixes a missing header: 0.1.38
  never sent `MCP-Protocol-Version` on the requests it forwarded,
  and 0.17.4 sends the negotiated version on every request after the
  handshake, as Streamable HTTP has required since protocol
  2025-06-18. It still forwards the client's own `initialize`. Its
  `--protocol auto` mode for 2026-07-28 servers stays off: the hosted
  server speaks 2025-11-25 and answers that mode's probe with 401,
  which would send every start without a cached token to a browser
  sign-in, even just to list tools.
- **Prices and limits match the hosted server.** Most calls now cost
  2¢ (datasheet answers) or 5¢ (AI checks), `get_part_details` and
  `prefetch_datasheets` are free, the upload fee is 10¢, and
  `check_bom` takes up to 50 lines. The README's plans are the current
  Free, Pro and Team.
- **MCP Registry entry.** `server.json` declares the optional
  `Authorization` header on the hosted server, so registry clients can
  offer an API key next to OAuth, and drops the `capabilities` block,
  which the registry discards.
- **The README's SDK example** uses the TypeScript SDK v2 client,
  `@modelcontextprotocol/client`.

### Fixed

- **Proxy fixes from mcp-remote 0.17.2 to 0.17.4.** A request whose
  response stream ends without an answer now gets an error back
  instead of waiting forever. When the authorization server refuses a
  token refresh with an error that used to stop the proxy, it now
  starts a new sign-in instead.
- **Bundle dependencies with published advisories.** The 1.4.0 Claude
  Desktop bundle locked undici 7.29.1, body-parser 1.20.8 and qs
  6.16.0, which `npm audit` reports advisories against (eight for
  undici, one each for body-parser and qs). The bundle now locks
  undici 7.30.2, body-parser 1.20.9 and qs 6.16.2, and `npm audit`
  reports none. mcp-remote 0.1.38 itself has no published advisory;
  the one against mcp-remote covers versions before 0.1.16.
- **Node.js requirement.** `npx @sheetsdata/mcp` needs Node.js 20.18.1
  or later: the pinned mcp-remote loads undici 7, which fails on
  Node 18 with `File is not defined`. The README said Node 18 was
  enough; it now gives the real minimum, `package.json` declares it in
  `engines` (npm's engine warning on an older Node now names
  `@sheetsdata/mcp`), and the Claude Desktop bundle's manifest
  declares it for Claude Desktop to check.
- **API key whitespace.** `npx @sheetsdata/mcp` now trims the API key
  from `--api-key` and `SHEETSDATA_API_KEY`, as the Claude Desktop
  bundle already did. A key pasted with a trailing newline or space no
  longer produces a malformed `Authorization` header, and a
  whitespace-only key now means "no key": a whitespace-only `--api-key`
  falls back to `SHEETSDATA_API_KEY`, and with neither set the CLI uses
  OAuth.
- **Exit status and stop signals.** `npx @sheetsdata/mcp` and the
  Claude Desktop bundle now pass SIGINT and SIGTERM on to
  mcp-remote and exit when it does, so a client that stops the server
  also stops mcp-remote. When mcp-remote is killed by a signal (a
  crash or an out-of-memory kill), they exit with 128 plus the signal
  number, as a shell does, instead of reporting a clean exit 0.

## [1.4.0] - 2026-10-16

The package still runs the same proxy to the hosted server; this
release brings its listings and install docs up to date with the
server's 14 tools.

### Added

- **Two tools in every listing.** `find_parts` finds parts by numeric
  specs with units (for example `Vin >= 24 V`, `Iout >= 2 A`), package
  or stock, and reports pass, fail or unknown for each constraint with
  its source. `check_bom` checks up to 20 BOM lines for lifecycle,
  stock against quantity, single-distributor sourcing, datasheet status
  and stale prices. The Claude Desktop bundle, `mcp.json` and the
  server card (`.well-known/mcp/server-card.json`) now list all 14
  tools, and a test fails if those lists and the README's drift apart.
- **Prices in the README**, per tool, as charged today, with the free
  start: a new account gets $5 of credit without a card, and searching
  is free.
- **Install steps for more clients**, each checked against the
  client's own documentation on 2026-10-16: ChatGPT, OpenAI Codex,
  GitHub Copilot CLI, Gemini CLI, Google Antigravity, Goose, Roo Code,
  Kiro, JetBrains Junie and AI Assistant, opencode, LM Studio and Warp,
  beside Claude, Claude Code, Cursor, VS Code, Windsurf, Zed, Cline,
  Continue and Amp.
- The MCP Registry entry has a title, website and icons.

### Fixed

- **One-click install links work on GitHub.** GitHub drops `cursor://`
  and `vscode:` links from rendered READMEs, so the Cursor and VS Code
  badges did nothing. They now use the vendors' https install pages,
  and there are links for VS Code Insiders and Kiro too.
- **Zed** signs in with OAuth and takes the URL directly under
  `context_servers` (the README had it under a `settings` key and said
  Zed needed an API key). **Cline** adds the server from its Remote
  Servers screen and signs in; its API-key entry needs
  `"type": "streamableHttp"`, without which Cline assumes SSE.
- **Windsurf** (now Devin Desktop) reads `serverUrl` from
  `~/.config/devin/mcp_config.json`; **Continue** reads
  `.continue/mcpServers/*.yaml` with `type: streamable-http` and the key
  in Continue's secrets; **Claude**'s connectors live under
  Customize → Connectors.

### Changed

- Support and author contact moved to sheetsdata.com addresses.

## [1.3.3] - 2026-10-13

### Fixed

- **`npx @sheetsdata/mcp` runs the mcp-remote version it pins.** The CLI
  used to start the proxy with `npx -y mcp-remote`, which resolves from
  the caller's working directory and ignored the pinned 0.1.38, so the
  proxy floated to whatever version npm resolved. It now runs the copy
  installed with the package, using the same Node binary.
- **Windows.** Starting the proxy no longer fails with `ENOENT`: the CLI
  no longer spawns `npx` without a shell.
- **API key kept off the command line.** With `SHEETSDATA_API_KEY` or
  `--api-key`, the key used to be passed to the proxy as an argument,
  where other local users can read it with `ps`. It now travels in the
  child process's environment, through mcp-remote's `${VAR}` header
  interpolation. The Claude Desktop bundle does the same.
- **Claude Desktop bundle.** The bundle's manifest now passes the
  official MCPB validator. It declared its eight prompts without the
  `text` field the schema requires; the prompts are generated by the
  server, so the manifest now says that (`prompts_generated`) instead
  of listing them. The bundle is packed with the official `mcpb` CLI,
  from a committed lockfile, so its dependencies no longer float
  between builds.
- **One-click install.** The v1.3.2 release had no `.mcpb` attached, so
  the README's download link led to a release without one. Every
  release now carries its bundle.
- The server card (`.well-known/mcp/server-card.json`) lists all 12
  tools, and advertises OAuth with API-key fallback.

### Changed

- Releases are published by CI from the release tag: npm (with
  [provenance](https://docs.npmjs.com/generating-provenance-statements)),
  the MCP Registry and the GitHub Release, in one workflow.
