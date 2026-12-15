# Résultats (2026-12-15 19:49, modèle gemini-3.5-flash-lite, embeddings gemini:gemini-embedding-001)

| Niveau | Recall@5 | MRR | Exactitude | Fidélité | Abstention | Fausse abst. | Ambigu/HS | Succès tâches | pass^3 | Tokens/req. | Appels LLM/req. | Latence moy. | Latence p95 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 · Agent outillé (RAG dense comme outil) | 100 % | 0.93 | 100 % | 100 % | 83 % | 0 % | 50 % | 100 % | 100 % | 4612 | 2.74 | 16.80 s | 29.20 s |

Exactitude : éléments attendus présents (règles, tests.jsonl) et pas d'abstention. Fidélité : réponse citant au moins une source dont le texte contient les éléments attendus. Abstention : cas « absent » où l'assistant s'abstient. Fausse abst. : abstention sur une question dont la réponse est dans les documents. pass^3 : part des tâches réussies aux 3 essais.
