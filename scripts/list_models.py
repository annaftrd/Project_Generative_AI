"""Liste les modèles accessibles avec la clé du fournisseur configuré dans .env.

    python scripts/list_models.py
Copiez ensuite le nom du modèle de chat voulu dans .env (CHAT_MODEL=...).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from erasmus.config import get_settings  # noqa: E402
from erasmus.llm import make_client  # noqa: E402

s = get_settings()
client = make_client(s.provider)
names = sorted(m.id.removeprefix("models/") for m in client.models.list())
print(f"Fournisseur : {s.provider} · modèle de chat configuré : {s.chat_model}\n")
for n in names:
    mark = "  <- configuré" if n == s.chat_model else ""
    print(f"  {n}{mark}")
