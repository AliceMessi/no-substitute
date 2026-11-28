// Every blackout episode (all interchangeable packs short at once), longest first.
// Market exits (every pack withdrawn for good) are left out. Params: $country.
MATCH (g:Group {country: $country})-[:HAD_BLACKOUT]->(b:Blackout)
WHERE b.composition <> 'all_permanent'
OPTIONAL MATCH (g)-[:IN_ATC]->(a:ATC)
RETURN g.code AS grp, g.substance AS substance, g.reference AS reference, a.code AS atc,
       toString(b.first) AS first, toString(b.last) AS last, b.days AS days, b.members AS members,
       b.holders AS holders, b.flagSi AS flagSi, b.flagNo AS flagNo, b.composition AS composition
ORDER BY days DESC
