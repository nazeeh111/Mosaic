# Hand off an interrupted worker over MCP

Run two local clients with the [official TypeScript SDK](https://github.com/modelcontextprotocol/typescript-sdk/tree/v1.x).
Use Git, Python 3.11 or later, and Node.js with npm. From the Mosaic checkout,
install the example dependency under `work` and run the demonstration.

```sh
npm install --prefix work/sdk-client --ignore-scripts --no-audit --no-fund @modelcontextprotocol/sdk@1.30.0
python3 -B examples/sdk_checkpoint.py --keep work/sdk-trial
```

If you already have the SDK, skip the install and pass `--sdk DIR` where
`DIR/node_modules/@modelcontextprotocol/sdk` exists. Use a fresh directory
for `--keep`, or omit it for a temporary run. The demo needs no account,
model, or desktop configuration.

The [first client](../examples/sdk-worker.mjs) updates two dependent files.
It calls `mosaic_checkpoint`, checks the returned digest, reverts the files
and exits without disconnecting cleanly. Its code still leaves the second
field lowercase. Open `work/sdk-trial/.mosaic/results/*/next.json` for the
remaining check and the three behaviors to preserve.

The [driver](../examples/sdk_checkpoint.py) passes that task to a second
worker with `mosaic run --from-next`. It sees the first edit in its checkout,
finishes the fix and checkpoints before undoing it. The polling interval
exceeds the timeout, and neither worker commits. Both clients also confirm
that an extra file path is refused.

The final result is `selected`. The second checkpoint already contains the
complete solution. The driver audits both searches, tests the patch with
`git apply --check` and checks 90 Unicode pairs twice. Inspect
`work/sdk-trial/certificate.json` for both confirmations.

If a client retries a checkpoint, the parent stores the same label and
file contents once per run. A changed label or changed contents count as
a separate snapshot. In `mosaic inspect`, `events` counts stored checkpoints
and `duplicate_events` counts recognized retries. The default run accepts
128 intermediate snapshots across events, polls and commits. The parent
examines up to 512 event files. Further files count toward both
`event_overflow` and `skipped`. Each MCP server still queues at most 128
events, including retries. The final state is captured separately.
