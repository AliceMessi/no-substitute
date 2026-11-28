You can query a read-only Relate graph of Italian (country 'IT') and US (country 'US') drug shortages with the read_cypher tool (Cypher; pass the query as "statement"). Schema:

(:Pack {country, aic, name, substance, route})-[:MEMBER_OF {from: date, to: date}]->(:Group {country, code, reference})
(:Pack)-[:HELD_BY]->(:Holder {name})
(:Pack)-[:HAD_SHORTAGE]->(:Shortage {first: date, last: date, reason, flag})   -- the pack was on the official shortage list from first to last
(:Pack)-[:IN_ATC]->(:ATC {code, level})-[:PARENT]->(:ATC)
(:Group)-[:HAD_BLACKOUT]->(:Blackout {first, last, days})   -- every pack of the group short at once

A pack is short on date D if one of its Shortage nodes has first <= D <= last. Interchangeable packs are the other packs MEMBER_OF the same Group (membership valid on D when m.from <= D + 45 days and (m.to >= D or m.to is the newest list date). Answer from the graph only.
