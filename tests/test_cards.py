import csv, glob, json, os
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def test_cards_match_summary_csv():
    rows = list(csv.DictReader(open(os.path.join(ROOT, "cards", "seed_sweep_mbe-0.4.0", "summary.csv"))))
    cards = {}
    for p in glob.glob(os.path.join(ROOT, "cards", "mbe-0.4.0_*.json")):
        c = json.load(open(p))
        cards[c["model"]] = c
    assert len(cards) == 2
    by = {(c["model"], x["method"], x["target"]): x for c in cards.values() for x in c["results"]}
    assert len(by) == len(rows) == 20
    for r in rows:
        model = {"small": "Qwen/Qwen2.5-0.5B-Instruct", "medium": "Qwen/Qwen2.5-3B-Instruct"}[r["model"]]
        x = by[(model, r["method"], float(r["target"]))]
        for k in ("nominal", "achieved", "accuracy", "ci_low", "ci_high"):
            assert abs(x[k] - float(r[k])) < 6e-4
        assert x["n"] == int(r["n_samples"])
