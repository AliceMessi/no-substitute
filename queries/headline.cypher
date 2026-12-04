// The numbers in the first screen, computed from the graph. Params: $country.
// Listed tier (Blackout): every interchangeable pack on the shortage list.
// Strict tier (StrictBlackout): and none of them only rationed or limited.
// Market exits (every pack withdrawn for good) are left out of both.
MATCH (b:Blackout)<-[:HAD_BLACKOUT]-(g:Group {country: $country})
WHERE b.composition <> 'all_permanent'
WITH count(b) AS episodes, count(DISTINCT g) AS groups, sum(b.flagSi) AS flagSi, sum(b.flagNo) AS flagNo,
     max(b.days) AS longest, sum(CASE WHEN b.days >= 90 THEN 1 ELSE 0 END) AS over90,
     sum(CASE WHEN b.holders >= 2 THEN 1 ELSE 0 END) AS multiHolder,
     count(DISTINCT CASE WHEN b.holders >= 2 THEN g END) AS multiHolderGroups,
     sum(CASE WHEN b.approxList THEN 0 ELSE 1 END) AS datedList,
     count(DISTINCT CASE WHEN b.approxList THEN null ELSE g END) AS datedListGroups
OPTIONAL MATCH (sb:StrictBlackout)<-[:HAD_STRICT_BLACKOUT]-(sg:Group {country: $country})
WHERE sb.composition <> 'all_permanent'
WITH episodes, groups, flagSi, flagNo, longest, over90, multiHolder, multiHolderGroups, datedList, datedListGroups,
     count(sb) AS strictEpisodes, count(DISTINCT sg) AS strictGroups, max(sb.days) AS strictLongest,
     sum(CASE WHEN sb.days >= 90 THEN 1 ELSE 0 END) AS strictOver90
MATCH (s:Snapshot {country: $country})
RETURN episodes, groups, flagSi, flagNo, longest, over90, multiHolder, multiHolderGroups, datedList, datedListGroups,
       strictEpisodes, strictGroups, strictLongest, strictOver90,
       count(s) AS snapshots, toString(min(s.date)) AS since, toString(max(s.date)) AS until
