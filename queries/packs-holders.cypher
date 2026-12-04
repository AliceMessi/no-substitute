// Group size and supplier count together, per group-year: are blackouts about fewer companies
// or simply about fewer interchangeable packs? (They are nearly the same variable: most
// two-pack groups have two holders.) Same counting as holder-gradient.cypher.
// Params: $country, $from, $to (years, inclusive).
UNWIND range($from, $to) AS y
WITH y, date({year: y, month: 1, day: 1}) AS y0, date({year: y, month: 12, day: 31}) AS y1
MATCH (g:Group {country: $country})<-[m:MEMBER_OF]-(p:Pack)-[:HELD_BY]->(h:Holder)
WHERE m.from <= y1 AND m.to >= y0
WITH y, y0, y1, g, count(DISTINCT p) AS packs, count(DISTINCT h) AS holders
WHERE packs >= 2
WITH g, CASE WHEN packs = 2 THEN '2' WHEN packs <= 4 THEN '3-4' ELSE '5+' END AS packBucket,
     CASE WHEN holders = 1 THEN '1' WHEN holders = 2 THEN '2' WHEN holders <= 4 THEN '3-4' ELSE '5+' END AS holderBucket,
     EXISTS { MATCH (g)-[:HAD_BLACKOUT]->(b:Blackout)
              WHERE b.composition <> 'all_permanent' AND b.first <= y1 AND b.last >= y0 } AS hit
RETURN packBucket, holderBucket, count(*) AS groupYears, sum(CASE WHEN hit THEN 1 ELSE 0 END) AS withBlackout
ORDER BY packBucket, holderBucket
