// Each .mjs script in scripts/ runs main() only as the process entry
// point: the other tests import them, where main() must not run. A
// guard that never matches skips main() silently (exit 0, no output),
// so every check that runs a script, in CI, build-mcpb.sh or the
// release workflow, would pass without checking. The arguments
// `bad args` are a usage error for all three scripts.

import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const SCRIPTS = join(dirname(fileURLToPath(import.meta.url)), "..", "scripts");

test("each script, started with bad arguments, prints its usage and exits 2", () => {
  for (const script of ["versions.mjs", "release-notes.mjs", "check-live.mjs"]) {
    const { status, stderr } = spawnSync(process.execPath, [join(SCRIPTS, script), "bad", "args"], { encoding: "utf8" });
    assert.equal(status, 2, `${script}: exit status ${status}; stderr:\n${stderr}`);
    assert.match(stderr, /^usage: /m, `${script}: no usage line on stderr`);
  }
});
