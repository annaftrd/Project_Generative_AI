# Résultats (2026-12-16 19:56, modèle gemini-3.5-flash-lite, embeddings gemini:gemini-embedding-001)

| Niveau | Recall@5 | MRR | Exactitude | Fidélité | Abstention | Fausse abst. | Ambigu/HS | Succès tâches | pass^3 | Tokens/req. | Appels LLM/req. | Latence moy. | Latence p95 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 · LLM seul | — | — | 7 % | — | 83 % | 93 % | 50 % | — | — | 302 | 1.00 | 5.22 s | 9.76 s |
| 1 · RAG (recherche dense + citations + abstention) | 100 % | 0.96 | 100 % | 100 % | 83 % | 0 % | 83 % | — | — | 840 | 1.00 | 10.36 s | 17.13 s |
| 2 · Agent outillé (RAG dense comme outil) | 100 % | 0.93 | 100 % | 100 % | 83 % | 0 % | 50 % | 100 % | 100 % | 4612 | 2.74 | 16.80 s | 29.29 s |
| 3 · Agent + RAG avancé (hybride BM25/dense, RRF, reranking LLM) | 100 % | 0.98 | 100 % | 100 % | 100 % | 0 % | 50 % | 100 % | 100 % | 5677 | 3.37 | 21.62 s | 47.17 s |

Exactitude : éléments attendus présents (règles, tests.jsonl) et pas d'abstention. Fidélité : réponse citant au moins une source dont le texte contient les éléments attendus. Abstention : cas « absent » où l'assistant s'abstient. Fausse abst. : abstention sur une question dont la réponse est dans les documents. pass^3 : part des tâches réussies aux 3 essais.
