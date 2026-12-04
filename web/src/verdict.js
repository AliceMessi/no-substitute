// Pure logic behind the "Check a medicine" verdict and the English glosses of AIFA's
// Italian reasons. No DOM here: tests/verdict.test.mjs runs it in Node.

// AIFA's reasons, in Italian on the official list. Each phrase found adds an English gloss.
const GLOSSARY = [
  [/problemi produttivi/i, "production problems"],
  [/elevata richiesta/i, "high demand"],
  [/cessata commercializzazione (definitiva|permanente)/i, "withdrawn for good"],
  [/cessata commercializzazione temporanea/i, "temporarily withdrawn"],
  [/cessata (produzione e )?commercializzazione(?! (definitiva|permanente|temporanea))/i, "withdrawn from the market"],
  [/sospensione (produzione e )?commercializzazione/i, "marketing suspended"],
  [/problemi regolatori/i, "regulatory problems"],
  [/(motivi|problemi) commerciali/i, "commercial reasons"],
  [/forniture discontinue/i, "intermittent supply"],
  [/contingentat/i, "rationed distribution"],
  [/ridotta disponibilit/i, "reduced availability"],
  [/canale retail/i, "retail pharmacies only"],
  [/canale ospedaliero/i, "hospitals only"],
  [/disponibili solo confezioni/i, "only some packs available"],
];

/** English gloss of an AIFA reason ("Problemi produttivi: forniture discontinue" -> "production problems; intermittent supply"). */
export function glossReason(text) {
  if (!text) return "";
  return GLOSSARY.filter(([re]) => re.test(text)).map(([, en]) => en).join("; ");
}

/** Some stock still announced: rationed, intermittent or reduced (the same rule as pipeline/it_rules.py SOFT_RE). */
export const isSoft = (reason) => /contingentat|discontinu|ridotta disp/i.test(reason || "");

/**
 * Verdict for one pack on one date, from a row of queries/substitutes.cypher.
 * kind: "ok" (green) | "warn" (amber) | "bad" (red). Green only when the pack is off the list,
 * or when at least one other pack of its group is known to be off the list that day.
 * code:
 *   not-short           the pack itself was not on the shortage list
 *   no-group            short, and never in an equivalence group in our data
 *   membership-unknown  short, in a group on other dates but not on a list in force that day
 *   no-siblings         short, in a group that day but no other pack is known in it that day
 *   all-listed          short, and every other pack of its group was on the list too (a blackout)
 *   some-off            short, and n of m other packs were off the list
 */
export function verdictOf(s) {
  if (!s.packShort) return { kind: "ok", code: "not-short" };
  if (!s.grp) return { kind: "warn", code: s.everGrouped ? "membership-unknown" : "no-group" };
  const sibs = s.siblings || [];
  if (sibs.length === 0) return { kind: "warn", code: "no-siblings" };
  if (s.availableSiblings === 0) return { kind: "bad", code: "all-listed", strict: !!s.strictDark };
  return { kind: "ok", code: "some-off" };
}
