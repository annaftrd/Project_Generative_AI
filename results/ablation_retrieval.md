| Recherche | Recall@1 | Recall@5 | MRR | Confiance sur cas absents | Tokens LLM / requête | Latence moy. |
|---|---|---|---|---|---|---|
| dense | 93 % | 100 % | 0.96 | 100 % | 0.00 | 4.38 s |
| bm25 | 82 % | 100 % | 0.90 | 100 % | 0.00 | 4.50 s |
| hybrid | 96 % | 100 % | 0.98 | 100 % | 0.00 | 4.50 s |
| hybrid_rerank | 100 % | 100 % | 1.00 | 17 % | 1615 | 9.65 s |
| hybrid_rerank + HyDE | 100 % | 100 % | 1.00 | 17 % | 1878 | 20.19 s |

Confiance sur cas absents : part des questions hors corpus pour lesquelles la recherche passe le seuil (plus bas = meilleure abstention).

Calibration du seuil dense (DENSE_MIN_SCORE, actuellement 0.0) : meilleure similarité cosinus, questions avec réponse : min 0.726 / moyenne 0.836 ; questions sans réponse : moyenne 0.770 / max 0.795. Un seuil entre le max des absentes et le min des questions avec réponse sépare les deux ; s'ils se chevauchent, choisir un seuil qui ne crée pas de fausse abstention.
