# SheetsData: OpenAI plugin directory submission

Prepared 2026-12-23 for submitting SheetsData (`https://mcp.sheetsdata.com/mcp`, OAuth) to the ChatGPT and
Codex plugin directory at https://platform.openai.com/plugins, under the Octoco organisation.

| File | What it is |
|---|---|
| `sheetsdata-openai-plugin.zip` | The upload. 5 files, plugin files at the ZIP root. |
| `sheetsdata-openai-plugin/` | Its unzipped source. Edit here, then rebuild. |
| `validate_package.py` | Rebuilds the ZIP from the source (byte-identical each time) and checks it. Stdlib Python 3. |

```
cd submission/openai && python3 validate_package.py    # 186 checks passed, 0 failed
```

The package starts from the draft in the private server repo (`octoco-ltd/sheetsdata`,
`distribution/chatgpt-plugin/`). The listing text is the master listing used for the Claude directory
(`docs/design/directory-listings-2026-12-20.md` in that repo). The changes from that draft are the third
starter prompt and three of the five positive test cases, which now use the three required questions.

## Status: what still blocks submission

The ZIP passes every rule OpenAI documents. These items can't go in the ZIP, or depend on someone else:

| # | Blocker | Who | Source |
|---|---|---|---|
| 1 | **Verify the "Octoco" OpenAI organisation as a business.** Platform → Settings → Organization → General → Verifications. A listing under an unverified name is rejected. | Heinrich | [app-review](https://developers.openai.com/plugins/deploy/app-review) |
| 2 | **Demo video.** There is none yet. It's required for final submission and needs "an accessible recording URL". Record it in ChatGPT with developer mode, connected to the server, running the five positive cases. Then put the URL in `review.demo_recording_url` and rebuild the ZIP, or enter it under Review details. | Heinrich (needs a ChatGPT seat in the Octoco workspace) | [submission](https://developers.openai.com/plugins/deploy/submission), [errors](https://developers.openai.com/plugins/deploy/submission-errors) |
| 3 | **Domain token.** `https://mcp.sheetsdata.com/.well-known/openai-apps-challenge` answers 404 today (checked 2026-12-23), as designed, until the token is set. See item 3 below. | Heinrich | |
| 4 | **Reviewer credentials** under Review details. See item 4 below. | Heinrich | |
| 5 | **Policy attestations** on Submit for review. OpenAI doesn't publish their wording. See item 1(i). | Heinrich | |

Also needed: a project with global data residency ("projects with EU data residency cannot submit plugins
with MCP servers"), and a submitter who is an organisation owner or has `api.apps.write`.

## Needs owner decision

These came up while checking the package against the rules. None of them changes code here.

1. **Privacy policy and AI providers.** sheetsdata.com/privacy lists Paystack, Supabase, Railway and Modal as
   recipients, and names no AI provider. `check_design_fit` and `compare_parts` send request content to an LLM
   at request time (`services/design_fit_evidence.py:486`, `services/compare_service.py:456`). One common
   rejection reason is that a plugin "returns user-related data types that are not disclosed in your privacy
   policy", and guideline 4.1 asks for "categories of recipients". This is Heinrich's call.
2. **`readOnlyHint` on reading tools that start an extraction.** These tools are marked read-only:
   `read_datasheet`, `check_design_fit`, `compare_parts`, `find_alternative`, `analyze_image`, and
   `get_part_details` when `prefetch_datasheet` is set. Each can queue a datasheet extraction as a side effect
   of answering. OpenAI's rule says `readOnlyHint` is false for "starting stateful jobs or workflows, queuing
   work". The owner decided on 23 December to keep them read-only. Expect an automated annotation finding. The
   justifications in item 5 are written to serve as appeal text.
3. **Upload tools hidden from ChatGPT.** Guideline 5.1 says: "If the same feature … is also available through
   your external website … you must not provide a worse version through your plugin." ChatGPT is not offered
   `request_datasheet_upload` and `confirm_datasheet_upload` (`server/calling_client.py`). The reason is that
   uploads carry a fee, and the plugin may not sell. This is a risk to weigh, not a known rejection.
4. **"(free)" still reaches ChatGPT in one place.** It's in the "extracting" message (`extraction/eta.py:80-82`,
   `POLL_COPY`). See item 6. It's a one-word server fix in the private repo, which this task may not change.

## 1. OpenAI's requirements (read 2026-12-23)

Sources:
- [S1] https://developers.openai.com/plugins/deploy/submission (upload, review, manifest field reference)
- [S2] https://developers.openai.com/plugins/deploy/submission-errors (validation codes, final-submission rules)
- [S3] https://developers.openai.com/plugins/plugin-guidelines (policy)
- [S4] https://developers.openai.com/plugins/deploy/app-review (remote MCP review)
- [S5] https://developers.openai.com/plugins/build/auth (OAuth)
- [S6] https://agent-plugins.org/schemas/1.0.0/ and https://agent-plugins.org/schemas/1.1.0/ (JSON schemas)


**(a) Package format.** It's a ZIP of one plugin.
- Agent Plugins layout: `plugin.json` at the ZIP root with `"$schema":
  "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"`, plus `mcp.json`, `skills/<name>/SKILL.md` and
  `assets/` [S1]. "Keep plugin.json, mcp.json, skills/, and assets/ at the plugin root."
- The ZIP may hold "exactly one plugin root, either at the archive root or in one top-level directory" [S2].
- It must contain "at least one valid skill" (`plugin_runtime_surface_missing`) [S2]. That's why the package
  ships the `datasheet-lookup` skill.
- Limits: 100 MB compressed, 512 MiB extracted, 5,000 entries, paths with `/` only, no `..`, at most 20
  segments [S2].
- It may not contain `.app.json`/`apps`, lifecycle hooks, `test_credentials` or `reviewer_instructions` [S1].
- OpenAI-specific settings go under `extensions["com.openai"]` in `plugin.json` (`interface`, `review`,
  `publication`) and on the server entry in `mcp.json` (`auth`) [S1].
- Schema note: OpenAI's own `mcp.json` example puts `extensions` on the server entry under the 1.0.0
  `$schema`. The published 1.0.0 MCP schema forbids extra keys there; 1.1.0 allows them [S6]. The package
  follows OpenAI's example (1.0.0). `validate_package.py` checks the server entry against the 1.1.0 shape.

**(b) Remote MCP auth** [S1, S5].
- `auth.type` is `"oauth"`, with `authorizationUrl`, `tokenUrl` and `client.mode`. For `"dcr"`, add
  `registrationUrl`. All of them must be HTTPS.
- "Public remote MCP submissions don't support API keys, fixed bearer tokens, or nonempty server headers."
- Secrets go only in the dashboard.

**(c) Listing fields and limits** [S1, S2]:
- `displayName` and `shortDescription`: at most 30 characters each.
- `longDescription`: at most 4,000 characters.
- `developerName`: at most 80 characters. It's replaced by the verified identity's name.
- `category`: one of Productivity, Creativity, Developer Tools, Business & Operations, Data & Analytics,
  Communication, Education & Research, Security, Finance, Healthcare, Travel, Entertainment, Other.
- `capabilities`: at most 20, of at most 120 characters each.
- Four HTTPS URLs (website, support, privacy, terms) of at most 1,024 characters. "Public URLs must be
  accessible and identify the same publisher as the submission."
- `defaultPrompt`: at most 3, at most 128 characters each, unique, with no `@` mentions.
- `brandColor`: at least 2:1 contrast against white. `brandColorDark`: at least 2:1 against `#212121`.
- Policy: no "MCP", "MCP Server" or "Plugin" appended to the name. Don't "advertise pricing, subscriptions,
  free trials, discounts, or promotions" [S3].

**(d) Images** [S1, S2].
- PNG, JPEG, WebP or SVG, at most 5 MiB.
- Square, at least 48×48 px, at most 4,096 px.
- `logo` (the primary icon) and `composerIcon` are needed. Dark variants are optional.
- Paths are relative and start with `./`.

**(e) Test cases** [S1, S2]: "exactly five positive and three negative cases".
- Positive cases need `description`, `prompt`, `tools_triggered` and `expected_behavior`. `file_attachment_urls`
  and `expected_output_url` are optional.
- Negative cases need `description` and `prompt`.
- Cases imported from the ZIP are read-only in the dashboard.

**(f) Demo video** [S1, S2]:
- "Demonstrate the test cases and plugin functionality, and provide an accessible recording URL."
- "A demo-recording URL that shows the main use cases and tools across supported platforms."
- No length or format is given. Release notes are also required.

**(g) Review account** [S1, S3, S4]:
- "a dedicated test account, login URL, workspace or tenant details, and sign-in instructions. Use sample data …
  should work immediately without MFA approval, email or SMS codes, magic links, or private-network access."
- "Plugins that require additional login steps, such as a new account sign-up … will be rejected."
- Keep the account for later reviews.

**(h) Domain verification: a file at a URL, not DNS** [S1, S2]:
- "host the exact challenge token as plain text at … `https://<challenge-base-host>/.well-known/openai-apps-challenge`.
  Return only the exact token."
- "The challenge base must be an HTTPS origin on the MCP hostname or an eligible parent domain."

**(i) Tool annotations** [S3, S4, S2]:
- Every tool needs explicit `readOnlyHint`, `destructiveHint` and `openWorldHint` booleans.
- The guidelines page says "Annotation justifications are no longer required" [S3]. The submission-errors page
  still lists `justification_required`, "a justification for each value on every MCP tool" [S2]. So item 5
  gives one for each.
- "The dashboard displays the annotation values provided by your server": justifications can't override them [S4].
- Policy attestations: "complete the required policy attestations" [S1]. Their wording appears only in the
  portal. Before ticking them, read [S3], in particular 1.4 (test credentials), 3.3 to 3.5 (intent, fair play,
  third-party APIs), 4 (privacy), 5.1 (commerce) and 6.3 (annotations).

**(j) Commerce** [S3 5.1]:
- "Plugins must not display subscription plans, initiate new subscriptions, or promote upgrades."
- A plugin may say a feature isn't on the user's plan, and link to an informational page, never a checkout.

**(k) Official validator.** None is published. The portal validates on upload and reports the codes in [S2].
`validate_package.py` checks those codes offline, plus the JSON schema shape [S6]. In a one-off manual check
(not committed), a copy with nine planted faults failed on all nine.

## 2. The package, and every portal field

**ZIP** `sheetsdata-openai-plugin.zip` (17,050 bytes, sha256 `fc915b9a…3abd7`):
- `plugin.json`
- `mcp.json`
- `skills/datasheet-lookup/SKILL.md`
- `assets/logo.png` (512×512 PNG)
- `assets/icon.png` (192×192 PNG)

Both PNGs are the opaque SheetsData chip icon.

| Portal field | Value | Imported from |
|---|---|---|
| Organization / project | Octoco, a project with global data residency | portal |
| Developer identity | The verified Octoco business identity. The ZIP's `developerName` is "Octoco Consulting" and is replaced by the verified name. | portal |
| Package name / version | `sheetsdata` / `1.0.0` | ZIP |
| Display name | SheetsData Datasheets (21 characters) | ZIP |
| Short description | Component datasheets and specs (30 characters) | ZIP |
| Long description | The master description, 1,171 characters, with no pricing or plan wording | ZIP |
| Category | Developer Tools | ZIP |
| Capabilities | Read datasheet sections; Find parts by specification; Compare parts; Suggest alternative parts; Check a bill of materials; Check operating conditions against ratings | ZIP |
| Website | https://sheetsdata.com | ZIP |
| Support | https://sheetsdata.com/contact (support@sheetsdata.com) | ZIP |
| Privacy policy | https://sheetsdata.com/privacy ("Octoco Consulting (PTY) LTD, trading as SheetsData") | ZIP |
| Terms | https://sheetsdata.com/terms | ZIP |
| Starter prompts | The three required questions, below | ZIP |
| Brand colours | `#059669` (3.77:1 on white) / `#10B981` (6.35:1 on #212121) | ZIP |
| Logo / composer icon | `./assets/logo.png` / `./assets/icon.png` | ZIP |
| MCP server URL | https://mcp.sheetsdata.com/mcp (Streamable HTTP) | ZIP |
| Auth | OAuth. `authorizationUrl` https://mcp.sheetsdata.com/authorize, `tokenUrl` …/token, `registrationUrl` …/register. `client.mode` `dcr`. `resource` https://mcp.sheetsdata.com/mcp. `baseScopes` `["mcp:tools"]`. These match the live `/.well-known/oauth-authorization-server`. | ZIP |
| Client secret | none (DCR public client) | — |
| Domain verification | the token, served at https://mcp.sheetsdata.com/.well-known/openai-apps-challenge | item 3 |
| Tool annotation justifications | item 5 | portal |
| Positive test cases (5) | below | ZIP |
| Negative test cases (3) | below | ZIP |
| Demo recording URL | **missing** | Blocker 2 |
| Commerce | `false`: "SheetsData does not sell anything in ChatGPT. Users sign in to an existing SheetsData account." | ZIP |
| Release notes | "First release in the ChatGPT directory: read datasheet sections by part number, find parts by specification, compare parts, suggest alternatives, and check bills of materials and operating conditions against datasheet ratings." | ZIP |
| Countries | not set in the ZIP; choose in the portal | portal |
| Reviewer credentials | item 4 | portal |

**Starter prompts and the first three positive cases**, each with its expected tool:

| Prompt | Tool |
|---|---|
| Is the TPS54302 fine with 24 V in and 2.5 A out? | `check_design_fit` |
| Find buck converters that take 24 V in and give at least 2 A, in stock at JLCPCB. | `find_parts` |
| What I2C addresses does the BME280 support, and how do I choose between them? | `read_datasheet` |

The other two positive cases:
- "Check this BOM: TPS54302 x10, LM2596S-5.0 x5" → `check_bom`
- "What are some alternatives to the AMS1117-3.3?" → `find_alternative`

The three negative cases:
- "What's the weather in Cape Town?": no tool call.
- "Pinout of 100nF": the plugin asks for a part number instead of guessing.
- "Write me a poem about capacitors.": no tool call.

The expected behaviours are in `plugin.json`. The TPS54302 case expects an overall WARNING: 24 V passes inside
the 4.5–28 V recommended range, and 2.5 A is above the 80% derating line of the 3 A rating or is listed as
unmatched. That follows the tool's own rules. **None of the eight cases has been run in ChatGPT.** Run them on
the reviewer account before submitting, as OpenAI asks [S1].

## 3. DNS

- `sheetsdata.com` NS: `macy.ns.cloudflare.com` and `nash.ns.cloudflare.com`. The SOA is `dns.cloudflare.com`.
- `mcp.sheetsdata.com` is a CNAME to Railway.
- These were resolved with DNS-over-HTTPS (cloudflare-dns.com), because there's no `dig` on this machine.

**OpenAI doesn't use DNS for this.** Its domain check is the plain-text file in 1(h), so no TXT record is needed.
The route already exists in the private server repo: `server/openai_challenge.py`, which serves the
`OPENAI_APPS_CHALLENGE` setting and answers 404 while it is unset. To pass the check:
1. Copy the token the portal shows into the `OPENAI_APPS_CHALLENGE` variable on the production API service.
   Changing it redeploys.
2. Open the URL and check it returns exactly the token.
3. Click Verify Domain.

If the portal names `sheetsdata.com` instead of the MCP host, the web app needs the same route (it 404s today).

To add a TXT record anyway (for some other purpose), the only route found is Cloudflare's dashboard, using the
account that owns the zone. No Cloudflare API token or tool is configured on this machine or in either repo's
CI. Searches for `CLOUDFLARE_*`, `CF_API*`, `wrangler` and `flarectl` found nothing. A scoped token (Zone → DNS
→ Edit on `sheetsdata.com`) would be needed to script it.

## 4. Review account

- SheetsData's users live in Supabase Auth, and the web login is email and password
  (`web/src/app/(auth)/login/login-form.tsx`). Supabase stores only a password hash, so no plaintext copy
  exists in SheetsData.
- The private repo records that the ChatGPT reviewer login was created on 23 December:
  `docs/design/directory-listings-2026-12-20.md` ("Reviewer accounts") and `PLAN-IN-PROGRESS.md` §1.3.
  It's an email-and-password login with no MFA, on its own organisation that does not bill. Where its
  password is kept is recorded in that doc.
- **Not verified from here**: this session has no production database or Supabase access, and logging in to
  test it was out of scope. Before submitting, sign in once at https://sheetsdata.com/login, then run the five
  positive cases from ChatGPT on it.

If it doesn't exist: sign up at https://sheetsdata.com/signup with the address and confirm the email once,
then set its organisation up as the private doc describes for the Claude reviewer account (the admin commands
are in the private repo's `AGENTS.md`), and store the password where that doc says.

Review details:
- Login URL: https://sheetsdata.com/login
- Username: the reviewer address
- Password: from where the private doc says it is kept
- Instructions: "Add the plugin, click Connect, sign in with the email and password above, and approve access.
  No MFA or email code is needed."

## 5. Tool annotations and justifications

ChatGPT is offered 12 tools. `served_tools(chatgpt=True)` leaves out the two upload tools. The values below come
from `src/sheetsdata/server/tools/definitions.py` and were confirmed on the live server's `tools/list` on
2026-12-23. Every tool is `openWorldHint: true`, and none is destructive.

| Tool | read-only / destructive / open-world | Justification |
|---|---|---|
| `search_parts` | true / false / true | Looks up public distributor listings (JLCPCB, Mouser, DigiKey) for any part number or keyword and returns them; it writes nothing. |
| `find_parts` | true / false / true | Filters the public parts catalogue by the given limits and returns matches with pass/fail/unknown per limit; it writes nothing and covers any manufacturer. |
| `get_part_details` | true / false / true | Returns one public part's parameters, stock and datasheet status. With `prefetch_datasheet` it also queues that datasheet's reading (additive: a cached copy, nothing deleted, overwritten or sent), which counts toward the monthly datasheet usage (metered usage, not a purchase). |
| `check_bom` | true / false / true | Checks the pasted lines against public lifecycle, stock and compliance data and returns findings; it changes nothing the user owns. |
| `prefetch_datasheets` | false / false / true | Queues up to 20 public datasheets for reading, which is queued work, so it is not read-only. It is additive: nothing is deleted, overwritten or sent. A datasheet it starts counts toward the monthly datasheet usage (metered usage, not a purchase). |
| `check_extraction_status` | true / false / true | Reports the progress of datasheet readings; it changes nothing. |
| `read_datasheet` | true / false / true | Returns sections of a public datasheet, or one of the organisation's private uploads, as text and tables with page citations. If that datasheet has not been read yet, the call also queues its reading (additive: it adds a cached copy, never deletes, overwrites or sends anything), and a datasheet it returns or starts counts toward the organisation's monthly datasheet usage (metered usage, not a purchase). |
| `search_datasheets` | true / false / true | Searches the text of datasheets already read, public ones and the organisation's private uploads, and returns excerpts; it changes nothing and never counts toward datasheet usage. |
| `compare_parts` | true / false / true | Compares 2-5 public parts side by side from their parameters and datasheet summaries. If that datasheet has not been read yet, the call also queues its reading (additive: it adds a cached copy, never deletes, overwrites or sends anything), and a datasheet it returns or starts counts toward the organisation's monthly datasheet usage (metered usage, not a purchase). |
| `check_design_fit` | true / false / true | Compares the given operating conditions with the part's datasheet ratings and returns a verdict per condition. If that datasheet has not been read yet, the call also queues its reading (additive: it adds a cached copy, never deletes, overwrites or sends anything), and a datasheet it returns or starts counts toward the organisation's monthly datasheet usage (metered usage, not a purchase). |
| `analyze_image` | true / false / true | Reads values off a figure in a datasheet SheetsData already holds. That datasheet counts toward the organisation's monthly datasheet usage (metered usage, not a purchase); nothing is written, deleted or sent. |
| `find_alternative` | true / false / true | Ranks public substitutes for one part by spec, package and stock. If that datasheet has not been read yet, the call also queues its reading (additive: it adds a cached copy, never deletes, overwrites or sends anything), and a datasheet it returns or starts counts toward the organisation's monthly datasheet usage (metered usage, not a purchase). |

These follow the justifications the owner approved on 23 December (private repo, `docs/design/directory-listings-2026-12-20.md`, "Tool annotations"). Open-world for all of them: the tools cover any public part or datasheet from any manufacturer and fetch public
datasheets from the web, not a bounded private workspace.

Not offered to ChatGPT, for other directories only:
- `request_datasheet_upload` (false / false / true)
- `confirm_datasheet_upload` (false / true / true): it can charge a one-off upload fee.

`idempotentHint` is true on the eleven read tools and false on `prefetch_datasheets`. OpenAI doesn't ask for it.

## 6. Would the three answers show prices, plans or upgrade prompts?

This was traced in the private repo's code. The caller is ChatGPT on the Enterprise reviewer org, so no plan
limit or spend cap fires.

- **SheetsData plans, prices, upgrades, billing links:** none, on all three prompts.
  - For a ChatGPT caller, `_meta.cost_cents` is removed (`server/tools/pipeline.py:791-793`).
  - Refusals drop the commerce fields (`server/tools/errors.py:114-200`, `COMMERCE_FIELDS`).
  - `trial_quota` is attached only on the Free plan (`pipeline.py:899`).
- **Left in:**
  - The word "(free)" in the "extracting" message: "call check_extraction_status (free)"
    (`extraction/eta.py:80-82`). This reaches ChatGPT when the TPS54302 or BME280 datasheet is still being
    read. The tool descriptions already drop this word for ChatGPT (`pricing_text.py`); results don't.
  - `_meta.datasheets_counted`, and the "A datasheet counts once a month…" hint on a datasheet still being read
    (`services/datasheet_service.py:89-94`). These state counting rules, not prices, and match ChatGPT's tool
    descriptions.
  - "This call is not charged" (`datasheet_service.py:95,246,257`). This only appears under per-call pricing.
    Production defaults to per-datasheet (`config.py:164`); an override couldn't be checked from here.
- **Distributor component prices:**
  - Not in `check_design_fit`, `find_parts` or `read_datasheet` results. `find_parts` rows carry stock and the
    LCSC number only (`services/discovery_service.py:816-870`).
  - If the model also calls `search_parts` or `get_part_details`, those return JLCPCB, Mouser and DigiKey unit
    prices and price breaks (`providers/search.py:176-190`, `services/part_details_service.py`). These are the
    distributors' prices for physical parts, not SheetsData pricing.

## Not verified

- Uploading the ZIP to the portal. It needs the verified org and a portal login.
- Running the test cases in ChatGPT.
- Whether the reviewer account can sign in.
- ChatGPT's own `tools/list`. Without sign-in, the live server returns the default list, so the 12-tool ChatGPT
  list above comes from the code, not the live server.
