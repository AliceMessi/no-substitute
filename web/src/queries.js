// The same Cypher files the CLI and tests use (queries/*.cypher).
import SUBSTITUTES from "../../queries/substitutes.cypher?raw";
import ALTERNATIVES from "../../queries/alternatives.cypher?raw";
import BLACKOUTS from "../../queries/blackouts.cypher?raw";
import HOLDER_GRADIENT from "../../queries/holder-gradient.cypher?raw";
import SEARCH from "../../queries/search.cypher?raw";
import GROUP_TIMELINE from "../../queries/group-timeline.cypher?raw";
import HEADLINE from "../../queries/headline.cypher?raw";

export { SUBSTITUTES, ALTERNATIVES, BLACKOUTS, HOLDER_GRADIENT, SEARCH, GROUP_TIMELINE, HEADLINE };
