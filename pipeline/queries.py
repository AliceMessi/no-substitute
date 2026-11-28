"""The Cypher the project answers with. Shared by the CLI, tests and the web export.

All dates are ISO strings passed as $date. A pack is "short" on a date when one
of its Shortage episodes covers it. Membership of an equivalence group is valid
on a date when the date falls between the first and last transparency list that
lists the pack (the newest list stays valid after its date).
"""

# Is there really a substitute for this pack on this date? Four rungs, nearest first.
SUBSTITUTES = """
MATCH (p:Pack {country: $country, aic: $aic})
OPTIONAL MATCH (p)-[m:MEMBER_OF]->(g:Group)
WHERE m.from <= date($date) + duration('P45D') AND (m.to >= date($date) OR m.to = $lastList)
WITH p, g
// rung 1: other packs of the same equivalence group (interchangeable by law)
OPTIONAL MATCH (g)<-[m2:MEMBER_OF]-(sib:Pack) WHERE sib <> p
  AND m2.from <= date($date) + duration('P45D') AND (m2.to >= date($date) OR m2.to = $lastList)
WITH p, g, sib,
     EXISTS { MATCH (sib)-[:HAD_SHORTAGE]->(s:Shortage) WHERE s.first <= date($date) <= s.last } AS sibShort
WITH p, g, collect(CASE WHEN sib IS NULL THEN null ELSE {aic: sib.aic, name: sib.name, short: sibShort} END) AS siblings
RETURN p.aic AS aic, p.name AS name, p.substance AS substance, g.code AS grp, g.reference AS reference,
       EXISTS { MATCH (p)-[:HAD_SHORTAGE]->(s:Shortage) WHERE s.first <= date($date) <= s.last } AS packShort,
       siblings,
       size([s IN siblings WHERE NOT s.short]) AS availableSiblings
"""

# Rung 2-3: same substance in other groups (strength/form), then same ATC level 4 (therapeutic alternatives).
ALTERNATIVES = """
MATCH (p:Pack {country: $country, aic: $aic})-[:IN_ATC]->(a5:ATC)-[:PARENT]->(a4:ATC)
CALL {
  WITH a4, p
  MATCH (a4)<-[:PARENT]-(other5:ATC)<-[:IN_ATC]-(alt:Pack)
  WHERE alt <> p AND NOT EXISTS { MATCH (alt)-[:HAD_SHORTAGE]->(s:Shortage) WHERE s.first <= date($date) <= s.last }
  RETURN other5.code AS atc, count(DISTINCT alt) AS packs, collect(DISTINCT alt.substance)[0] AS substance
}
RETURN a5.code AS ownAtc, a4.code AS class, atc, substance, packs,
       atc = a5.code AS sameSubstance
ORDER BY sameSubstance DESC, packs DESC
LIMIT 12
"""

# Every blackout episode, longest first.
BLACKOUTS = """
MATCH (g:Group {country: $country})-[:HAD_BLACKOUT]->(b:Blackout)
WHERE b.composition <> 'all_permanent'
OPTIONAL MATCH (g)-[:IN_ATC]->(a:ATC)
RETURN g.code AS grp, g.substance AS substance, g.reference AS reference, a.code AS atc,
       toString(b.first) AS first, toString(b.last) AS last, b.days AS days, b.members AS members,
       b.holders AS holders, b.flagSi AS flagSi, b.flagNo AS flagNo, b.composition AS composition
ORDER BY days DESC
"""

# Holder concentration vs blackout, from the graph itself (groups present in each year's lists).
HOLDER_GRADIENT = """
MATCH (g:Group {country: $country})<-[:MEMBER_OF]-(p:Pack)-[:HELD_BY]->(h:Holder)
WITH g, count(DISTINCT h) AS holders, count(DISTINCT p) AS packs
WHERE packs >= 2
WITH g, CASE WHEN holders = 2 THEN '2' WHEN holders <= 4 THEN '3-4' WHEN holders >= 5 THEN '5+' ELSE '1' END AS bucket
OPTIONAL MATCH (g)-[:HAD_BLACKOUT]->(b:Blackout) WHERE b.composition <> 'all_permanent'
WITH bucket, g, count(b) > 0 AS hit
RETURN bucket, count(g) AS groups, sum(CASE WHEN hit THEN 1 ELSE 0 END) AS withBlackout
ORDER BY bucket
"""
