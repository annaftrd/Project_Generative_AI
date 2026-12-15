"""Calibration du juge LLM sur 20 cas annotés à la main (consigne 2.3).

1) python eval.py --levels 1 2 --judge
2) python scripts/calibrate_judge.py export      -> results/judge_calibration.csv (20 cas, colonnes humaines vides)
3) remplissez la colonne human_correct (1 ou 0) dans un tableur, sans regarder judge_correct
4) python scripts/calibrate_judge.py score       -> accord, kappa de Cohen, matrice de confusion
"""
import csv
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
CSV = RES / "judge_calibration.csv"


def export(n: int = 20, seed: int = 0) -> None:
    tests = {json.loads(l)["id"]: json.loads(l) for l in (ROOT / "tests.jsonl").read_text(encoding="utf-8").splitlines() if l}
    rows = []
    for path in sorted(RES.glob("raw_level*.jsonl")):
        for l in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(l)
            if r.get("type") == "doc" and r.get("judge"):
                rows.append({"level": path.stem[-1], "id": r["id"], "question": r["question"],
                             "reference": tests[r["id"]]["reference"], "answer": r["answer"],
                             "judge_correct": int(bool(r["judge"]["correct"])), "human_correct": ""})
    if len(rows) < n:
        sys.exit(f"seulement {len(rows)} réponses jugées : lancez d'abord eval.py --judge")
    random.Random(seed).shuffle(rows)
    with open(CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows[:n])
    print(f"{n} cas écrits dans {CSV}")


def score() -> None:
    rows = list(csv.DictReader(open(CSV, encoding="utf-8")))
    pairs = [(int(r["judge_correct"]), int(r["human_correct"])) for r in rows if r["human_correct"].strip()]
    n = len(pairs)
    agree = sum(j == h for j, h in pairs) / n
    pj, ph = sum(j for j, _ in pairs) / n, sum(h for _, h in pairs) / n
    pe = pj * ph + (1 - pj) * (1 - ph)
    kappa = (agree - pe) / (1 - pe) if pe < 1 else 1.0
    cm = {(a, b): sum(1 for j, h in pairs if (j, h) == (a, b)) for a in (0, 1) for b in (0, 1)}
    print(f"n = {n} · accord = {agree:.0%} · kappa de Cohen = {kappa:.2f}")
    print(f"juge 1 / humain 1 : {cm[(1, 1)]} · juge 1 / humain 0 : {cm[(1, 0)]} · "
          f"juge 0 / humain 1 : {cm[(0, 1)]} · juge 0 / humain 0 : {cm[(0, 0)]}")


if __name__ == "__main__":
    {"export": export, "score": score}[sys.argv[1] if len(sys.argv) > 1 else "export"]()
