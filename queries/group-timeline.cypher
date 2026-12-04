// The shortage episodes of every pack in a group, for the timeline chart. Params: $country, $grp.
// A pack can have several MEMBER_OF intervals with the group: one row per pack.
MATCH (g:Group {country: $country, code: $grp})<-[:MEMBER_OF]-(p:Pack)
WITH DISTINCT g, p
OPTIONAL MATCH (p)-[:HELD_BY]->(h:Holder)
OPTIONAL MATCH (p)-[:HAD_SHORTAGE]->(s:Shortage)
WITH g, p, h, s ORDER BY s.first
WITH g, p, h, collect(CASE WHEN s IS NULL THEN null ELSE {first: toString(s.first), last: toString(s.last), reason: s.reason, flag: s.flag} END) AS episodes
WITH g, collect({aic: p.aic, name: p.name, holder: h.name, episodes: episodes}) AS packs
RETURN g.code AS grp, g.substance AS substance, g.reference AS reference, packs,
       [(g)-[:HAD_BLACKOUT]->(b:Blackout) | {first: toString(b.first), last: toString(b.last), days: b.days}] AS blackouts,
       [(g)-[:HAD_STRICT_BLACKOUT]->(b:StrictBlackout) | {first: toString(b.first), last: toString(b.last), days: b.days}] AS strict
