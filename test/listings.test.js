// The tool list is written out twice, in manifest.json (Claude Desktop
// bundle) and the README, and they must name the same tools. The README
// alone lists the prompts and resources; scripts/check-live.mjs compares
// all three lists with the hosted server.
//
// The repo held a third copy until 2026-12-21, a home-made
// .well-known/mcp/server-card.json, and it drifted (12 tools when the
// server had 14). The hosted server serves the real card, in the Server
// Card schema, at https://mcp.sheetsdata.com/mcp/server-card.

import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { readmeTableNames } from "../scripts/check-live.mjs";

const REPO_ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const read = (file) => readFileSync(join(REPO_ROOT, file), "utf8");
const readJson = (file) => JSON.parse(read(file));

/** The backticked first-column names of the table under a README `## heading`. */
function readmeNames(heading) {
  const found = readmeTableNames(read("README.md"), heading);
  assert.ok(found.length > 0, `README has no "## ${heading}" table`);
  return found;
}

const manifestTools = readJson("manifest.json").tools.map((tool) => tool.name);

test("the tool list has no duplicates", () => {
  assert.equal(new Set(manifestTools).size, manifestTools.length);
});

test("the README lists the bundle's tools", () => {
  assert.deepEqual(readmeNames("Tools"), manifestTools);
});

test("the README lists prompts and resources, each once", () => {
  for (const heading of ["Prompts", "Resources"]) {
    const found = readmeNames(heading);
    assert.equal(new Set(found).size, found.length, `README ${heading} has a duplicate`);
  }
  for (const uri of readmeNames("Resources")) assert.match(uri, /^sheetsdata:\/\//);
});

// A repo file at .well-known/ is served by no host, and the old one's
// top-level "transport" and "authentication" keys are the likely source
// of directories listing servers by those names.
test("the repo carries no server card of its own", () => {
  assert.ok(!existsSync(join(REPO_ROOT, ".well-known")), "the server card is served by the hosted server, not this repo");
});

// The repo root is an Agent Plugins package (https://agent-plugins.org):
// plugin directories (Cursor's, now Grok Build's; OpenAI's; Kiro; Devin)
// read plugin.json and mcp.json from it. mcp.json held our own
// tool/prompt lists until 2026-12-20, and a directory read each of its
// top-level keys as a server: "Includes 12 MCP servers", one of them
// named "authentication". The manifest sat in .plugin/plugin.json, a
// location the spec never had, until 2026-12-21.
const AGENT_PLUGINS_VERSION = "1.1.0";

test("plugin.json is an Agent Plugins manifest at the root", () => {
  assert.ok(!existsSync(join(REPO_ROOT, ".plugin")), ".plugin/ is not a manifest location: use root plugin.json");
  const plugin = readJson("plugin.json");
  assert.equal(plugin.$schema, `https://agent-plugins.org/schemas/${AGENT_PLUGINS_VERSION}/plugin.schema.json`);
  // The schema is closed; a client reports and drops any other key.
  const allowed = [
    "$schema", "name", "version", "displayName", "description", "author", "homepage", "repository",
    "license", "privacyPolicyUrl", "termsOfServiceUrl", "keywords", "extensions",
  ];
  assert.deepEqual(Object.keys(plugin).filter((key) => !allowed.includes(key)), []);
  assert.deepEqual(Object.keys(plugin.author).filter((key) => !["name", "email", "url"].includes(key)), []);
  assert.match(plugin.name, /^[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$/);
  assert.doesNotMatch(plugin.name, /--|\.\./);
  assert.equal(plugin.name, "sheetsdata");
  assert.equal(plugin.displayName, "SheetsData");
  assert.equal(plugin.privacyPolicyUrl, "https://sheetsdata.com/privacy");
  assert.equal(plugin.termsOfServiceUrl, "https://sheetsdata.com/terms");
});

test("mcp.json is an Agent Plugins MCP file naming the one remote server", () => {
  const mcp = readJson("mcp.json");
  assert.deepEqual(Object.keys(mcp).sort(), ["$schema", "mcpServers"]);
  // It must name the same spec version as plugin.json, or a client
  // disables it.
  assert.equal(mcp.$schema, `https://agent-plugins.org/schemas/${AGENT_PLUGINS_VERSION}/mcp.schema.json`);
  assert.deepEqual(mcp.mcpServers, {
    sheetsdata: { type: "streamable-http", url: "https://mcp.sheetsdata.com/mcp" },
  });
});

// The spec reserves assets/ for icon.<ext> files and nothing else.
test("assets/ holds only the plugin icon, the same image as logo.png", () => {
  assert.deepEqual(readdirSync(join(REPO_ROOT, "assets")), ["icon.png"]);
  assert.ok(
    readFileSync(join(REPO_ROOT, "assets/icon.png")).equals(readFileSync(join(REPO_ROOT, "logo.png"))),
    "assets/icon.png differs from logo.png",
  );
});

test("every listing points at the same server URL", () => {
  const url = "https://mcp.sheetsdata.com/mcp";
  assert.equal(readJson("mcp.json").mcpServers.sheetsdata.url, url);
  assert.deepEqual(
    readJson("server.json").remotes.map((r) => r.url),
    [url],
  );
});

// Glama lists the hosted server as a connector under its MCP Registry
// name, separately from the repository's server listing, and directories
// such as awesome-remote-mcp-servers check the README links back to it.
test("the README links to the Glama connector listing for server.json's name", () => {
  const listing = `https://glama.ai/mcp/connectors/${readJson("server.json").name}`;
  const badge = `[![SheetsData MCP connector](${listing}/badges/score.svg)](${listing})`;
  assert.ok(read("README.md").includes(badge), `README has no badge linking to ${listing}`);
});
