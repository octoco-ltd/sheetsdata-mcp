// The tool, prompt and resource lists are written out in three places
// that scanners and clients read separately: manifest.json (Claude
// Desktop bundle), .well-known/mcp/server-card.json and the README.
// They have drifted before (the server card listed 12 tools after the
// server had 14), so they must name the same things.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const REPO_ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const read = (file) => readFileSync(join(REPO_ROOT, file), "utf8");
const readJson = (file) => JSON.parse(read(file));

const names = (items) => items.map((item) => item.name ?? item.uri ?? item);

/** The backticked first-column names of the table under a README `## heading`. */
function readmeTableNames(heading) {
  const lines = read("README.md").split(/\r?\n/);
  const start = lines.indexOf(`## ${heading}`);
  assert.notEqual(start, -1, `README has no "## ${heading}" section`);
  const found = [];
  for (const line of lines.slice(start + 1)) {
    if (line.startsWith("## ")) break;
    const match = /^\| `([^`]+)` \|/.exec(line);
    if (match) found.push(match[1]);
  }
  return found;
}

const manifestTools = names(readJson("manifest.json").tools);

test("the tool list has no duplicates", () => {
  assert.equal(new Set(manifestTools).size, manifestTools.length);
});

test("the server card and the README list the bundle's tools", () => {
  assert.deepEqual(names(readJson(".well-known/mcp/server-card.json").tools), manifestTools);
  assert.deepEqual(readmeTableNames("Tools"), manifestTools);
});

test("the README lists the server card's prompts and resources", () => {
  const card = readJson(".well-known/mcp/server-card.json");
  assert.deepEqual(readmeTableNames("Prompts"), card.prompts);
  assert.deepEqual(readmeTableNames("Resources"), card.resources);
});

// mcp.json at the root is the Agent Plugins (Open Plugins) MCP file that
// plugin directories read (Cursor's, now Grok Build's). It held our own
// tool/prompt lists until 2026-12-20, and the directory read each of its
// top-level keys as a server: "Includes 12 MCP servers", one of them
// named "authentication". The schema allows only these two keys.
test("mcp.json is an Agent Plugins MCP file naming the one remote server", () => {
  const mcp = readJson("mcp.json");
  assert.deepEqual(Object.keys(mcp).sort(), ["$schema", "mcpServers"]);
  assert.equal(mcp.$schema, "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json");
  assert.deepEqual(mcp.mcpServers, {
    sheetsdata: { type: "streamable-http", url: "https://mcp.sheetsdata.com/mcp" },
  });
  assert.equal(readJson(".plugin/plugin.json").name, "sheetsdata");
});

test("every listing points at the same server URL", () => {
  const url = "https://mcp.sheetsdata.com/mcp";
  assert.equal(readJson("mcp.json").mcpServers.sheetsdata.url, url);
  assert.equal(readJson(".well-known/mcp/server-card.json").url, url);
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
