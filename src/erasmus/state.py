"""État du « monde » de l'agent : dossiers étudiants (JSON) et boîte d'envoi du service RI (JSONL)."""
from __future__ import annotations

import json
import shutil
from pathlib import Path


class StateStore:
    def __init__(self, state_dir: Path, init_dir: Path):
        self.dir = Path(state_dir)
        self.init_dir = Path(init_dir)
        if not (self.dir / "students.json").exists():
            self.reset()

    def reset(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        shutil.copy(self.init_dir / "students.json", self.dir / "students.json")
        (self.dir / "outbox.jsonl").write_text("", encoding="utf-8")

    def students(self) -> dict:
        return json.loads((self.dir / "students.json").read_text(encoding="utf-8"))

    def student(self, sid: str) -> dict:
        data = self.students()
        if sid not in data or sid.startswith("_"):
            raise KeyError(sid)
        return data[sid]

    def save_student(self, sid: str, record: dict) -> None:
        data = self.students()
        data[sid] = record
        (self.dir / "students.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def outbox(self) -> list[dict]:
        path = self.dir / "outbox.jsonl"
        if not path.exists():
            return []
        return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]

    def send(self, message: dict) -> None:
        with open(self.dir / "outbox.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(message, ensure_ascii=False) + "\n")
