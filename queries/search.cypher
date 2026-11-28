// Find packs by brand name or active substance (case-insensitive). Params: $country, $q.
MATCH (p:Pack {country: $country})
WHERE toLower(p.name) CONTAINS toLower($q) OR toLower(p.substance) CONTAINS toLower($q)
OPTIONAL MATCH (p)-[:MEMBER_OF]->(g:Group)
OPTIONAL MATCH (p)-[:HELD_BY]->(h:Holder)
WITH p, g, h, EXISTS { MATCH (p)-[:HAD_SHORTAGE]->() } AS everShort
RETURN p.aic AS aic, p.name AS name, p.substance AS substance, h.name AS holder, g.code AS grp, everShort
ORDER BY everShort DESC, g.code IS NULL, name
LIMIT 25
