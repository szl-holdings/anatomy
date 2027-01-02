import assert from "node:assert/strict";
import { interpretLedgerObservation } from "../spaces/cosmos/ledger-observation.js";

const receipt = { digest: "a".repeat(64), parents: [], lambda: 0.91 };

function unavailable(result) {
  assert.equal(result.receipts, false);
  assert.equal(result.usable, false);
  assert.match(result.label, /^UNAVAILABLE · killinchu khipu ledger/);
  assert.doesNotMatch(result.label, /\bLIVE\b/);
}

unavailable(interpretLedgerObservation({
  httpOk: false, httpStatus: 503, body: { nodes: [receipt], status: "ok" },
}));
unavailable(interpretLedgerObservation({
  httpOk: true, httpStatus: 200, body: { status: "UNAVAILABLE", nodes: [receipt] },
}));
unavailable(interpretLedgerObservation({
  httpOk: true, httpStatus: 200,
  body: { space: "killinchu", error: "ConnectError", doctrine: "v11", khipu_root: null, nodes: [] },
}));
unavailable(interpretLedgerObservation({
  httpOk: true, httpStatus: 200, body: { nodes: [] },
}));
unavailable(interpretLedgerObservation({
  httpOk: true, httpStatus: 200, body: {},
}));
unavailable(interpretLedgerObservation({
  httpOk: true, httpStatus: 200, body: null,
}));

const emptyOk = interpretLedgerObservation({
  httpOk: true, httpStatus: 200, body: { status: "ok", nodes: [] },
});
assert.equal(emptyOk.receipts, false);
assert.equal(emptyOk.empty, true);
assert.doesNotMatch(emptyOk.label, /\bLIVE\b/);
assert.match(emptyOk.label, /0 receipts/);

const live = interpretLedgerObservation({
  httpOk: true, httpStatus: 200, body: { nodes: [receipt], slsa: "SLSA L1" },
});
assert.equal(live.receipts, true);
assert.equal(live.nodes.length, 1);
assert.doesNotMatch(live.label, /\bLIVE\b/);
assert.match(live.label, /1 receipts/);

const explicit = interpretLedgerObservation({
  httpOk: true, httpStatus: 200, body: { status: "ok", nodes: [receipt] },
});
assert.equal(explicit.receipts, true);

process.stdout.write(JSON.stringify({ ok: true }));
