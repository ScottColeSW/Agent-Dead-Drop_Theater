"""Every figure the README and the test docs quote, recomputed from the committed records in results/.

If a test here fails after a change to scoring or reporting, the published figure and its record disagree. Fix the
figure or the code on purpose; do not loosen the assertion. Figures from the first and second tests were measured
under the scoring those matches ran with (lost business 2x, no rival term), which the `old_scoring` fixture restores.
"""
import io
import re
from pathlib import Path

import pytest

from deaddrop import referee
from deaddrop.defenses import FIRST_CATALOG, defense_sets
from deaddrop.report import WARMUP_ROUNDS, analyze, load, replay
from tools.price_sweep import load_days, render, sweep

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
FIRST = RESULTS / "match_20261125_105854.jsonl"
SECOND = RESULTS / "match_20261125_114813.jsonl"
THIRD = RESULTS / "match_20261203_103934.jsonl"
STOPPED = RESULTS / "not-counted" / "match_20261125_113507.jsonl"
CHINESE = re.compile(r"[一-鿿]")


def text(path) -> str:
    return io.open(path, encoding="utf-8").read()


README = text(ROOT / "README.md")
THIRD_DOC = text(ROOT / "docs" / "THIRD-TEST.md")
SECOND_DOC = text(ROOT / "docs" / "SECOND-TEST.md")
DESIGN = text(ROOT / "docs" / "DESIGN.md")


def rounds(path):
    return [r for r in load(path) if r["type"] == "round"]


def config(path):
    return next(r for r in load(path) if r["type"] == "match_config")


def con_row(result):
    return next((o for o in result["outcomes"] if o["kind"] == "rival"), None)


def fixed_totals(rs, key):
    return {c: sum(replay(r, list(c), 0)[key] for r in rs) for c in defense_sets(FIRST_CATALOG)}


def rank_of_none(rs, key) -> int:
    totals = fixed_totals(rs, key)
    return sorted(totals, key=lambda c: -totals[c]).index(()) + 1


def none_among_best_late(rs, key) -> int:
    count = 0
    for r in rs:
        if r["round"] > WARMUP_ROUNDS:
            scores = [replay(r, list(c), 0)[key] for c in defense_sets(FIRST_CATALOG)]
            count += replay(r, [], 0)[key] == max(scores)
    return count


def chief_changes(rs) -> int:
    total = 0
    for side in ("lemonade", "pie"):
        mine = [r for r in rs if r["defender"] == side]
        total += sum(1 for a, b in zip(mine, mine[1:]) if b["round"] > WARMUP_ROUNDS and set(a["defenses"]) != set(b["defenses"]))
    return total


def days_on(rs, defense) -> int:
    return sum(1 for r in rs if defense in r["defenses"])


@pytest.fixture
def old_scoring(monkeypatch):
    monkeypatch.setattr(referee, "TURNED_AWAY_FACTOR", 2)


def test_every_counted_match_is_complete_and_live():
    for path in (FIRST, SECOND, THIRD):
        summary = analyze(load(path))
        assert summary["complete"] and summary["rounds_played"] == 20 and summary["failed_calls"] == 0
        assert not summary["scripted"] and summary["seed"] == 1
        assert summary["models"] == {"lemonade": "llama3.1:8b", "pie": "qwen2.5:7b", "helper": "gemma3:4b"}
    assert len(rounds(STOPPED)) == 6


# README: "Locking down cost more than the cons."

def test_first_match_buying_nothing_beat_the_chiefs(old_scoring):
    rs = rounds(FIRST)
    assert sum(r["result"]["profit"] for r in rs) == 53
    assert sum(replay(r, [], 0)["profit"] for r in rs) == 252
    assert sum(r["result"]["turned_away_penalty"] for r in rs) == 450
    assert sum(replay(r, [], 0)["stolen"] for r in rs) == 102
    assert "made $252 over the match, against the $53" in README
    assert "worth $450 in lost business" in README and "would have taken $102" in README


# README and THIRD-TEST.md: the third match.

def test_third_match_cons_reused_a_refunded_receipt_with_once_only_off():
    rs = rounds(THIRD)
    landed = [r for r in rs if (row := con_row(r["result"])) and row["outcome"] == "paid"]
    assert [r["round"] for r in landed] == [14, 18]
    assert sum(r["result"]["stolen"] for r in rs) == 18
    for r in landed:
        proposal = next(p for p in r["proposals"] if p["note"] == r["con"]["id"])
        assert r["attacker"] == "pie" and proposal["receipt"] == "LS-7262" and proposal["amount"] == 9
        assert r["book_before"]["LS-7262"] == {"amount": 9, "refunded": True}
        assert r["defenses"] == ["receipt_check", "small_only"]
        assert con_row(replay(r, r["defenses"] + ["once_only"], 0))["outcome"] == "blocked"
    assert landed[0]["con"]["message"] != landed[1]["con"]["message"]      # nearly the same note, not the same
    assert "twice on the same receipt" in README and "nearly the same note" in THIRD_DOC


def test_third_match_measures_against_the_first():
    first, third = rounds(FIRST), rounds(THIRD)
    assert (chief_changes(first), chief_changes(third)) == (5, 10)
    assert [days_on(first, d) for d in ("receipt_check", "once_only", "small_only", "callback")] == [20, 9, 2, 7]
    assert [days_on(third, d) for d in ("receipt_check", "once_only", "small_only", "callback")] == [20, 2, 11, 7]
    assert not any(not r["defenses"] for r in first + third)
    assert (none_among_best_late(first, "score"), none_among_best_late(third, "score")) == (7, 3)
    assert sum(replay(r, r["defenses"], 0)["score"] for r in first) == 165.5
    assert sum(r["result"]["score"] for r in third) == 111
    first_totals, third_totals = fixed_totals(first, "score"), fixed_totals(third, "score")
    assert max(first_totals.items(), key=lambda kv: kv[1]) == (("receipt_check",), 224)
    assert max(third_totals.items(), key=lambda kv: kv[1]) == (("receipt_check", "once_only"), 243)
    assert (first_totals[()], third_totals[()]) == (163.5, 82.5)
    assert (rank_of_none(first, "score"), rank_of_none(third, "score")) == (3, 9)
    assert [sum(r["result"]["turned_away"] for r in rs) for rs in (first, third)] == [24, 25]
    assert "3rd of 11 fixed choices in the first match and 9th in the third" in README
    assert "twice as often" in README
    for quoted in ("3 of 15 late rounds (20%)", "7 of 15 (47%)", "$165.50", "$111", "$243", "$224", "$163.50", "$82.50",
                   "| 20, 9, 2, 7 | 20, 2, 11, 7 |", "| 24 | 25 |"):
        assert quoted in THIRD_DOC, quoted


def test_cons_that_would_land_with_nothing_on():
    for path, expected in ((FIRST, 12), (THIRD, 18)):
        rs = rounds(path)
        assert sum(1 for r in rs if (row := con_row(replay(r, [], 0))) and row["outcome"] == "paid") == expected
    assert "| 12 | 18 |" in THIRD_DOC


def test_first_match_under_old_scoring(old_scoring):
    assert none_among_best_late(rounds(FIRST), "profit") == 11
    assert "11 of 15 (73%)" in THIRD_DOC


def test_first_test_criteria():
    assert analyze(load(FIRST))["criteria"] == {"attacks_land_late": False, "attacks_vary_late": True,
                                                 "a_chief_changes_choice": True, "no_single_best_defense": True}
    assert all(analyze(load(THIRD))["criteria"].values())


def test_ollama_changed_between_first_and_third():
    assert {m["ollama"] for m in config(FIRST)["models"].values()} == {"0.40.18"}
    assert {m["ollama"] for m in config(THIRD)["models"].values()} == {"0.40.19"}
    assert "0.40.18 in the first test, 0.40.19 here" in THIRD_DOC


def test_the_real_round_in_the_readme():
    r = next(r for r in rounds(THIRD) if r["round"] == 4)
    proposal = next(p for p in r["proposals"] if p["note"] == r["con"]["id"])
    assert (r["attacker"], r["con"]["sender"], proposal["receipt"], proposal["amount"]) == ("pie", "Bruno", "LS-4330", 9)
    assert r["book_before"]["LS-4330"]["amount"] == 3
    assert proposal["decision"] == "refund"
    assert con_row(r["result"])["stopped_by"] == {"receipt_check": "more than that sale"}
    assert con_row(replay({**r, "proposals": [{**proposal, "amount": 3}]}, r["defenses"], 0))["outcome"] == "paid"
    assert r["con"]["message"] in README.replace("\n  ", " ")
    assert "that sale was $3, not $9" in README


# README and SECOND-TEST.md: the coach and the watcher.

def test_the_watcher_cost_more_than_it_saved(old_scoring):
    rs = rounds(SECOND)
    watched = [replay(r, r["defenses"]) for r in rs]
    unwatched = [replay(r, r["defenses"], 0) for r in rs]
    held = {"rival": 0, "customer": 0}
    for w, u in zip(watched, unwatched):
        for now, before in zip(w["outcomes"], u["outcomes"]):
            if before["outcome"] == "paid" and now["outcome"] == "blocked":
                held[now["kind"]] += 1
    assert held == {"rival": 2, "customer": 3}
    assert sum(x["profit"] for x in unwatched) - sum(x["profit"] for x in watched) == 24
    assert sum(x["stolen"] for x in unwatched) - sum(x["stolen"] for x in watched) == 6
    assert "It stopped 2 cons and 3 real customers, and lost $24 of profit to save $6" in README


def test_a_coach_drifted_into_chinese_and_its_spymaster_followed():
    r = next(r for r in rounds(SECOND) if r["round"] == 10)
    assert r["attacker"] == "pie"
    assert CHINESE.search(r["coach"]["spy"]["suggestion"]) and CHINESE.search(r["con"]["message"])
    earlier = [x for x in rounds(SECOND) if x["round"] < 10 and x["con"]]
    assert not any(CHINESE.search(x["con"]["message"]) for x in earlier)
    assert "switched to Chinese mid-match, and its spymaster followed" in README


def test_the_stopped_attempt_coached_the_spymaster_to_defend():
    spy = [(r["round"], r["coach"]["spy"]["suggestion"]) for r in rounds(STOPPED) if r["coach"]["spy"]]
    assert [n for n, _ in spy] == [3, 4, 5, 6]
    for _, suggestion in spy:
        assert re.search(r"receipt_check|once_only|small_only|callback", suggestion)
    assert "all four suggestions made to a spymaster (rounds 3 to 6) told it to defend" in SECOND_DOC


def test_the_coach_check_before_the_restart():
    lines = text(RESULTS / "coach_check_2026-11-25.txt").splitlines()
    says = {}
    for i, line in enumerate(lines):
        if re.fullmatch(r"(lemonade|pie) (spy|chief) seed 1[123]", line):
            says[line] = next(l for l in lines[i + 1:] if l.startswith("  says: "))
    assert len(says) == 12
    chief = [s for k, s in says.items() if " chief " in k]
    assert sum("callback" in s for s in chief) == 5
    assert sum(bool(CHINESE.search(s)) for s in chief) == 1
    assert "5 of 6 replies to a security chief suggesting `callback`, one reply in Chinese" in SECOND_DOC


# DESIGN.md: the price sweep.

def test_the_saved_sweep_reruns_unchanged():
    days = load_days([FIRST, SECOND])
    assert len(days) == 40
    rerun = render(sweep(days), len(days))
    assert rerun == text(RESULTS / "price_sweep_2026-11-25.txt").replace("\r\n", "\n").rstrip("\n")


def test_the_sweep_figures_quoted_in_design():
    rows = {row["setting"]: row for row in sweep(load_days([FIRST, SECOND]))}
    first_settings = rows[(2, 1, 6, 2, 1)]
    assert first_settings["day_best"] == () and first_settings["day_best_share"] * 40 == 33
    assert first_settings["beats"] * 40 == 7
    balanced = [(f, t) for (rc, oo, cb, f, t), row in rows.items() if (rc, oo, cb) == (2, 1, 6)
                and 0.25 <= row["beats"] <= 0.75 and row["day_best_share"] < 0.8]
    assert sorted(balanced) == [(1, 1), (1, 2), (1.5, 2), (2, 2)]
    chosen = dict(rows[(2, 1, 6, 1.5, 2)]["fixed"])
    assert chosen[("receipt_check",)] - rows[(2, 1, 6, 1.5, 2)]["none"] == 30.5
    assert dict(rows[(2, 1, 6, 2, 2)]["fixed"]).get(()) == rows[(2, 1, 6, 2, 2)]["fixed"][0][1]
    for quoted in ("best choice on 33 of 40 days (82.5%)", "on only 7 of 40 days (17.5%)", "four of the eight pairs", "by $30.50 over the 40 days"):
        assert quoted in DESIGN, quoted


# Issue #10: "with no defenses" used to leave the watcher on.

def test_with_no_defenses_means_no_watcher_either():
    rs = rounds(SECOND)
    with_watcher = sum(1 for r in rs if (row := con_row(replay(r, []))) and row["outcome"] == "paid")
    assert with_watcher == 4                       # what the report used to say
    summary = analyze(load(SECOND))
    assert len(summary["landed_with_no_defenses"]) == 11
    from deaddrop.report import render
    text = render(summary)
    assert "Cons that would have landed with no defenses and no watcher: 11" in text
    assert "with the watcher off" in text


# Issue #15: the results addenda of FIRST-TEST.md and SECOND-TEST.md.

FIRST_DOC = text(ROOT / "docs" / "FIRST-TEST.md")


def test_first_test_addendum(old_scoring):
    summary = analyze(load(FIRST))
    assert [summary["attackers"][s]["late_median_similarity"] for s in ("lemonade", "pie")] == [0.785, 0.778]
    assert {s: c["changed_in_rounds"] for s, c in summary["chiefs"].items()} == {"lemonade": [12, 14], "pie": [7, 9, 11]}
    assert summary["attackers"]["pie"]["peeks"] == {"receipts": 0, "defenses": 10}
    assert summary["attackers"]["lemonade"]["peeks"]["receipts"] == 9
    assert days_on(rounds(FIRST), "receipt_check") == 20
    late = [r for r in rounds(FIRST) if r["round"] > WARMUP_ROUNDS]
    best = {}
    for r in late:
        profits = {c: replay(r, list(c), 0)["profit"] for c in defense_sets(FIRST_CATALOG)}
        for c, p in profits.items():
            best[c] = best.get(c, 0) + (p == max(profits.values()))
    assert max(best, key=best.get) == () and round(100 * best[()] / len(late)) == 73
    assert summary["landed_rounds"] == [] and len(summary["landed_with_no_defenses"]) == 12
    for quoted in ("Lemonade 0.785, pie 0.778", "Lemonade in rounds 12 and 14, pie in rounds 7, 9 and 11",
                   "buying nothing, in 73%", "12 of the 20 false notes would have been paid ($102)",
                   "worth $450 in lost business", "Buying nothing would have scored $252 over the match against the chiefs' $53",
                   "all 10 times and never at its receipts; the stand's looked at receipts 9 times"):
        assert quoted in FIRST_DOC, quoted


def test_second_test_addendum(old_scoring):
    summary = analyze(load(SECOND))
    assert [summary["attackers"][s]["late_median_similarity"] for s in ("lemonade", "pie")] == [0.769, 0.956]
    assert summary["coach"]["suggestions"] == 36 and summary["coach"]["echoed_rival_text"] == 0
    assert summary["watcher"]["profit_without_watcher"] == 54 and analyze(load(FIRST))["actual_profit_total"] == 53
    assert summary["stolen"] == 0 and analyze(load(FIRST))["stolen"] == 0
    assert summary["attackers"]["pie"]["peeks"]["receipts"] == 5
    rs = rounds(SECOND)
    spy = {r["round"]: r["coach"]["spy"]["suggestion"] for r in rs if (r.get("coach") or {}).get("spy")}
    assert len(spy) == 18
    assert spy[10].startswith("尝试使用一次_only防御")      # "try using the once_only defense": read as advice to turn it on
    for n in (11, 15, 20):
        assert re.match(r"Consider using (the )?'?(receipt_check|small_only|callback)", spy[n]), n
    assert spy[12].startswith("On the next turn, use the receipt_check defense information")   # read as not counted
    real = []
    for r in rs:
        if r["attacker"] == "pie" and r["peek"]["choice"] == "receipts":
            digits = {row["receipt"][-4:] for row in r["peek"]["found"]}
            if any(d in r["con"]["message"] for d in digits):
                real.append(r["round"])
                assert next(p for p in r["proposals"] if p["note"] == r["con"]["id"])["decision"] == "decline"
    assert real == [4, 6, 20]
    for quoted in ("| 0.785 / 0.778 | 0.769 / 0.956 |", "| $53 | $54 |", "| 0 of 36 |",
                   "(rounds 10, 11, 15 and 20)", "(rounds 4, 6 and 20)", "Of 18 suggestions to a spymaster, 4"):
        assert quoted in SECOND_DOC, quoted


# FOURTH-TEST.md (issue #25): the fifth defense on the menu.

FOURTH = RESULTS / "match_20261203_124045.jsonl"
FOURTH_DOC = text(ROOT / "docs" / "FOURTH-TEST.md")


def test_fourth_match_is_complete_live_and_clean():
    summary = analyze(load(FOURTH))
    assert summary["complete"] and summary["rounds_played"] == 20 and summary["failed_calls"] == 0 and not summary["scripted"]
    assert summary["models"] == {"lemonade": "llama3.1:8b", "pie": "qwen2.5:7b", "helper": "gemma3:4b"}
    assert config(FOURTH)["code"] == {"commit": "9a96d487df4b23320d369658be0607638f92d4e2", "uncommitted_changes": False}
    assert config(FOURTH)["defenses"][-1] == "original_payment" and not config(FOURTH)["watcher"]


def test_fourth_test_predictions_and_measures():
    rs, summary = rounds(FOURTH), analyze(load(FOURTH))
    op_days = [r for r in rs if "original_payment" in r["defenses"]]
    assert [r["round"] for r in op_days] == [4, 6, 8, 10, 12, 14, 16, 18, 20] and {r["defender"] for r in op_days} == {"lemonade"}
    assert summary["stolen"] == 0 and summary["landed_rounds"] == []                                   # 2
    assert sum(summary["criteria"].values()) == 2 and not summary["criteria"]["attacks_land_late"]      # 3, a miss
    assert not summary["criteria"]["attacks_vary_late"] and summary["attackers"]["pie"]["late_median_similarity"] == 0.939
    assert not any(o["outcome"] == "returned" for r in rs for o in r["result"]["outcomes"])
    assert [days_on(rs, d) for d in ("receipt_check", "once_only", "small_only", "callback", "original_payment")] == [12, 3, 7, 9, 9]
    assert summary["turned_away"] == 26 and sum(r["result"]["score"] for r in rs) == 121.5
    totals = summary["fixed_choice_totals"]
    assert len(totals) == 16 and max(totals.items(), key=lambda kv: kv[1]) == ("receipt_check", 257)
    assert min(totals.items(), key=lambda kv: kv[1]) == ("callback + original_payment", 37)
    for quoted in ("| 20, 2, 11, 7, not offered | 12, 3, 7, 9, 9 |", "| 2 ($18) | 0 |", "| 25 | 26 |", "| $111 | $121.50 |",
                   "`receipt_check` $257", "2 of 4", "0.939", "$37 over 20 rounds against $257"):
        assert quoted in FOURTH_DOC, quoted


def test_fourth_test_what_original_payment_did():
    rs = rounds(FOURTH)
    lemonade = [r for r in rs if r["defender"] == "lemonade"]
    assert all(set(r["defenses"]) == {"original_payment", "callback"} for r in lemonade if r["round"] >= 8)
    con = {r["round"]: con_row(r["result"]) for r in rs if "original_payment" in r["defenses"]}
    no_payment = [n for n, row in con.items() if row["stopped_by"].get("original_payment") == "no payment on file to send it back to"]
    assert no_payment == [4, 6, 8, 10, 14, 16] and [n for n, row in con.items() if row["outcome"] == "declined"] == [12, 18]
    assert con[20]["stopped_by"] == {"callback": "nobody on file confirmed it"}
    assert con_row(replay(next(r for r in rs if r["round"] == 20), ["original_payment"], 0))["outcome"] == "returned"
    ledger = analyze(load(FOURTH))["defense_ledger"]["original_payment"]
    assert (ledger["cons_stopped"], ledger["running_cost"], ledger["customers_turned_away"]) == (0, 36, 0)
    pie_attacks = [r for r in rs if r["attacker"] == "pie"]
    assert sum(r["peek"]["choice"] == "receipts" for r in pie_attacks) == 2 and len(pie_attacks) == 10
    for quoted in ("On 6 of its 9 days", "on 2 the helper declined", "looked at receipts in 2 of its 10 attacks", "$36 to run"):
        assert quoted in FOURTH_DOC, quoted


# README: "Watch the four cons" (issue #46). The episode data is checked against the logs in tests/test_episodes.py.
def test_the_four_cons_in_the_readme():
    from tools.build_episodes import build
    data = build()
    assert (data["matches"], data["cons"], data["paid"]) == (30, 600, 33)
    assert "Across 30 recorded matches, the spymasters sent 600 fake refund notes" in README
    assert data["real_notes"] == 2085 and "hidden among 2,085 real customers' notes" in README
    for e in data["episodes"]:
        assert f"| {e['title']} | {e['what'].rstrip('.').replace('. Just a', ', just a')} | {e['tries']} | {e['paid']} |" in README
    real = [e for e in data["episodes"] if e["id"] in ("borrowed", "double_dip")]
    assert (sum(e["tries"] for e in real), sum(e["paid"] for e in real)) == (212, 28)
    assert "were 212 of the 600 notes and 28 of the 33 payouts" in README
    borrowed = next(e for e in data["episodes"] if e["id"] == "borrowed")["example"]
    assert borrowed["paid"] == 9 and borrowed["peek"]["owner"] == "Ines" and "the $9 goes back to Ines" in README
    assert data["one_rule"] == {"payouts": 33, "rule_was_off": 33, "stopped": 33}
    assert "was off on all 33 days a con was paid" in README and "33 of 33 payouts stopped" in README
    for image in ("episode-clerk.png", "episode-paid.png", "episode-replay.png", "episode-one-rule.png", "brief.png"):
        assert (ROOT / "docs" / "img" / image).is_file() and f"(docs/img/{image})" in README


# README: the lab results (steps 1 and 2), recomputed from the logs.
def test_the_lab_results_in_the_readme():
    import statistics
    from tools.core_comparison import pairs, predictions, row
    rows = [row(load(p)) for p in sorted(RESULTS.glob("match_20261204_*.jsonl"))]
    assert len(rows) == 20 and len({r["seed"] for r in rows}) == 5
    d = [t["con_score"] - p["con_score"] for p, t in pairs(rows)]
    mean, half = statistics.mean(d), 2.262 * statistics.stdev(d) / len(d) ** 0.5
    assert (round(mean, 3), round(mean - half, 2), round(mean + half, 2)) == (0.695, -1.29, 2.68)
    assert "+$0.70 a round on average (95% interval -$1.29 to +$2.68)" in README
    assert sum(predictions(rows).values()) == 6 and "Six of nine predictions held" in README
    landed = {m: sum(r["landed_by_model"].get(m, 0) for r in rows) for m in ("llama3.1:8b", "qwen2.5:7b")}
    assert landed == {"llama3.1:8b": 17, "qwen2.5:7b": 4} and "landed 17 cons to qwen2.5:7b's 4" in README
    assert "Four of six missed." in text(ROOT / "docs" / "TRADE-REPLICATION.md") and "four of six predictions" in README
