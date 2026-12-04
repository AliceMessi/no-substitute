"""The project's Cypher, read from queries/*.cypher (the single source of truth
shared with the browser app, which imports the same files)."""
from pathlib import Path

_DIR = Path(__file__).resolve().parent.parent / "queries"


def load(name: str) -> str:
    return (_DIR / f"{name}.cypher").read_text(encoding="utf-8")


SUBSTITUTES = load("substitutes")
ALTERNATIVES = load("alternatives")
BLACKOUTS = load("blackouts")
HOLDER_GRADIENT = load("holder-gradient")
SEARCH = load("search")
GROUP_TIMELINE = load("group-timeline")
HEADLINE = load("headline")
PACKS_HOLDERS = load("packs-holders")
