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
// home-made shape matched neither the Server Card schema nor the hosted
// card. (The "transport" and "authentication" servers in directory
// listings came from the old mcp.json; see the next test's note.)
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
// 1.0.0, not 1.1.0 (tagged 2026-12-16): a client must reject a version it
// does not support, and Codex, Hermes and OpenHands accept only 1.0.0.
// Move when they do; 1.1.0 adds displayName and the policy links.
const AGENT_PLUGINS_VERSION = "1.0.0";

test("plugin.json is an Agent Plugins manifest at the root", () => {
  assert.ok(!existsSync(join(REPO_ROOT, ".plugin")), ".plugin/ is not a manifest location: use root plugin.json");
  const plugin = readJson("plugin.json");
  assert.equal(plugin.$schema, `https://agent-plugins.org/schemas/${AGENT_PLUGINS_VERSION}/plugin.schema.json`);
  // The schema is closed; a client reports and drops any other key.
  const allowed = [
    "$schema", "name", "version", "description", "author", "homepage", "repository",
    "license", "keywords", "extensions",
  ];
  assert.deepEqual(Object.keys(plugin).filter((key) => !allowed.includes(key)), []);
  assert.deepEqual(Object.keys(plugin.author).filter((key) => !["name", "email", "url"].includes(key)), []);
  assert.match(plugin.name, /^[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$/);
  assert.doesNotMatch(plugin.name, /--|\.\./);
  assert.equal(plugin.name, "sheetsdata");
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

// Spec 1.1.0 reserves assets/ for icon.<ext> files and nothing else;
// under 1.0.0 nothing reads it, so it is ready for when clients move.
test("assets/ holds only the plugin icon, the same image as logo.png", () => {
  assert.deepEqual(
    readdirSync(join(REPO_ROOT, "assets")).filter((f) => !f.endsWith(".DS_Store")),
    ["icon.png"],
  );
  assert.ok(
    readFileSync(join(REPO_ROOT, "assets/icon.png")).equals(readFileSync(join(REPO_ROOT, "logo.png"))),
    "assets/icon.png differs from logo.png",
  );
});

// The Claude Code plugin lives in its own folder, listed by the
// marketplace file at .claude-plugin/marketplace.json, so that
// `/plugin marketplace add octoco-ltd/sheetsdata-mcp` finds it. It is
// not the repo root: Claude Code installs the npm dependencies of a
// plugin root that holds package.json and a lockfile, Anthropic's
// directory holds such a plugin for review, and claude.ai won't install
// one with a top-level bin/. Rules from code.claude.com/docs/en/plugins
// and claude.com/docs/plugins/pre-submission-checklist.
const CLAUDE_PLUGIN = "plugins/sheetsdata";

test("the Claude Code marketplace lists the plugin under its own name", () => {
  const marketplace = readJson(".claude-plugin/marketplace.json");
  assert.equal(marketplace.name, "sheetsdata");
  assert.ok(marketplace.owner?.name, "marketplace.json needs owner.name");
  assert.deepEqual(marketplace.plugins.map((p) => [p.name, p.source]), [["sheetsdata", `./${CLAUDE_PLUGIN}`]]);
  // The install id is <entry name>@<marketplace>; the skills prefix is
  // the manifest name. They must agree.
  assert.equal(readJson(`${CLAUDE_PLUGIN}/.claude-plugin/plugin.json`).name, marketplace.plugins[0].name);
  // plugin.json carries the version; a second one in the entry draws a warning.
  assert.equal(marketplace.plugins[0].version, undefined);
});

test("the Claude Code plugin is a remote MCP server and a skill, and nothing that runs locally", () => {
  assert.deepEqual(readJson(`${CLAUDE_PLUGIN}/.mcp.json`), {
    mcpServers: { sheetsdata: { type: "http", url: "https://mcp.sheetsdata.com/mcp" } },
  });
  // .DS_Store is git-ignored; Finder may still drop one in a checkout.
  const files = readdirSync(join(REPO_ROOT, CLAUDE_PLUGIN), { recursive: true })
    .filter((f) => !f.endsWith(".DS_Store"))
    .sort();
  assert.deepEqual(files, [
    ".claude-plugin",
    ".claude-plugin/plugin.json",
    ".mcp.json",
    "README.md",
    "icon.png",
    "skills",
    "skills/datasheet-lookup",
    "skills/datasheet-lookup/SKILL.md",
  ]);
});

test("the Claude Code plugin's skill says when to use it and names no price", () => {
  const skill = read(`${CLAUDE_PLUGIN}/skills/datasheet-lookup/SKILL.md`);
  const [, frontmatter] = /^---\n([\s\S]*?)\n---\n/.exec(skill) ?? [];
  assert.ok(frontmatter, "SKILL.md needs frontmatter");
  assert.match(frontmatter, /^name: datasheet-lookup$/m);
  const description = /^description: (.+)$/m.exec(frontmatter)?.[1] ?? "";
  assert.ok(description.length > 0 && description.length <= 1024, "description must be 1 to 1024 characters");
  assert.match(description, /Use when/);
  // An unquoted ": " is not valid YAML, and the strict validator lets it pass.
  assert.doesNotMatch(description, /: /);
  assert.ok(skill.slice(skill.indexOf("\n---\n", 4) + 5).trim().length > 200, "SKILL.md needs instructions");
  assert.doesNotMatch(skill, /\bpric|\bupgrade|[$€]\d|\d ?¢/i);
});

test("the Claude Code plugin has what Anthropic's directory requires", () => {
  const plugin = readJson(`${CLAUDE_PLUGIN}/.claude-plugin/plugin.json`);
  assert.match(plugin.name, /^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$/);
  for (const field of ["displayName", "version", "description", "license"]) assert.ok(plugin[field], `plugin.json needs ${field}`);
  assert.ok(plugin.author?.name, "plugin.json needs author.name");
  for (const field of ["homepage", "documentationUrl", "supportUrl", "privacyPolicyUrl", "termsOfServiceUrl"]) {
    assert.match(plugin[field], /^https:\/\//, `${field} must be an https URL`);
  }
  assert.equal(plugin.icon, "./icon.png");
  assert.ok(
    readFileSync(join(REPO_ROOT, CLAUDE_PLUGIN, "icon.png")).equals(readFileSync(join(REPO_ROOT, "logo.png"))),
    `${CLAUDE_PLUGIN}/icon.png differs from logo.png`,
  );
  // The directory shows the README as the listing and blocks one under
  // 40 words, not counting code blocks.
  const prose = read(`${CLAUDE_PLUGIN}/README.md`).replace(/```[\s\S]*?```/g, "");
  const words = prose.split(/\s+/).filter((w) => /\w/.test(w)).length;
  assert.ok(words >= 40, `${CLAUDE_PLUGIN}/README.md has ${words} words outside code blocks`);
});

// The Gemini CLI gallery indexes a public repo with the
// gemini-cli-extension topic and gemini-extension.json at its root.
// Gemini CLI requires name and version, and a name of letters, digits
// and dashes. httpUrl is Streamable HTTP in every Gemini CLI version
// (`url` meant SSE before `type` existed); `gemini extensions validate`
// warns that it is deprecated, and still passes.
test("gemini-extension.json is a Gemini CLI extension for the remote server", () => {
  const extension = readJson("gemini-extension.json");
  assert.equal(extension.name, "sheetsdata");
  assert.match(extension.name, /^[a-zA-Z0-9-]+$/);
  assert.ok(extension.version, "gemini-extension.json needs a version");
  assert.deepEqual(extension.mcpServers, { sheetsdata: { httpUrl: "https://mcp.sheetsdata.com/mcp" } });
  // Gemini CLI loads these from an extension's root; the repo root is the
  // extension, so none may appear by accident.
  for (const path of ["GEMINI.md", "commands", "skills", "agents", "hooks", "policies"]) {
    assert.ok(!existsSync(join(REPO_ROOT, path)), `${path} at the root would load into every Gemini CLI session`);
  }
});

test("every listing points at the same server URL", () => {
  const url = "https://mcp.sheetsdata.com/mcp";
  assert.equal(readJson("mcp.json").mcpServers.sheetsdata.url, url);
  assert.equal(readJson(`${CLAUDE_PLUGIN}/.mcp.json`).mcpServers.sheetsdata.url, url);
  assert.equal(readJson("gemini-extension.json").mcpServers.sheetsdata.httpUrl, url);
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
