// Every blackout episode (every interchangeable pack on the shortage list at once), longest first.
// strictDays = the longest strict-tier stretch inside it (no pack even rationed), null if none.
// Market exits (every pack withdrawn for good) are left out. Params: $country.
MATCH (g:Group {country: $country})-[:HAD_BLACKOUT]->(b:Blackout)
WHERE b.composition <> 'all_permanent'
OPTIONAL MATCH (g)-[:IN_ATC]->(a:ATC)
OPTIONAL MATCH (g)-[:HAD_STRICT_BLACKOUT]->(sb:StrictBlackout) WHERE sb.first >= b.first AND sb.last <= b.last
WITH g, b, a, max(sb.days) AS strictDays
RETURN g.code AS grp, g.substance AS substance, g.reference AS reference, a.code AS atc,
       toString(b.first) AS first, toString(b.last) AS last, b.days AS days, b.members AS members,
       b.holders AS holders, b.flagSi AS flagSi, b.flagNo AS flagNo, b.composition AS composition, strictDays
ORDER BY days DESC, first, grp
