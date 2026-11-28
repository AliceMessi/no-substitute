"""Agent eval: does a coding agent answer a pharmacist's question correctly
(a) with no data, (b) with the official AIFA row, (c) with the graph over MCP?

Usage: python -I eval/agent/run.py <questions.jsonl> <relate_exe> <store.rl> <out_dir> [--model haiku] [--limit N]

Runs Claude Code headless (`claude -p`) once per question and condition, in an
empty temp folder, with no built-in tools. Condition C adds Relate's MCP server
(`relate serve --mcp stdio --read-only`) and only its two tools. Writes one JSONL
per condition with the raw answer, parsed verdict, cost and turns, and a summary.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def ask(prompt, workdir, model, mcp_config=None, system=None):
    cmd = ["claude", "-p", prompt, "--model", model, "--output-format", "json", "--tools", ""]
    if mcp_config:
        cmd += ["--mcp-config", str(mcp_config), "--strict-mcp-config",
                "--allowedTools", "mcp__no-substitute__read_cypher,mcp__no-substitute__get_schema"]
    else:
        cmd += ["--strict-mcp-config"]
    if system:
        cmd += ["--append-system-prompt", system]
    r = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True, encoding="utf-8", timeout=600)
    try:
        j = json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"text": (r.stdout + r.stderr)[-500:], "cost": None, "turns": None, "error": True}
    return {"text": j.get("result", ""), "cost": j.get("total_cost_usd"), "turns": j.get("num_turns"), "error": j.get("is_error", False)}


def verdict(text):
    first = (text or "").strip().splitlines()[0].upper() if (text or "").strip() else ""
    for v in ("UNKNOWN", "YES", "NO"):
        if first.startswith(v) or first.strip("*# ").startswith(v):
            return v
    return "UNPARSED"


def main():
    qpath, exe, store, out = sys.argv[1], sys.argv[2], sys.argv[3], Path(sys.argv[4])
    model = sys.argv[sys.argv.index("--model") + 1] if "--model" in sys.argv else "haiku"
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
    out.mkdir(parents=True, exist_ok=True)
    items = [json.loads(l) for l in open(qpath, encoding="utf-8")][:limit]
    brief = (HERE / "brief.md").read_text(encoding="utf-8")
    work = Path(tempfile.mkdtemp(prefix="nosub-eval-"))
    mcp = work / "mcp.json"
    mcp.write_text(json.dumps({"mcpServers": {"no-substitute": {
        "command": str(Path(exe).resolve()), "args": ["serve", "-d", str(Path(store).resolve()), "--mcp", "stdio", "--read-only"],
        "env": {"DO_NOT_TRACK": "1"}}}}), encoding="utf-8")
    conditions = {
        "A_no_data": lambda q: ask(q["question"], work, model),
        "B_official_row": lambda q: ask(q["question"] + "\n\nThe only information you have is this official row:\n" + q["official_row"], work, model),
        "C_graph_mcp": lambda q: ask(q["question"], work, model, mcp_config=mcp, system=brief),
    }
    summary = {"model": model, "questions": len(items), "conditions": {}}
    for name, fn in conditions.items():
        rows, right, unknown, cost = [], 0, 0, 0.0
        for q in items:
            a = fn(q)
            v = verdict(a["text"])
            ok = v == q["truth"]
            right += ok
            unknown += v == "UNKNOWN"
            cost += a["cost"] or 0
            rows.append({"id": q["id"], "truth": q["truth"], "verdict": v, "correct": ok, "cost": a["cost"],
                         "turns": a["turns"], "answer": a["text"][:600]})
            print(f"{name} {q['id']} truth={q['truth']} got={v} {'ok' if ok else 'WRONG'}", flush=True)
        (out / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        no_items = [r for r in rows if r["truth"] == "NO"]
        summary["conditions"][name] = {
            "correct": right, "accuracy": round(right / len(rows), 3), "unknown": unknown,
            "correct_on_blackouts": sum(r["correct"] for r in no_items), "blackout_questions": len(no_items),
            "cost_usd": round(cost, 4),
        }
        print(name, summary["conditions"][name], flush=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
