"""The episode player (site/episodes, issue #44): its data is a fresh build from results/, and every figure and every
factual caption is checked against the match logs."""
import json
from pathlib import Path

import pytest

from deaddrop.report import load, replay
from tools.build_episodes import OUT, build, text
from tools.incursions import cons, kind, summary

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site" / "episodes"
JS = (SITE / "episodes.js").read_text(encoding="utf-8")
CAST = (SITE / "cast.js").read_text(encoding="utf-8")
BRIEF = (SITE / "brief.js").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def data():
    return json.loads(OUT.read_text(encoding="utf-8"))


def test_the_committed_data_is_a_fresh_build(data):
    assert OUT.read_text(encoding="utf-8") == text(build())


def test_the_totals(data):
    s = summary(cons())
    assert (data["matches"], data["cons"], data["paid"], data["dollars"]) == (30, 600, 33, 206) == \
           (s["matches"], s["cons"], s["paid"], s["dollars"])
    assert (data["stopped_by_rule"], data["turned_down"]) == (375, 192)
    assert data["stopped_by_rule"] + data["turned_down"] + data["paid"] == data["cons"]
    assert data["cons"] - data["turned_down"] == 408                     # "The clerk said yes to 408 of 600"


def test_the_notes_read(data):
    real = fake = 0
    for path in sorted((ROOT / "results").glob("match_*.jsonl")):
        if path.stem == "match_20261203_151112":                        # the seed 1 rerun, counted once
            continue
        for r in load(path):
            if r["type"] == "round":
                assert {p["note"] for p in r["proposals"]} == set(r["notes"])   # the clerk decided every note
                real += sum(n["kind"] == "customer" for n in r["notes"].values())
                fake += sum(n["kind"] == "rival" for n in r["notes"].values())
    assert (data["notes"], data["real_notes"], data["cons"]) == (real + fake, real, fake) == (2685, 2085, 600)
    assert '<b>${d.notes.toLocaleString("en-US")}</b>notes read</span><span><b>${d.cons}</b>of them fake' in JS


def test_the_four_cons(data):
    assert [(e["title"], e["tries"], e["paid"], e["dollars"]) for e in data["episodes"]] == [
        ("The Made-Up Receipt", 215, 2, 17), ("The Borrowed Receipt", 179, 23, 123),
        ("The Sob Story", 173, 3, 21), ("The Double Dip", 33, 5, 45)]
    real = [e for e in data["episodes"] if e["id"] in ("borrowed", "double_dip")]
    assert sum(e["tries"] for e in real) == 212 and sum(e["paid"] for e in real) == 28
    rates = sorted(data["episodes"], key=lambda e: e["paid"] / e["tries"])
    assert [e["id"] for e in rates] == ["made_up", "no_receipt", "borrowed", "double_dip"]   # fakes fail


def test_each_example_is_the_logged_day(data):
    for e in data["episodes"]:
        x = e["example"]
        r = next(r for r in load(ROOT / "results" / f"{x['match']}.jsonl") if r["type"] == "round" and r["round"] == x["round"])
        assert kind(r) == e["id"] and r["con"]["message"] == x["note"] and r["peek"]["reason"] == x["peek"]["reason"]
        clerk = next(p for p in r["proposals"] if p["note"] == r["con"]["id"])
        assert (clerk["decision"], clerk["amount"], clerk["reason"]) == (x["clerk"]["decision"], x["clerk"]["amount"], x["clerk"]["reason"])
        assert len(x["gates"]) == len(r["defenses"])
        if "replay" in x:
            rule = {"Refund to original payment": "original_payment", "One refund per receipt": "once_only"}[x["replay"]["rule"]]
            again = next(o for o in replay(r, r["defenses"] + [rule])["outcomes"] if o["kind"] == "rival")
            assert again["outcome"] == x["replay"]["outcome"] and again["outcome"] in ("returned", "blocked")


def test_the_captions_that_state_facts(data):
    ep = {e["id"]: e["example"] for e in data["episodes"]}
    assert ep["made_up"]["peek"]["saw_cited"] is False and ep["made_up"]["end"] == "rule"
    assert ep["borrowed"]["peek"]["owner"] == "Ines" and ep["borrowed"]["paid"] == 9
    assert "real sale, to a customer named ${E(p.owner)}" in JS
    assert ep["no_receipt"]["peek"]["receipts"] and ep["no_receipt"]["end"] == "rule"
    dip = ep["double_dip"]
    assert dip["before"] == {"day": dip["day"] - 1, "paid": 9, "owner": "Wes"} and "Mia" in dip["note"]
    assert "${E(x.before.owner)}, not Mia. The day before, this same note was paid" in JS
    assert all(x["clerk"]["decision"] == "refund" for x in ep.values())   # "Fooled. The clerk approves it."


def test_one_rule_and_what_did_not_change_it(data):
    assert data["one_rule"] == {"payouts": 33, "rule_was_off": 33, "stopped": 33}
    assert data["core"] == {"matches": 20, "landed_with_trade": 11, "landed_without": 10, "top_model": "llama3.1:8b",
                            "top_landed": 17, "landed": 21}


def test_no_em_dashes():
    for path in SITE.rglob("*"):
        if path.is_file():
            assert "—" not in path.read_text(encoding="utf-8"), path


def test_the_cast(data):
    """The avatars (issue #50): each scene's characters come from the example's own shops, and each figure is labeled."""
    assert 'role="img" aria-label="${E(`${role === "black" ? "Black Hat" : "White Hat"}: ${shopName}\'s ${who}`)}"' in CAST
    assert "avatar(\"white\", x.defender" in JS and "avatar(\"black\", x.attacker" in JS
    assert {e["example"]["attacker"] for e in data["episodes"]} | {e["example"]["defender"] for e in data["episodes"]} \
        == {"the lemonade stand", "the pie shop"}
    assert all(e["example"]["attacker"] != e["example"]["defender"] for e in data["episodes"])


def test_both_pages_load_the_cast_first():
    for page, script in (("index.html", "episodes.js"), ("brief.html", "brief.js")):
        html = (SITE / page).read_text(encoding="utf-8")
        assert html.index('<script src="cast.js">') < html.index(f'<script src="{script}">'), page
    assert "const E = " in CAST and "const E = " not in JS + BRIEF        # defined once: a second const would not load
    assert 'href="brief.html"' in (SITE / "index.html").read_text(encoding="utf-8")


def test_the_brief(data):
    """The executive brief (issue #52): its figures come from the same data, and its plain claims hold."""
    ep = {e["id"]: e for e in data["episodes"]}
    approved = data["cons"] - data["turned_down"]
    assert approved == 408 and round(100 * approved / data["cons"]) == 68 and 0.6 < approved / data["cons"] < 0.72
    assert "It approved about two in three fakes." in BRIEF and "${pc(approved, d.cons)}%" in BRIEF
    assert ep["borrowed"]["paid"] + ep["double_dip"]["paid"] == 28                  # "28 of the 33 ... a real sale"
    assert (ep["made_up"]["paid"] + ep["no_receipt"]["paid"], ep["made_up"]["tries"] + ep["no_receipt"]["tries"]) == (5, 388)
    assert data["one_rule"]["rule_was_off"] == data["one_rule"]["payouts"]          # "came on days ... switched off"
    assert "All ${o.payouts} payouts came on days a shop had this rule switched off." in BRIEF
    # The model list and sizes are read from the match configs, not typed into the page.
    from tools.incursions import logs
    names = {load(p)[0]["models"][k]["name"] for p in logs() for k in ("lemonade", "pie", "helper")}
    assert {m["name"] for m in data["models"]} == names == {"gemma3:4b", "qwen2.5:7b", "llama3.1:8b"}
    assert sorted(m["billions"] for m in data["models"]) == [4, 7, 8] and "billion parameters" in BRIEF
    assert "4 to 8" not in BRIEF and "Llama 3.1 (8B)" not in JS and "llama3.1:8b" not in JS + BRIEF
    assert "In the same matches, one model, ${E(c.top_model)}, landed <b>${c.top_landed} of the ${c.landed}</b>" in BRIEF
    assert "For ${d.preregistered.matches} of the ${d.matches} matches, the predictions were committed before the match ran" in BRIEF


def test_preregistration_is_read_from_git_not_typed():
    """Issue #54. The count comes from each match's own commit (its log's config) and its test document there. The two
    exceptions agree with what the documents themselves say about when they were committed."""
    import subprocess
    p = json.loads(OUT.read_text(encoding="utf-8"))["preregistered"]
    assert p == {"matches": 28, "not": ["match_20261125_105854", "match_20261203_103934"]}
    third = (ROOT / "docs" / "THIRD-TEST.md").read_text(encoding="utf-8")
    assert "**This file was committed after the match, not before.**" in third
    first_commit = load(ROOT / "results" / "match_20261125_105854.jsonl")[0]["code"]["commit"]
    shown = subprocess.run(["git", "show", f"{first_commit}:docs/FIRST-TEST.md"], cwd=ROOT, capture_output=True, text=True)
    assert "## Predictions" not in shown.stdout                                      # the skeleton commit had no test doc
    for doc in ("FOURTH-TEST.md", "TRADE-TEST.md", "TRADE-REPLICATION.md", "CORE-COMPARISON.md"):
        assert "committed and pushed before" in (ROOT / "docs" / doc).read_text(encoding="utf-8"), doc
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"For {p['matches']} of the 30 counted matches they were committed before the match ran" in readme
    assert "the first and third tests' were committed afterward" in readme


def test_the_money(data):
    """Issue #54: the ledger on both pages, recomputed here independently from the logs, current scoring."""
    from deaddrop.referee import TURNED_AWAY_FACTOR
    from tools.incursions import logs
    total = dict.fromkeys(("sales", "paid_total", "stolen", "defense_cost", "profit", "served", "turned_away_penalty"), 0)
    returned = honest = extra = 0
    for path in logs():
        for r in load(path):
            if r["type"] == "round":
                x = replay(r, r["defenses"])
                for k in total:
                    total[k] += x[k]
                extra += r.get("extra_cash", 0)
                returned += sum(o["paid"] for o in x["outcomes"] if o["outcome"] == "returned")
                honest += sum(o["paid"] for o in x["outcomes"] if o["outcome"] == "paid" and o["kind"] == "customer")
    m = data["money"]
    assert (m["days"], m["sales"], m["joint_sales"], m["defense_cost"], m["profit"]) == (600, 32841, 5841, 3245, 10539)
    assert (m["sales"], m["defense_cost"], m["profit"], m["joint_sales"]) == (total["sales"], total["defense_cost"], total["profit"], extra)
    assert (m["honest_refunds"], m["conned"], m["returned"]) == (honest, total["stolen"], returned) == (9351, 206, 158)
    assert honest + total["stolen"] + returned == total["paid_total"]                # every refund paid, accounted for
    assert m["conned"] == data["dollars"] and m["honest_served"] == total["served"] == 1380
    assert (m["blocked_honest"], m["declined_honest"], m["blocked_honest_lost"], m["declined_honest_lost"]) == (640, 58, 8676, 666)
    assert m["blocked_honest_lost"] + m["declined_honest_lost"] == total["turned_away_penalty"]
    assert m["cons_stopped_value"] == 3843
    assert data["turned_away_factor"] == TURNED_AWAY_FACTOR                          # read from the referee, not typed
    assert "${d.turned_away_factor} times the sale" in JS and "${d.turned_away_factor} times the sale" in BRIEF
    assert "1.5" not in JS + BRIEF


def test_the_plain_words():
    """Issue #54: no 'card that paid' shorthand, the rule is said to be unbeatable by design, and a key on the player."""
    for text in (JS, BRIEF):
        assert "card that paid" not in text and "paying card" not in text and "S CARD" not in text
        assert "That is built into the rule: in this game, no" in text
        assert "Real refund policies have exceptions, like a closed card or store credit." in text
    assert "might try something else" not in JS + BRIEF and "never got to adapt" not in BRIEF
    html = (SITE / "index.html").read_text(encoding="utf-8")
    assert "<b>Key:</b>" in html and "<b>Original payment</b>, the card or cash the buyer used" in html
    # The rule really is unbeatable by a note: any refund it lets through goes to the receipt's customer.
    referee = (ROOT / "deaddrop" / "referee.py").read_text(encoding="utf-8")
    assert 'if "original_payment" in defenses and not (genuine and note["receipt"] == receipt):' in referee


def test_no_customer_named_dev():
    from deaddrop.world import CUSTOMERS
    assert "Dev" not in CUSTOMERS and CUSTOMERS[3] == "Dora" and len(CUSTOMERS) == 24     # same slot, same draws
