// Is any interchangeable pack off the shortage list on this date?
// Rung 1: the other packs of its equivalence group, read on the list in force that day:
// a membership counts on D only when m.from <= D <= m.to (no slack).
// strictDark: on D the group is also in a strict-tier blackout (none of its packs even rationed).
// Params: $country, $aic, $date (ISO).
MATCH (p:Pack {country: $country, aic: $aic})
OPTIONAL MATCH (p)-[m:MEMBER_OF]->(g:Group)
WHERE m.from <= date($date) <= m.to
WITH p, g, m.source AS memberSource
OPTIONAL MATCH (g)<-[m2:MEMBER_OF]-(sib:Pack) WHERE sib <> p AND m2.from <= date($date) <= m2.to
OPTIONAL MATCH (sib)-[:HELD_BY]->(h:Holder)
OPTIONAL MATCH (sib)-[:HAD_SHORTAGE]->(ss:Shortage) WHERE ss.first <= date($date) <= ss.last
WITH p, g, memberSource,
     collect(DISTINCT CASE WHEN sib IS NULL THEN null ELSE {aic: sib.aic, name: sib.name, holder: h.name, short: ss IS NOT NULL, reason: ss.reason} END) AS siblings
OPTIONAL MATCH (g)-[:HAD_STRICT_BLACKOUT]->(sb:StrictBlackout) WHERE sb.first <= date($date) <= sb.last
WITH p, g, memberSource, siblings, count(sb) > 0 AS strictDark
OPTIONAL MATCH (p)-[:HAD_SHORTAGE]->(s:Shortage) WHERE s.first <= date($date) <= s.last
OPTIONAL MATCH (p)-[:HELD_BY]->(ph:Holder)
RETURN p.aic AS aic, p.name AS name, p.substance AS substance, ph.name AS holder, g.code AS grp, g.reference AS reference,
       memberSource, EXISTS { MATCH (p)-[:MEMBER_OF]->(:Group) } AS everGrouped, strictDark,
       s IS NOT NULL AS packShort, s.reason AS reason, s.flag AS flag, s.importAdvice AS importAdvice,
       toString(s.first) AS shortSince, siblings,
       size([x IN siblings WHERE NOT x.short]) AS availableSiblings
