// Find packs by brand name or active substance (case-insensitive). Params: $country, $q.
// grp = the group of the pack's most recent membership interval, if any.
MATCH (p:Pack {country: $country})
WHERE toLower(p.name) CONTAINS toLower($q) OR toLower(p.substance) CONTAINS toLower($q)
OPTIONAL MATCH (p)-[m:MEMBER_OF]->(g:Group)
WITH p, g ORDER BY m.to DESC
WITH p, collect(g.code)[0] AS grp
OPTIONAL MATCH (p)-[:HELD_BY]->(h:Holder)
WITH p, grp, h, EXISTS { MATCH (p)-[:HAD_SHORTAGE]->() } AS everShort
RETURN p.aic AS aic, p.name AS name, p.substance AS substance, h.name AS holder, grp, everShort
ORDER BY everShort DESC, grp IS NULL, name
LIMIT 25
