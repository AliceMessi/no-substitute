// The "Check a medicine" verdict (web/src/verdict.js): green only when the pack is off the
// list or another pack of its group is known to be off the list that day. A group with no
// known member on the date ("membership unknown") is never green (review A7, 28/11/2026).
import { test } from "node:test";
import assert from "node:assert/strict";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const { verdictOf, glossReason, isSoft } = await import(pathToFileURL(join(root, "web", "src", "verdict.js")).href);

const short = (extra) => ({ packShort: true, grp: "58E", everGrouped: true, siblings: [], availableSiblings: 0, ...extra });

test("not on the list: green", () => {
  assert.deepEqual(verdictOf({ packShort: false, grp: null, siblings: [] }), { kind: "ok", code: "not-short" });
});

test("group known but no other member that day (the old green '0 of 0'): amber", () => {
  const v = verdictOf(short({}));
  assert.equal(v.code, "no-siblings");
  assert.notEqual(v.kind, "ok");
});

test("in a group on other dates only: membership unknown, amber", () => {
  const v = verdictOf(short({ grp: null }));
  assert.equal(v.code, "membership-unknown");
  assert.notEqual(v.kind, "ok");
});

test("never in a group: amber, not 'no substitute by law'", () => {
  assert.deepEqual(verdictOf(short({ grp: null, everGrouped: false })), { kind: "warn", code: "no-group" });
});

test("every other pack on the list: red, strict tier carried", () => {
  const sib = { aic: "1", short: true };
  assert.deepEqual(verdictOf(short({ siblings: [sib], strictDark: true })), { kind: "bad", code: "all-listed", strict: true });
  assert.deepEqual(verdictOf(short({ siblings: [sib], strictDark: false })), { kind: "bad", code: "all-listed", strict: false });
});

test("one other pack off the list: green", () => {
  const v = verdictOf(short({ siblings: [{ short: true }, { short: false }], availableSiblings: 1 }));
  assert.deepEqual(v, { kind: "ok", code: "some-off" });
});

test("no input without a known sibling is ever green while the pack is short", () => {
  for (const grp of [null, "G"]) for (const everGrouped of [true, false]) {
    assert.notEqual(verdictOf(short({ grp, everGrouped, siblings: [], availableSiblings: 0 })).kind, "ok");
  }
});

test("English glosses of AIFA reasons; soft reasons match the pipeline rule", () => {
  assert.equal(glossReason("Problemi produttivi: forniture discontinue"), "production problems; intermittent supply");
  assert.equal(glossReason("Cessata commercializzazione permanente"), "withdrawn for good");
  assert.equal(glossReason("Cessata commercializzazione temporanea"), "temporarily withdrawn");
  assert.ok(isSoft("Elevata richiesta: distribuzione contingentata"));
  assert.ok(isSoft("ridotta disponibilità"));
  assert.ok(!isSoft("Problemi produttivi"));
});
