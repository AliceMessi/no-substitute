// Is there really a substitute for this pack on this date?
// Rung 1: the other packs of its equivalence group (interchangeable by law).
// Params: $country, $aic, $date (ISO), $lastList (date of the newest equivalence list).
MATCH (p:Pack {country: $country, aic: $aic})
OPTIONAL MATCH (p)-[m:MEMBER_OF]->(g:Group)
WHERE m.from <= date($date) + duration('P45D') AND (m.to >= date($date) OR m.to = date($lastList))
WITH p, g
OPTIONAL MATCH (g)<-[m2:MEMBER_OF]-(sib:Pack) WHERE sib <> p
  AND m2.from <= date($date) + duration('P45D') AND (m2.to >= date($date) OR m2.to = date($lastList))
OPTIONAL MATCH (sib)-[:HELD_BY]->(h:Holder)
WITH p, g, sib, h,
     EXISTS { MATCH (sib)-[:HAD_SHORTAGE]->(s:Shortage) WHERE s.first <= date($date) <= s.last } AS sibShort
WITH p, g, collect(CASE WHEN sib IS NULL THEN null ELSE {aic: sib.aic, name: sib.name, holder: h.name, short: sibShort} END) AS siblings
OPTIONAL MATCH (p)-[:HAD_SHORTAGE]->(s:Shortage) WHERE s.first <= date($date) <= s.last
OPTIONAL MATCH (p)-[:HELD_BY]->(ph:Holder)
RETURN p.aic AS aic, p.name AS name, p.substance AS substance, ph.name AS holder, g.code AS grp, g.reference AS reference,
       s IS NOT NULL AS packShort, s.reason AS reason, s.flag AS flag, s.importAdvice AS importAdvice,
       toString(s.first) AS shortSince, siblings,
       size([x IN siblings WHERE NOT x.short]) AS availableSiblings
