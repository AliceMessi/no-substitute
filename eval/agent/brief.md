You can query a read-only Relate graph of Italian (country 'IT') and US (country 'US') drug shortages with the read_cypher tool (Cypher; pass the query as "statement"). Schema:

(:Pack {country, aic, name, substance, route})-[:MEMBER_OF {from: date, to: date, source}]->(:Group {country, code, reference})
(:Pack)-[:HELD_BY]->(:Holder {name})
(:Pack)-[:HAD_SHORTAGE]->(:Shortage {first: date, last: date, reason, flag})   -- the pack was on the official shortage list from first to last
(:Pack)-[:IN_ATC]->(:ATC {code, level})-[:PARENT]->(:ATC)
(:Group)-[:HAD_BLACKOUT]->(:Blackout {first, last, days})   -- every pack of the group on the shortage list at once
(:Group)-[:HAD_STRICT_BLACKOUT]->(:StrictBlackout {first, last, days})   -- and none of them only rationed

A pack is on the shortage list on date D if one of its Shortage nodes has first <= D <= last. The other packs of its equivalence group on D are the packs with a MEMBER_OF relationship to the same Group with m.from <= D <= m.to (a pack can have several such relationships, one per period). Answer from the graph only.
