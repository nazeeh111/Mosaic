// A local scripted MCP client for sdk_checkpoint.py. No model or credentials.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync, realpathSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const [prefix, python, stage] = process.argv.slice(2);
const sdk = createRequire(join(prefix, "package.json"));
const { Client } = sdk("@modelcontextprotocol/sdk/client/index.js");
const { StdioClientTransport } = sdk("@modelcontextprotocol/sdk/client/stdio.js");
const { MOSAIC_ROOT, MOSAIC_TASK } = process.env;
assert.equal(realpathSync(MOSAIC_ROOT), realpathSync(process.cwd()));

const client = new Client({ name: "mosaic-example", version: "1" }, { capabilities: {} });
const transport = new StdioClientTransport({
  command: python,
  args: ["-B", "-m", "mosaic", "worker-mcp"],
  cwd: fileURLToPath(new URL("../", import.meta.url)),
  env: { MOSAIC_ROOT, MOSAIC_TASK },
});
const call = (name, args) => client.callTool({ name, arguments: args });
await client.connect(transport);
try {
  const info = await call("mosaic_task", {});
  const task = JSON.parse(info.content[0].text);
  assert.deepEqual(task.paths, ["rules.py", "flags.py"]);
  assert.deepEqual(task.requires, { "rules.py": ["flags.py"] });
  assert(!JSON.stringify(info).includes("private-check.py"));
  if (stage === "second") {
    assert.deepEqual(task.resume.missing, ["tail"]);
    assert.deepEqual(task.resume.preserve.sort(), ["enabled", "head", "separator"]);
    assert(!("reproduce" in task.resume));
  }
  const refused = await call("mosaic_checkpoint", { label: "extra", path: "private-check.py" });
  assert.equal(refused.isError, true);

  const rules = readFileSync("rules.py", "utf8");
  const flags = readFileSync("flags.py", "utf8");
  const edited = {
    "flags.py": flags.replace("False", "True"),
    "rules.py": rules.replace(stage + ".lower()", stage + ".upper()"),
  };
  assert.notEqual(edited["rules.py"], rules);
  try {
    for (const [path, text] of Object.entries(edited)) writeFileSync(path, text);
    const label = "before-undo-" + stage;
    const saved = await call("mosaic_checkpoint", { label });
    const tree = createHash("sha256").update(JSON.stringify(edited)).digest("hex");
    assert.deepEqual(JSON.parse(saved.content[0].text), { queued: true, tree, label });
  } finally {
    writeFileSync("rules.py", rules);
    writeFileSync("flags.py", flags);
  }
  // Simulate a client exiting immediately after a successful reply.
  if (stage === "first") process.exit(17);
} finally {
  await client.close();
}
process.exitCode = 19;
