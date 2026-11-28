// Rungs 2-3: the same substance in other strengths/forms (same ATC level 5),
// then other substances of the same therapeutic class (ATC level 4), not short on $date,
// given by the same route (an injectable is not replaced by a tablet).
// Params: $country, $aic, $date.
MATCH (p:Pack {country: $country, aic: $aic})-[:IN_ATC]->(a5:ATC)-[:PARENT]->(a4:ATC)
CALL {
  WITH a4, p
  MATCH (a4)<-[:PARENT]-(other5:ATC)<-[:IN_ATC]-(alt:Pack {country: $country})
  WHERE alt <> p AND (p.route IS NULL OR alt.route = p.route)
    AND NOT EXISTS { MATCH (alt)-[:HAD_SHORTAGE]->(s:Shortage) WHERE s.first <= date($date) <= s.last }
  RETURN other5.code AS atc, count(DISTINCT alt) AS packs, collect(DISTINCT alt.substance)[0] AS substance,
         collect(DISTINCT alt.name)[0..3] AS examples
}
RETURN a5.code AS ownAtc, a4.code AS atcClass, p.route AS route, atc, substance, packs, examples, atc = a5.code AS sameSubstance
ORDER BY sameSubstance DESC, packs DESC
LIMIT 12
