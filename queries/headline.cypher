// The numbers in the first screen, computed from the graph. Params: $country.
MATCH (b:Blackout)<-[:HAD_BLACKOUT]-(g:Group {country: $country})
WHERE b.composition <> 'all_permanent'
WITH count(b) AS episodes, count(DISTINCT g) AS groups, sum(b.flagSi) AS flagSi, sum(b.flagNo) AS flagNo,
     max(b.days) AS longest, sum(CASE WHEN b.days >= 90 THEN 1 ELSE 0 END) AS over90
MATCH (s:Snapshot {country: $country})
RETURN episodes, groups, flagSi, flagNo, longest, over90, count(s) AS snapshots,
       toString(min(s.date)) AS since, toString(max(s.date)) AS until
