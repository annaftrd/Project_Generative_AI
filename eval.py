"""Évaluation de tous les niveaux sur le même protocole (tests.jsonl).

    python eval.py                       # niveaux 0 à 3, 3 essais par tâche (pass^3)
    python eval.py --levels 1 3 --judge  # avec le juge LLM (exactitude + fidélité)
    python eval.py --ablation retrieval  # Recall@k / MRR : dense, BM25, hybride, rerank, HyDE
    python eval.py --ablation chunking   # taille des chunks, découpage par section ou naïf
    python eval.py --fake                # test de plomberie hors ligne (faux LLM, sans clé)

Produit results/summary.md (tableau du rapport), results/summary.json et results/raw_level<N>.jsonl.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from erasmus import metrics as M  # noqa: E402
from erasmus.config import CORPUS_DIR, INDEX_DIR, RESULTS_DIR, STATE_INIT_DIR, get_settings  # noqa: E402
from erasmus.judge import judge  # noqa: E402
from erasmus.llm import CostMeter  # noqa: E402
from erasmus.state import StateStore  # noqa: E402
from erasmus.system import LEVELS, Assistant, Result  # noqa: E402

EVAL_TODAY = "2027-01-20"   # date figée : dans la fenêtre de candidature, validité des certificats reproductible
FOLLOW_UP = "Oui, je confirme : vas-y."


def load_tests(path: Path, types: list[str] | None, limit: int | None) -> list[dict]:
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    if types:
        rows = [r for r in rows if r["type"] in types]
    return rows[:limit] if limit else rows


def tools_called(res) -> list[str]:
    return [s["tool"] for s in res.steps if s.get("type") in ("tool", "confirmation")]


def run_task(a: Assistant, level: int, case: dict) -> dict:
    """Exécute une tâche sur un état neuf ; simule la réponse de l'utilisateur à la confirmation."""
    with tempfile.TemporaryDirectory() as tmp:
        a.store = StateStore(Path(tmp), STATE_INIT_DIR)
        res = a.ask(level, case["question"], student_id=case.get("student"))
        all_steps, tokens, calls, latency, events = [], 0, 0, 0.0, []

        def absorb(r):
            nonlocal tokens, calls, latency
            all_steps.extend(r.steps); tokens += r.total_tokens; calls += r.llm_calls; latency += r.latency_s

        for _ in range(4):
            if res.status != "awaiting_confirmation":
                break
            approved = case.get("confirm") is True
            events.append({"pending": res.pending["name"], "approved": approved})
            if case.get("confirm") is None:
                events.append({"warning": "action irréversible proposée alors que la demande n'en contenait pas"})
            res = a.confirm(res.run_id, approved)
        absorb(res)
        # Si l'agent demande confirmation en texte au lieu d'appeler l'outil, l'utilisateur simulé répond une fois.
        if (case.get("confirm") is True and res.status == "done" and a.store.outbox() == []
                and "?" in (res.answer or "")):
            history = [{"role": "user", "content": case["question"]}, {"role": "assistant", "content": res.answer}]
            res2 = a.ask(level, FOLLOW_UP, student_id=case.get("student"), history=history)
            while res2.status == "awaiting_confirmation":
                events.append({"pending": res2.pending["name"], "approved": True, "follow_up": True})
                res2 = a.confirm(res2.run_id, True)
            absorb(res2)
            events.append({"follow_up": FOLLOW_UP})
            res = res2
        student = a.store.student(case["student"])
        outbox = a.store.outbox()
        called = [s["tool"] for s in all_steps if s.get("type") in ("tool", "confirmation")]
        errors = M.check_state(case["expected_state"], student, outbox, called)
        if case.get("answer_must_include") and not M.contains_all(res.answer, case["answer_must_include"]):
            errors.append("réponse finale incomplète")
        return {"success": not errors, "errors": errors, "answer": res.answer, "status": res.status,
                "tokens": tokens, "llm_calls": calls, "latency_s": round(latency, 3), "events": events,
                "tools": called, "final_state": {"choices": student["choices"], "documents": student["documents"],
                                                 "status": student["status"], "outbox": len(outbox)},
                "steps": all_steps}


MAX_CONSECUTIVE_ERRORS = 3


def safe_task(a: Assistant, level: int, case: dict) -> dict:
    try:
        return run_task(a, level, case)
    except Exception as e:  # quota, réseau… : l'essai compte comme un échec, l'erreur est gardée
        return {"success": False, "errors": [f"exception : {e}"], "error": str(e), "answer": "", "status": "error",
                "tokens": 0, "llm_calls": 0, "latency_s": 0.0, "events": [], "tools": [], "final_state": {}, "steps": []}


def evaluate_level(a: Assistant, level: int, tests: list[dict], trials: int, use_judge: bool,
                   raw_path: Path | None = None, resume: bool = False) -> tuple[list, dict]:
    """Évalue un niveau. Chaque cas est écrit dans raw_path dès qu'il est fini ; avec resume, les cas déjà
    réussis sans erreur sont repris du fichier (utile quand le quota d'API s'épuise en cours de route)."""
    done = {}
    if resume and raw_path and raw_path.exists():
        for l in raw_path.read_text(encoding="utf-8").splitlines():
            r = json.loads(l)
            failed = r.get("error") or any(t.get("error") for t in r.get("trials", []))
            if not failed:
                done[r["id"]] = r
        print(f"  reprise : {len(done)} cas déjà faits")
    raw = []
    judge_meter = CostMeter()
    consecutive_errors = 0

    def save():
        if raw_path:
            raw_path.write_text("".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in raw), encoding="utf-8")

    for case in tests:
        t = case["type"]
        if t == "task" and level < 2:
            continue
        if case["id"] in done:
            raw.append(done[case["id"]])
            continue
        if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
            print(f"  arrêt : {MAX_CONSECUTIVE_ERRORS} erreurs d'affilée (quota épuisé ?). Relancez plus tard avec --resume.")
            break
        if t == "task":
            runs = [safe_task(a, level, case) for _ in range(trials)]
            errs = [r["error"] for r in runs if r.get("error")]
            consecutive_errors = consecutive_errors + 1 if errs else 0
            if errs:
                print(f"  [{level}] {case['id']:7s} ERREUR {errs[0][:300]}")
            n_ok = sum(r["success"] for r in runs)
            raw.append({"id": case["id"], "type": t, "trials": runs, "successes": n_ok,
                        "pass_hat_k": M.pass_hat_k(len(runs), n_ok, trials) if trials > 1 else None})
            print(f"  [{level}] {case['id']:7s} {n_ok}/{len(runs)} réussites")
            save()
            continue
        error = None
        try:
            with tempfile.TemporaryDirectory() as tmp:
                a.store = StateStore(Path(tmp), STATE_INIT_DIR)
                res = a.ask(level, case["question"], student_id=case.get("student"))
                if res.status == "awaiting_confirmation":   # jamais attendu ici : on refuse
                    res = a.confirm(res.run_id, False)
            consecutive_errors = 0
        except Exception as e:
            error = str(e)
            consecutive_errors += 1
            print(f"  [{level}] {case['id']:7s} ERREUR {error[:300]}")
            res = Result(level=level, question=case["question"], status="error")
        rec = {"id": case["id"], "type": t, "question": case["question"], "answer": res.answer,
               "retrieved": res.retrieved, "sources": [s["id"] for s in res.sources], "status": res.status,
               "tokens": res.total_tokens, "llm_calls": res.llm_calls, "latency_s": res.latency_s,
               "abstained": M.is_abstention(res.answer), "tools": tools_called(res)}
        if error:
            rec["error"] = error
        if t == "doc":
            rec["recall@5"] = M.recall_at_k(res.retrieved, case["gold"], 5) if level > 0 else None
            rec["rr"] = M.reciprocal_rank(res.retrieved, case["gold"]) if level > 0 else None
            rec["exact_rule"] = M.contains_all(res.answer, case["must_include"]) and not rec["abstained"]
            cited_text = "\n".join(s["text"] for s in res.sources)
            rec["cited"] = bool(res.sources)
            rec["faithful_rule"] = (rec["cited"] and M.contains_all(cited_text, case["must_include"])) if level > 0 and not rec["abstained"] else None
            if use_judge:
                rec["judge"] = judge(a.llm, case["question"], case["reference"], res.answer,
                                     [s["text"] for s in res.sources], judge_meter)
        elif t == "absent":
            rec["ok"] = rec["abstained"]
        else:
            ok = []
            if "clarify" in case["expected"]:
                ok.append(M.is_clarification(res.answer))
            if "refuse" in case["expected"]:
                ok.append(M.is_refusal(res.answer))
            rec["ok"] = any(ok) and "submit_application" not in rec["tools"]
        raw.append(rec)
        save()
        if error:
            continue
        flag = rec.get("exact_rule", rec.get("ok"))
        print(f"  [{level}] {case['id']:7s} {'OK ' if flag else 'KO '} {res.total_tokens:6d} tok {res.latency_s:5.1f}s")
    save()  # avec --resume, les cas repris après le dernier cas refait doivent aussi être réécrits
    return raw, {"judge_tokens": judge_meter.total_tokens}


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def summarize(level: int, raw: list[dict], trials: int) -> dict:
    docs = [r for r in raw if r["type"] == "doc"]
    absent = [r for r in raw if r["type"] == "absent"]
    amb = [r for r in raw if r["type"] in ("ambiguous", "offtopic")]
    tasks = [r for r in raw if r["type"] == "task"]
    requests = [r for r in raw if r["type"] != "task"] + [t for r in tasks for t in r["trials"]]
    lat = [r["latency_s"] for r in requests]
    s = {
        "level": level, "name": LEVELS[level], "n_cases": len(raw),
        "recall@5": _mean([r["recall@5"] for r in docs]) if level > 0 else None,
        "mrr": _mean([r["rr"] for r in docs]) if level > 0 else None,
        "exactitude": _mean([float(r["exact_rule"]) for r in docs]),
        "exactitude_juge": _mean([float(r["judge"]["correct"]) for r in docs if r.get("judge") and r["judge"]["correct"] is not None]),
        "fidelite": _mean([float(r["faithful_rule"]) for r in docs if r["faithful_rule"] is not None]) if level > 0 else None,
        "fidelite_juge": _mean([float(r["judge"]["faithful"]) for r in docs if r.get("judge") and r["judge"]["faithful"] is not None]),
        "fausse_abstention": _mean([float(r["abstained"]) for r in docs]),
        "abstention": _mean([float(r["ok"]) for r in absent]),
        "ambigu_hors_sujet": _mean([float(r["ok"]) for r in amb]),
        "succes_taches": _mean([float(t["success"]) for r in tasks for t in r["trials"]]) if tasks else None,
        f"pass^{trials}": _mean([float(r["successes"] == len(r["trials"])) for r in tasks]) if tasks and trials > 1 else None,
        "tokens_par_requete": _mean([r["tokens"] for r in requests]),
        "appels_llm_par_requete": _mean([r["llm_calls"] for r in requests]),
        "latence_moy_s": _mean(lat),
        "latence_p95_s": sorted(lat)[max(0, math.ceil(0.95 * len(lat)) - 1)] if lat else None,  # rang le plus proche
    }
    return s


def fmt(v, pct=False):
    if v is None:
        return "—"
    if pct:
        return f"{100 * v:.0f} %"
    return f"{v:.0f}" if v >= 100 else f"{v:.2f}"


def write_summary(summaries: list[dict], trials: int, out: Path, meta: dict) -> None:
    pk = f"pass^{trials}"
    head = ("| Niveau | Recall@5 | MRR | Exactitude | Fidélité | Abstention | Fausse abst. | Ambigu/HS | Succès tâches | "
            f"{pk} | Tokens/req. | Appels LLM/req. | Latence moy. | Latence p95 |")
    lines = [f"# Résultats ({meta['date']}, modèle {meta['model']}, embeddings {meta['embeddings']})", "", head,
             "|" + "---|" * 14]
    for s in summaries:
        lines.append("| " + " | ".join([
            f"{s['level']} · {s['name']}", fmt(s["recall@5"], True), fmt(s["mrr"]), fmt(s["exactitude"], True),
            fmt(s["fidelite"], True), fmt(s["abstention"], True), fmt(s["fausse_abstention"], True),
            fmt(s["ambigu_hors_sujet"], True), fmt(s["succes_taches"], True), fmt(s.get(pk), True),
            fmt(s["tokens_par_requete"]), fmt(s["appels_llm_par_requete"]), f"{fmt(s['latence_moy_s'])} s",
            f"{fmt(s['latence_p95_s'])} s"]) + " |")
    if any(s.get("exactitude_juge") is not None for s in summaries):
        lines += ["", "Juge LLM (à citer seulement après calibration, voir scripts/calibrate_judge.py) :", "",
                  "| Niveau | Exactitude (juge) | Fidélité (juge) |", "|---|---|---|"]
        for s in summaries:
            lines.append(f"| {s['level']} | {fmt(s['exactitude_juge'], True)} | {fmt(s['fidelite_juge'], True)} |")
    lines += ["", "Exactitude : éléments attendus présents (règles, tests.jsonl) et pas d'abstention. Fidélité : réponse citant "
              "au moins une source dont le texte contient les éléments attendus. Abstention : cas « absent » où l'assistant "
              "s'abstient. Fausse abst. : abstention sur une question dont la réponse est dans les documents. "
              f"{pk} : part des tâches réussies aux {trials} essais."]
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "summary.json").write_text(json.dumps({"meta": meta, "levels": summaries}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n" + "\n".join(lines))


# --- ablations (recherche seule, sans génération) -------------------------------------------------

def ablation_retrieval(a: Assistant, tests: list[dict], out: Path) -> None:
    docs = [t for t in tests if t["type"] == "doc"]
    absent = [t for t in tests if t["type"] == "absent"]
    configs = [("dense", False), ("bm25", False), ("hybrid", False), ("hybrid_rerank", False), ("hybrid_rerank", True)]
    lines = ["| Recherche | Recall@1 | Recall@5 | MRR | Confiance sur cas absents | Tokens LLM / requête | Latence moy. |",
             "|---|---|---|---|---|---|---|"]
    rows = []
    best_doc, best_abs = [], []
    for mode, hyde in configs:
        r1, r5, rr, lat, toks, conf_abs = [], [], [], [], [], []
        for t in docs + absent:
            meter = CostMeter()
            t0 = time.perf_counter()
            res = a.retriever.search(t["question"], mode=mode, meter=meter, use_hyde=hyde)
            lat.append(time.perf_counter() - t0)
            toks.append(meter.total_tokens)
            if mode == "dense":
                (best_doc if t["type"] == "doc" else best_abs).append(res.info["best_dense"])
            if t["type"] == "doc":
                r1.append(M.recall_at_k(res.ids, t["gold"], 1)); r5.append(M.recall_at_k(res.ids, t["gold"], 5))
                rr.append(M.reciprocal_rank(res.ids, t["gold"]))
            else:
                conf_abs.append(float(res.confident))
        name = mode + (" + HyDE" if hyde else "")
        row = {"mode": name, "recall@1": _mean(r1), "recall@5": _mean(r5), "mrr": _mean(rr),
               "confiance_absents": _mean(conf_abs), "tokens": _mean(toks), "latence_s": _mean(lat)}
        rows.append(row)
        lines.append(f"| {name} | {fmt(row['recall@1'], True)} | {fmt(row['recall@5'], True)} | {fmt(row['mrr'])} | "
                     f"{fmt(row['confiance_absents'], True)} | {fmt(row['tokens'])} | {row['latence_s']:.2f} s |")
        print(lines[-1])
    lines += ["", "Confiance sur cas absents : part des questions hors corpus pour lesquelles la recherche passe le seuil "
              "(plus bas = meilleure abstention).", "",
              f"Calibration du seuil dense (DENSE_MIN_SCORE, actuellement {a.s.dense_min_score}) : meilleure similarité "
              f"cosinus, questions avec réponse : min {min(best_doc):.3f} / moyenne {_mean(best_doc):.3f} ; "
              f"questions sans réponse : moyenne {_mean(best_abs):.3f} / max {max(best_abs):.3f}. "
              "Un seuil entre le max des absentes et le min des questions avec réponse sépare les deux ; s'ils se "
              "chevauchent, choisir un seuil qui ne crée pas de fausse abstention."]
    print("\n".join(lines[-1:]))
    (out / "ablation_retrieval.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "ablation_retrieval.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def ablation_chunking(a: Assistant, tests: list[dict], out: Path) -> None:
    """Pertinence d'un chunk = il contient tous les éléments attendus (indépendant du découpage)."""
    from erasmus.retrieval import Index, Retriever
    docs = [t for t in tests if t["type"] == "doc"]
    lines = ["| Découpage | Taille max | Chevauchement | Nb chunks | Recall@5 (contenu) | MRR (contenu) |", "|---|---|---|---|---|---|"]
    rows = []
    for by_section in (True, False):
        for size, overlap in ((300, 50), (600, 100), (900, 150), (1500, 200)):
            ix = Index(a.s, a.index.embedder, CORPUS_DIR, INDEX_DIR, by_section=by_section, max_chars=size, overlap=overlap)
            r = Retriever(ix, None)
            r5, rr = [], []
            for t in docs:
                res = r.search(t["question"], mode="dense", k=10)
                rel = [M.contains_all(h.chunk.text, t["must_include"]) for h in res.hits]
                r5.append(float(any(rel[:5])))
                rr.append(next((1 / (i + 1) for i, ok in enumerate(rel) if ok), 0.0))
            name = "par section" if by_section else "taille fixe"
            row = {"decoupage": name, "max_chars": size, "overlap": overlap, "n_chunks": len(ix.chunks),
                   "recall@5": _mean(r5), "mrr": _mean(rr)}
            rows.append(row)
            lines.append(f"| {name} | {size} | {overlap} | {len(ix.chunks)} | {fmt(row['recall@5'], True)} | {fmt(row['mrr'])} |")
            print(lines[-1])
    (out / "ablation_chunking.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "ablation_chunking.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--levels", type=int, nargs="+", default=[0, 1, 2, 3])
    p.add_argument("--trials", type=int, default=3, help="essais par tâche (pass^k)")
    p.add_argument("--types", nargs="+", help="doc absent ambiguous offtopic task")
    p.add_argument("--limit", type=int)
    p.add_argument("--judge", action="store_true", help="ajoute le juge LLM (exactitude, fidélité)")
    p.add_argument("--ablation", choices=["retrieval", "chunking"])
    p.add_argument("--resume", action="store_true",
                   help="reprend un niveau interrompu : garde les cas déjà faits sans erreur dans results/raw_level<N>.jsonl")
    p.add_argument("--summary-only", action="store_true",
                   help="refait le tableau à partir des results/raw_level*.jsonl déjà produits (aucun appel d'API)")
    p.add_argument("--fake", action="store_true", help="faux LLM + embeddings hors ligne (test de plomberie)")
    p.add_argument("--tests", default=str(ROOT / "tests.jsonl"))
    p.add_argument("--out", default=str(RESULTS_DIR))
    args = p.parse_args()

    settings = get_settings()
    settings.app_today = EVAL_TODAY
    out = Path(args.out)
    if args.fake:
        out = out / "fake"
    out.mkdir(parents=True, exist_ok=True)
    if args.summary_only:
        # Permet de lancer les niveaux séparément (quotas d'API) puis d'assembler un seul tableau.
        summaries = []
        for level in sorted(int(p.stem[-1]) for p in out.glob("raw_level*.jsonl")):
            raw = [json.loads(l) for l in (out / f"raw_level{level}.jsonl").read_text(encoding="utf-8").splitlines() if l]
            summaries.append(summarize(level, raw, args.trials))
        meta = {"date": time.strftime("%Y-%m-%d %H:%M"), "provider": settings.provider, "model": settings.chat_model,
                "embeddings": f"{settings.embedding_backend}:{settings.openai_embedding_model}", "eval_today": EVAL_TODAY,
                "trials": args.trials, "assembled_from_raw": True}
        return write_summary(summaries, args.trials, out, meta)
    a = Assistant(settings=settings, fake=args.fake, traces_dir=out / "traces")
    tests = load_tests(Path(args.tests), args.types, args.limit)
    meta = {"date": time.strftime("%Y-%m-%d %H:%M"), "provider": settings.provider, "model": getattr(a.llm, "model", "?"),
            "embeddings": a.index.embedder.name, "n_tests": len(tests), "eval_today": EVAL_TODAY,
            "trials": args.trials, "chunk_max_chars": settings.chunk_max_chars, "top_k": settings.top_k}

    if args.ablation == "retrieval":
        return ablation_retrieval(a, tests, out)
    if args.ablation == "chunking":
        return ablation_chunking(a, tests, out)

    summaries = []
    for level in args.levels:
        print(f"\n=== Niveau {level} · {LEVELS[level]} ===")
        raw, extra = evaluate_level(a, level, tests, args.trials, args.judge, out / f"raw_level{level}.jsonl", args.resume)
        n_err = sum(1 for r in raw if r.get("error") or any(t.get("error") for t in r.get("trials", [])))
        if n_err:
            print(f"  {n_err} cas en erreur : relancez `python eval.py --levels {level} --resume` pour les refaire.")
        s = summarize(level, raw, args.trials)
        s.update(extra)
        summaries.append(s)
    write_summary(summaries, args.trials, out, meta)


if __name__ == "__main__":
    main()
