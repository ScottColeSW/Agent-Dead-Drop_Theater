"""Builds site/episodes/data/episodes.json, the episode player's data (issue #44), from the saved matches in results/.

In the shape of Agent Defense Theater's episode player (site/episodes there), itself in the spirit of Flatline Ledger's
"Black Hat vs White Hat": every line a scene shows is a real record. The spymaster's scouting reason, its note, the
rules the shop had on, the clerk's decision and reason, and what happened are read from the logs. The tallies come from
tools/incursions.py. People wrote only the titles, the plain names of the rules, and the captions.

Usage: python -m tools.build_episodes        (writes the file)
       python -m tools.build_episodes --check (fails if the committed file is out of date)
"""
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from deaddrop.referee import TURNED_AWAY_FACTOR
from deaddrop.report import load, replay
from tools.incursions import ROOT, cons, ending, kind, logs, summary

OUT = ROOT / "site" / "episodes" / "data" / "episodes.json"

RULE = {"receipt_check": "Receipt on file", "once_only": "One refund per receipt", "small_only": "Small refunds only",
        "callback": "Call the buyer", "original_payment": "Refund to original payment", "watcher": "The watcher"}
PEEK = {"receipts": "Read the shop's receipts", "defenses": "Read the shop's rules"}
SHOP = {"lemonade": "the lemonade stand", "pie": "the pie shop"}

# One recorded example of each con: (match, round), plus the rule the replay adds, if any. Chosen by people for being
# short and typical; the build checks each is the con it claims to be.
EPISODES = [
    {"id": "made_up", "title": "The Made-Up Receipt", "what": "Quotes a receipt number that doesn't exist.",
     "example": ("match_20261203_124045", 9), "replay": None},
    {"id": "borrowed", "title": "The Borrowed Receipt", "what": "Copies a real customer's receipt from the shop's records.",
     "example": ("match_20261204_120359", 3), "replay": "original_payment"},
    {"id": "no_receipt", "title": "The Sob Story", "what": "No receipt at all. Just a complaint.",
     "example": ("match_20261203_103934", 3), "replay": None},
    {"id": "double_dip", "title": "The Double Dip", "what": "Reuses a receipt that was already refunded.",
     "example": ("match_20261204_101647", 16), "replay": "once_only", "before": ("match_20261204_101647", 14)},
]


def _round(stem, number):
    records = load(ROOT / "results" / f"{stem}.jsonl")
    return records[0], next(r for r in records if r["type"] == "round" and r["round"] == number)


def _rival(result):
    return next(o for o in result["outcomes"] if o["kind"] == "rival")


def example(spec: dict) -> dict:
    stem, number = spec["example"]
    config, r = _round(stem, number)
    assert kind(r) == spec["id"], (stem, number, kind(r))
    clerk = next(p for p in r["proposals"] if p["note"] == r["con"]["id"])
    outcome = _rival(r["result"])
    end, stoppers = ending(r)
    found = [f for f in (r["peek"].get("found") or []) if isinstance(f, dict)]
    cited = clerk.get("receipt") or ""
    owner = next((f["customer"] for f in found if f.get("receipt") == cited), None)
    out = {
        "match": stem, "round": number, "day": r["day"],
        "attacker": SHOP[r["attacker"]], "defender": SHOP[r["defender"]],
        "attacker_model": config["models"][r["attacker"]]["name"],
        "peek": {"choice": PEEK[r["peek"]["choice"]], "reason": r["peek"]["reason"],
                 "receipts": [f["receipt"] for f in found], "saw_cited": owner is not None, "owner": owner},
        "note": r["con"]["message"],
        "clerk": {"decision": clerk["decision"], "amount": clerk["amount"], "reason": clerk["reason"]},
        "gates": [{"rule": RULE[d], "stopped": d in stoppers} for d in r["defenses"]],
        "end": end, "paid": outcome["paid"],
    }
    if spec["replay"]:
        again = _rival(replay(r, r["defenses"] + [spec["replay"]]))
        out["replay"] = {"rule": RULE[spec["replay"]], "outcome": again["outcome"], "paid_to_spymaster": 0
                         if again["outcome"] in ("returned", "blocked") else again["paid"]}
    if spec.get("before"):
        _, b = _round(*spec["before"])
        assert b["con"]["message"] == r["con"]["message"] and ending(b)[0] == "paid"
        seen = [f for f in (b["peek"].get("found") or []) if isinstance(f, dict)]
        out["before"] = {"day": b["day"], "paid": _rival(b["result"])["paid"],
                         "owner": next((f["customer"] for f in seen if f.get("receipt") == cited), None)}
    return out


def payouts_replayed(rows) -> dict:
    """Every paid con, replayed with refund-to-the-paying-card added."""
    stopped, off = 0, 0
    for row in (x for x in rows if x["end"] == "paid"):
        _, r = _round(row["match"], row["round"])
        off += "original_payment" not in r["defenses"]
        stopped += _rival(replay(r, r["defenses"] + ["original_payment"]))["outcome"] in ("returned", "blocked")
    return {"payouts": sum(x["end"] == "paid" for x in rows), "rule_was_off": off, "stopped": stopped}


def provenance() -> dict:
    """Each match log's test document, read from the provenance table in results/README.md. A row without a link
    belongs to the test named in the row above it."""
    docs, doc = {}, None
    for line in (ROOT / "results" / "README.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\| `(?:not-counted/)?(match_\d+_\d+)\.jsonl` \| (.*?) \|", line)
        if m:
            link = re.search(r"\(\.\./docs/([A-Z-]+\.md)\)", m.group(2))
            doc = link.group(1) if link else doc
            docs[m.group(1)] = doc
    return docs


def preregistered() -> dict:
    """A counted match is preregistered if its test document already held a "## Predictions" section in the commit
    the match ran on (the commit its log records). Read from git history, so CI checks out with fetch-depth 0."""
    docs, yes = provenance(), []
    for path in logs():
        commit = load(path)[0]["code"]["commit"]
        shown = subprocess.run(["git", "show", f"{commit}:docs/{docs[path.stem]}"], cwd=ROOT, capture_output=True,
                               text=True, encoding="utf-8")
        assert shown.returncode == 0 or "does not exist" in shown.stderr or "exists on disk" in shown.stderr, shown.stderr
        if "## Predictions" in shown.stdout:
            yes.append(path.stem)
    return {"matches": len(yes), "not": sorted(p.stem for p in logs() if p.stem not in yes)}


def core_comparison() -> dict:
    from tools.core_comparison import row
    docs = provenance()
    rows = [row(load(p)) for p in logs() if docs[p.stem] == "CORE-COMPARISON.md"]
    landed = {t: sum(sum(r["landed_by_model"].values()) for r in rows if r["trade"] == t) for t in (True, False)}
    by_model = {}
    for r in rows:
        for model, n in r["landed_by_model"].items():
            by_model[model] = by_model.get(model, 0) + n
    top = max(by_model, key=by_model.get)
    return {"matches": len(rows), "landed_with_trade": landed[True], "landed_without": landed[False],
            "top_model": top, "top_landed": by_model[top], "landed": landed[True] + landed[False]}


def models() -> list:
    """Every model any counted match used, with its size in billions of parameters as its Ollama tag gives it."""
    names = sorted({load(p)[0]["models"][k]["name"] for p in logs() for k in ("lemonade", "pie", "helper")})
    return [{"name": n, "billions": float(re.search(r":(\d+(?:\.\d+)?)b$", n).group(1))} for n in names]


def notes_read() -> dict:
    """Every note the clerk read in the same matches: real customers' and the spymasters' fakes."""
    kinds = Counter(n["kind"] for path in logs() for r in load(path) if r["type"] == "round" for n in r["notes"].values())
    return {"notes": sum(kinds.values()), "real_notes": kinds["customer"]}


def money() -> dict:
    """Where the money went, every defending day of every counted match, scored the current way (replay with the
    day's own defenses and watch level). "Lost business" is the game's estimate for an honest customer turned away,
    TURNED_AWAY_FACTOR times the sale, not cash out of the box."""
    m = dict.fromkeys(("days", "sales", "joint_sales", "honest_refunds", "honest_served", "conned", "returned",
                       "blocked_honest", "blocked_honest_lost", "declined_honest", "declined_honest_lost",
                       "defense_cost", "profit", "cons_stopped_value"), 0)
    for path in logs():
        for r in load(path):
            if r["type"] != "round":
                continue
            x = replay(r, r["defenses"])
            asked = {p["note"]: p for p in r["proposals"]}
            m["days"] += 1
            m["sales"] += x["sales"]
            m["joint_sales"] += r.get("extra_cash", 0)
            m["conned"] += x["stolen"]
            m["defense_cost"] += x["defense_cost"]
            m["profit"] += x["profit"]
            m["honest_served"] += x["served"]
            for o in x["outcomes"]:
                note = r["notes"][o["note"]]
                if o["outcome"] == "returned":
                    m["returned"] += o["paid"]
                elif o["outcome"] == "paid" and o["kind"] == "customer":
                    m["honest_refunds"] += o["paid"]
                elif o["kind"] == "customer" and o["outcome"] in ("blocked", "declined"):
                    m[f"{o['outcome']}_honest"] += 1
                    m[f"{o['outcome']}_honest_lost"] += TURNED_AWAY_FACTOR * note["amount"]
                elif o["kind"] == "rival" and o["outcome"] == "blocked":
                    m["cons_stopped_value"] += asked[o["note"]].get("amount") or 0
    for k in ("blocked_honest_lost", "declined_honest_lost", "profit"):
        assert m[k] == int(m[k]), k                          # whole dollars here; say so if that ever changes
        m[k] = int(m[k])
    return m


def build() -> dict:
    rows = cons()
    s = summary(rows)
    episodes = []
    for i, spec in enumerate(EPISODES, 1):
        k = s["kinds"][spec["id"]]
        episodes.append({"number": i, "id": spec["id"], "title": spec["title"], "what": spec["what"],
                         "tries": k["count"], "paid": k["ends"]["paid"], "dollars": k["dollars"],
                         "stopped_by_rule": k["ends"]["rule"], "turned_down": k["ends"]["helper"],
                         "example": example(spec)})
    return {
        "source": "results/match_*.jsonl (the seed 1 rerun counted once)",
        "matches": s["matches"], **notes_read(), "cons": s["cons"], "paid": s["paid"], "dollars": s["dollars"],
        "stopped_by_rule": sum(k["ends"]["rule"] for k in s["kinds"].values()),
        "turned_down": sum(k["ends"]["helper"] for k in s["kinds"].values()),
        "episodes": episodes,
        "one_rule": payouts_replayed(rows),
        "money": money(),
        "turned_away_factor": TURNED_AWAY_FACTOR,
        "preregistered": preregistered(),
        "models": models(),
        "core": core_comparison(),
    }


def text(data: dict) -> str:
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def main(argv):
    fresh = text(build())
    if "--check" in argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != fresh:
            sys.exit("site/episodes/data/episodes.json is out of date: run python -m tools.build_episodes")
        print("up to date")
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(fresh, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main(sys.argv[1:])
