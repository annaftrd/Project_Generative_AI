# Assistant Erasmus+ : un assistant qui lit, agit et se mesure

Projet du mineur IA générative 2026 (parcours Texte), PARRILLA Jade et FAUTRAD Annabelle, ING5 Gr01.
Thème : **Préparer son Erasmus**. Extension : **RAG avancé**.

🎬 **Vidéo de démonstration** : [youtu.be/komHI84Z-a4](https://youtu.be/komHI84Z-a4)

L'assistant répond aux questions d'un étudiant de l'ESIN (école fictive) sur sa mobilité Erasmus+ et accomplit des tâches
sur son dossier de candidature : choisir ses vœux, estimer son budget, trouver un trajet, puis **envoyer le dossier au
service des relations internationales**, action irréversible qui attend la confirmation de l'utilisateur.

| Niveau | Ce qu'il fait | Où |
|---|---|---|
| 0 · LLM seul | prompt soigné, ni documents ni outils : la référence à battre | `system.py`, `prompts.py` |
| 1 · RAG | chunks par section, embeddings, recherche dense, citations `[S1]`, abstention (seuil + consigne) | `corpus.py`, `retrieval.py`, `system.py` |
| 2 · Agent | 10 outils en schéma JSON classés par effet, boucle ReAct bornée écrite à la main, confirmation, règles métier en code | `agent.py`, `tools.py`, `rules.py` |
| 3 · RAG avancé | l'agent du niveau 2 avec une recherche hybride dense + BM25 fusionnée par RRF, puis reranking LLM (HyDE en option) | `retrieval.py` |

## Installation

```bash
python -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
python -m pip install -r requirements.txt
cp .env.example .env               # puis renseigner une clé (voir ci-dessous)
```

Le fichier `.env` est dans `.gitignore` : **ne jamais commiter la clé**. Trois fournisseurs possibles :

| `LLM_PROVIDER` | Clé | Chat | Embeddings |
|---|---|---|---|
| `openai` | `OPENAI_API_KEY` (enseignant) | `gpt-6-luna` (seul modèle autorisé, imposé par `config.py`) | `text-embedding-3-small` |
| `gemini` | `GEMINI_API_KEY` (gratuite, aistudio.google.com) | `CHAT_MODEL` (`gemini-3.5-flash-lite` dans `.env.example`) | `gemini-embedding-001` |
| `mistral` | `MISTRAL_API_KEY` (pay-as-you-go) | `mistral-small-latest` | `mistral-embed` |

La clé OpenAI de l'enseignant ayant expiré, les résultats de `results/` ont été produits avec **Gemini** (offre gratuite,
chat `gemini-3.5-flash-lite`, embeddings `gemini-embedding-001`). `python scripts/list_models.py` liste les modèles
accessibles avec la clé. L'offre gratuite limite le débit : le code espace les appels (`LLM_MIN_INTERVAL`, 4,5 s dans
`.env.example`) et réessaie en cas d'erreur 429, donc l'évaluation complète prend de l'ordre d'une heure ou plus.
Embeddings sans API : `EMBEDDING_BACKEND=local` (installer `sentence-transformers`).

## Utilisation

```bash
streamlit run app.py                    # interface (choix du niveau, de l'étudiant, sources, coûts, trace, confirmation)
python eval.py                          # tableau des niveaux 0 à 3 -> results/summary.md
python eval.py --judge                  # + juge LLM (exactitude, fidélité), calibré ensuite par :
python scripts/calibrate_judge.py export   # 20 cas à annoter à la main, puis : ... score (accord, kappa de Cohen)
python eval.py --ablation retrieval     # dense / BM25 / hybride / + rerank / + HyDE (Recall@1, @5, MRR, coût)
python eval.py --ablation chunking      # taille des chunks, par section ou taille fixe
python -m pytest unit_tests             # 21 tests hors ligne (faux LLM) : règles, confirmation, boucle bornée, oracle des tâches
python eval.py --levels 2 && python eval.py --summary-only   # niveaux lancés séparément (quotas), puis tableau unique
python eval.py --levels 2 --resume       # reprend un niveau interrompu (quota épuisé) sans refaire les cas réussis
python eval.py --fake                   # vérifie toute la chaîne sans clé ni réseau (chiffres sans valeur)
streamlit run app.py -- --fake          # démo de l'interface sans clé
```

## Architecture

```mermaid
flowchart LR
    U[Étudiant] --> UI[Streamlit app.py]
    UI -->|niveau 0| L0[LLM seul]
    UI -->|niveau 1| RAG[RAG dense + citations]
    UI -->|niveaux 2-3| AG[Boucle agent bornée]
    AG -->|lecture| T1[search_docs · list_partners · get_my_application · convert_currency · cost_of_living · search_trips · estimate_budget]
    AG -->|écriture réversible| T2[set_choices · add_document]
    AG -->|irréversible| GATE{Confirmation utilisateur + règles métier}
    GATE --> T3[submit_application -> boîte d'envoi RI]
    T1 --> RET[Recherche : dense niv. 2 / hybride + RRF + rerank niv. 3]
    RAG --> RET
    RET --> IDX[(Index : 13 documents, ~90 chunks)]
    AG & RAG & L0 --> LLM["LLM de chat (Gemini, gpt-6-luna ou Mistral)"]
    UI --> TR[(traces/*.jsonl)]
```

## Données

- `data/corpus/` : 13 documents Markdown **créés par l'équipe** : règles générales Erasmus+ (synthèse du guide du programme),
  procédure, langues, crédits, aides, santé et FAQ de l'ESIN, et 6 fiches d'universités partenaires. L'école, les
  universités et leurs chiffres sont **fictifs** ; aucune donnée personnelle réelle.
- `data/tools/` : partenaires (structuré, cohérent avec les fiches), taux de change figés, coût de la vie, trajets.
- `data/state_init/students.json` : 6 dossiers d'étudiants fictifs. L'état vivant est copié dans `state/` (réinitialisable).

## Choix de conception

- **Découpage** : par section `##`, 900 caractères max, chevauchement 150, avec un en-tête « document › section » dans
  chaque chunk (sinon « le niveau B2 est exigé » ne dit pas pour quelle université). D'après `results/ablation_chunking.md`,
  à 300 caractères le Recall@5 tombe à 96 % ; de 600 à 1 500 il est de 100 % (MRR 0,96 à 0,98). À 900, presque aucune
  section n'est coupée (88 chunks, autant qu'à 1 500).
- **Embeddings** : `gemini-embedding-001` pour les résultats, `text-embedding-3-small` avec OpenAI (multilingues, peu
  coûteux). Alternative locale sans API : `EMBEDDING_BACKEND=local`.
- **Abstention** : double barrière. En code, un seuil écarte les passages hors sujet avant la génération : note du
  reranker au niveau 3 (`RERANK_MIN_SCORE`), similarité cosinus aux niveaux 1-2 (`DENSE_MIN_SCORE`). Dans le prompt,
  une phrase d'abstention est imposée si les passages ne répondent pas. Avec `gemini-embedding-001`, la meilleure similarité des
  questions sans réponse (jusqu'à 0,795) dépasse celle de certaines questions avec réponse (dès 0,726) : aucun seuil
  cosinus ne les sépare sans fausse abstention (`results/ablation_retrieval.md`). Le seuil dense est donc désactivé
  (0,0) et l'abstention des niveaux 1-2 repose sur le prompt, alors que le reranker du niveau 3 écarte 5 questions sans
  réponse sur 6 dès la recherche.
- **Citations** : `[S1]` au niveau 1, référence du chunk au niveau 2-3 ; seules les citations qui renvoient à un passage
  réellement récupéré sont gardées comme sources.
- **Agent** : boucle écrite sans framework (`agent.py`), 8 étapes et 30 000 tokens au plus, arguments validés contre le
  schéma JSON, erreurs d'outils renvoyées au modèle avec un message qui dit quoi faire, appels répétés détectés.
- **Contrôle des actions** : outils classés `lecture` / `ecriture_reversible` / `ecriture_irreversible`. L'envoi met la
  boucle en pause jusqu'au clic de l'utilisateur ; les règles (pièces, 1 à 3 vœux, moyenne, langue avec certificat de moins
  de 2 ans, période de candidature) sont vérifiées par `rules.py`, pas par le LLM ; clé d'idempotence contre les doubles
  envois ; l'agent n'agit que sur le dossier de l'étudiant connecté (aucun outil ne prend d'identifiant d'étudiant).
- **Composants écrits sans framework** : boucle de l'agent, validation des actions, BM25, RRF, reranker, métriques.

## Évaluation

`tests.jsonl` : 51 cas, dont 28 réponses dans les documents (sections attendues + éléments de réponse), 6 réponses
absentes, 6 demandes ambiguës ou hors sujet, 11 tâches en plusieurs étapes dont l'état final (vœux, pièces, statut, boîte
d'envoi) est vérifié par du code. Les tâches sont jouées 3 fois chacune (pass^3) sur un état neuf, à date figée
(20/01/2027). Quand l'agent demande une confirmation, l'utilisateur simulé répond selon le champ `confirm` du cas.

Métriques : Recall@5 et MRR (recherche), exactitude par règles (réponse), fidélité (le texte des sources citées contient
la réponse), taux d'abstention, succès des tâches, pass^3, tokens, appels LLM et latence par requête. Un juge LLM est
disponible (`--judge`, calibration par `scripts/calibrate_judge.py`) ; les chiffres de `results/summary.md` n'en
dépendent pas. Les résultats bruts de chaque cas (réponse, passages récupérés, sources, outils appelés, étapes des
tâches) sont dans `results/raw_level*.jsonl`. Les traces complètes sont écrites dans `traces/` (interface) et
`results/traces/` (évaluation), hors du dépôt.

## Arborescence

```
app.py  eval.py  tests.jsonl  requirements.txt  .env.example
src/erasmus/   config · llm · corpus · embeddings · retrieval · prompts · tools · rules · state · agent · system · metrics · judge · ui_theme
data/          corpus/ · tools/ · state_init/
assets/        logo, emblème et photos des destinations de l'interface
scripts/       build_tests.py · calibrate_judge.py · list_models.py
unit_tests/    tests hors ligne
docs/          plan du rapport, script de la vidéo
results/       produit par eval.py
```
