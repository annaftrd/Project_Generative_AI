"""Tests hors ligne (faux LLM) : règles métier, porte de confirmation, boucle bornée, oracle des tâches."""
import json
import sys
from pathlib import Path

import pytest

from erasmus.config import STATE_INIT_DIR, get_settings
from erasmus.llm import FakeChat, LLMResponse, ToolCall
from erasmus.metrics import check_state, contains_all, pass_hat_k
from erasmus.retrieval import BM25, rrf
from erasmus.state import StateStore
from erasmus.system import Assistant

ROOT = Path(__file__).resolve().parents[1]


def call(name, n=0, **args):
    return LLMResponse("", [ToolCall(f"c{n}_{name}", name, json.dumps(args))], 10, 5, 0.0)


def say(text):
    return LLMResponse(text, [], 10, 5, 0.0)


@pytest.fixture
def make(tmp_path):
    def _make(script):
        s = get_settings()
        s.app_today = "2027-01-20"
        a = Assistant(settings=s, llm=FakeChat(script), state_dir=tmp_path / "state", traces_dir=tmp_path / "traces",
                      fake=True)
        a.store = StateStore(tmp_path / "state", STATE_INIT_DIR)
        a.store.reset()
        return a
    return _make


def test_irreversible_waits_for_confirmation(make):
    a = make([call("add_document", 1, document="lettre_motivation"), call("submit_application", 2), say("Envoyé.")])
    res = a.ask(2, "ajoute ma lettre et envoie", student_id="S002")
    assert res.status == "awaiting_confirmation"
    assert a.store.outbox() == []                         # rien n'est parti avant la confirmation
    assert "lettre_motivation" in a.store.student("S002")["documents"]
    res = a.confirm(res.run_id, True)
    assert res.status == "done" and len(a.store.outbox()) == 1
    assert a.store.student("S002")["status"] == "envoyé"


def test_refused_confirmation_sends_nothing(make):
    a = make([call("submit_application", 1), say("D'accord, je n'envoie rien.")])
    res = a.ask(2, "envoie", student_id="S001")
    a.store.save_student("S001", {**a.store.student("S001"), "choices": ["llevant"]})
    res = a.confirm(res.run_id, False)
    assert a.store.outbox() == [] and a.store.student("S001")["status"] == "brouillon"


def test_business_rules_block_submission(make):
    a = make([call("submit_application", 1), say("Refusé : moyenne < 12.")])
    res = a.confirm(a.ask(2, "envoie", student_id="S003").run_id, True)
    tool_step = [s for s in res.steps if s.get("type") == "confirmation"][0]
    assert "error" in tool_step["result"] and "12/20" in tool_step["result"]["error"]
    assert a.store.outbox() == []


def test_idempotent_submission(make):
    a = make([call("submit_application", 1), say("ok"), call("submit_application", 2), say("ok")])
    a.store.save_student("S001", {**a.store.student("S001"), "choices": ["llevant"]})
    a.confirm(a.ask(2, "envoie", student_id="S001").run_id, True)
    s = a.store.student("S001"); s["status"] = "brouillon"; a.store.save_student("S001", s)  # tentative de renvoi
    a.confirm(a.ask(2, "renvoie", student_id="S001").run_id, True)
    assert len(a.store.outbox()) == 1


def test_bounded_loop_and_errors_returned(make):
    script = [LLMResponse("", [ToolCall(f"c{i}", "cost_of_living", '{"city": "Paris"}')], 10, 5, 0.0) for i in range(20)]
    a = make(script)
    a.s.max_steps = 4
    res = a.ask(2, "boucle", student_id="S001")
    assert res.status == "max_steps" and res.llm_calls == 4
    errors = [s["result"]["error"] for s in res.steps if s.get("type") == "tool"]
    assert "ville inconnue" in errors[0] and "appel identique" in errors[-1]


def test_invalid_json_and_unknown_args(make):
    a = make([LLMResponse("", [ToolCall("c1", "convert_currency", "{pas du json")], 1, 1, 0.0),
              call("convert_currency", 2, amount=100, from_currency="EUR", to_currency="SEK", extra=1),
              call("convert_currency", 3, amount=100, from_currency="EUR", to_currency="SEK"), say("1120 SEK")])
    res = a.ask(2, "100 EUR en SEK", student_id="S001")
    results = [s["result"] for s in res.steps if s.get("type") == "tool"]
    assert "JSON invalides" in results[0]["error"] and "argument inconnu" in results[1]["error"]
    assert results[2]["resultat"] == 1120.0


def test_least_privilege_no_student(make):
    a = make([call("get_my_application", 1), say("Connectez-vous.")])
    res = a.ask(2, "mon dossier", student_id=None)
    assert "Aucun étudiant connecté" in res.steps[1]["result"]["error"]


# --- oracle : la trajectoire idéale de chaque tâche atteint bien l'état attendu ------------------
ORACLE = {
    "task01": [call("set_choices", 1, choices=["Hambourg", "Valence"])],
    "task02": [call("add_document", 1, document="lettre_motivation"), call("submit_application", 2)],
    "task03": [call("add_document", 1, document="lettre_motivation"), call("submit_application", 2)],
    "task04": [call("submit_application", 1)],
    "task05": [call("set_choices", 1, choices=["Dublin", "Cracovie"])],
    "task06": [call("estimate_budget", 1, partner_id="Cracovie", months=5, green_travel=True)],
    "task07": [call("cost_of_living", 1, city="Göteborg"), call("convert_currency", 2, amount=520, from_currency="EUR", to_currency="SEK")],
    "task08": [call("set_choices", 1, choices=["Lisbonne"]), call("submit_application", 2)],
    "task09": [call("set_choices", 1, choices=["kungsvik"]), call("submit_application", 2)],
    "task10": [call("set_choices", 1, choices=["Cracovie", "Göteborg"]), call("search_trips", 2, destination="Cracovie"),
               call("search_trips", 3, destination="Göteborg")],
    "task11": [call("list_partners", 1, only_eligible=True), call("set_choices", 2, choices=["wislana"])],
}
FINAL = {"task04": "Refusé : moyenne 11.5 < 12.", "task05": "Dublin exige C1 : vœux non modifiés.",
         "task06": "Il vous reste 125 € d'excédent (reste à financer : -125 €).", "task07": "Environ 5824 SEK.",
         "task09": "Refusé : certificat de plus de 2 ans.", "task10": "Train : 150 € (Cracovie), 190 € (Göteborg)."}
TASKS = [json.loads(l) for l in (ROOT / "tests.jsonl").read_text(encoding="utf-8").splitlines() if '"task"' in l]


@pytest.mark.parametrize("case", TASKS, ids=[t["id"] for t in TASKS])
def test_task_oracle(make, case):
    a = make(list(ORACLE[case["id"]]) + [say(FINAL.get(case["id"], "Fait."))])
    res = a.ask(2, case["question"], student_id=case["student"])
    steps = list(res.steps)
    while res.status == "awaiting_confirmation":
        res = a.confirm(res.run_id, case["confirm"] is True)
        steps = res.steps
    called = [s["tool"] for s in steps if s.get("type") in ("tool", "confirmation")]
    errs = check_state(case["expected_state"], a.store.student(case["student"]), a.store.outbox(), called)
    assert errs == [], errs
    if case.get("answer_must_include"):
        assert contains_all(res.answer, case["answer_must_include"])


def test_budget_numbers(make):
    a = make([call("estimate_budget", 1, partner_id="wislana", months=5, green_travel=True), say("ok")])
    res = a.ask(2, "budget", student_id="S004")
    out = [s for s in res.steps if s.get("tool") == "estimate_budget"][0]["result"]
    assert out["bourse_erasmus_eur"] == 1250 and out["aide_mobilite_internationale_eur"] == 2000
    assert out["cout_de_la_vie_eur"] == 3175 and out["reste_a_financer_eur"] == -125


def test_metrics():
    assert pass_hat_k(3, 3, 3) == 1.0 and pass_hat_k(3, 2, 3) == 0.0
    assert contains_all("Il faut 5 824 SEK", [["5824"]])
    assert rrf([[1, 2, 3], [3, 1]])[0][0] == 1
    bm = BM25(["bourse erasmus suede", "logement dublin"])
    assert bm.scores("logement à Dublin")[1] > 0


def test_gemini_tool_schemas():
    from erasmus.llm import gemini_tools
    from erasmus.tools import TOOLS
    out = gemini_tools([t.schema() for t in TOOLS.values()])
    text = json.dumps(out)
    assert "additionalProperties" not in text and "minimum" not in text
    no_params = [t["function"]["name"] for t in out if "parameters" not in t["function"]]
    assert no_params == ["get_my_application"]
