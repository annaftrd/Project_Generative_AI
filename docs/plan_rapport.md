# Plan du rapport (4 pages maximum, PDF)

À remplir avec les chiffres de `results/summary.md`, `results/ablation_*.md` et les traces. Les passages entre crochets
sont à compléter ; ne pas citer un chiffre qui ne sort pas d'une exécution de `eval.py`.

## 1. Parcours et cas d'usage (≈ ½ page)
- Parcours Texte, thème « Préparer son Erasmus ». Utilisateur : étudiant ING4/ING5 de l'ESIN (école fictive).
- Ce que l'assistant doit faire : répondre sur les règles, les partenaires et les aides en citant ses sources ; agir sur le
  dossier (vœux, pièces, budget, trajets) ; envoyer le dossier au service RI après confirmation.
- Corpus créé par l'équipe (13 documents, ~90 chunks), outils sur données figées pour la reproductibilité.

## 2. Architecture (≈ ½ page)
- Reprendre le schéma du README. Expliquer les 4 niveaux et ce qui change de l'un à l'autre.
- Classement des outils par effet (tableau : 7 lecture, 2 écriture réversible, 1 irréversible) et règles métier en code.

## 3. Choix justifiés par des mesures (≈ 1 page)
- Découpage : tableau `ablation_chunking.md` → [taille et stratégie retenues, gain mesuré].
- Recherche : tableau `ablation_retrieval.md` → [Recall@5 et MRR dense vs BM25 vs hybride vs rerank ; coût en tokens].
- Seuil d'abstention : [valeur choisie, taux d'abstention correcte / fausse abstention].
- HyDE : [gardé ou non selon la mesure].

## 4. Tableau des niveaux 0 à 3 (≈ ½ page)
Copier `results/summary.md`. Commenter : ce que chaque niveau apporte, ce qu'il coûte (tokens, appels, latence), et
si l'extension se justifie face au niveau 2.

## 5. Analyse de 5 échecs (≈ 1 page)
Pour chacun : cas (id), niveau, ce qui s'est passé (extrait de trace), cause (recherche, génération, outil, règle,
confirmation), correction possible. Pistes à vérifier dans les traces :
- confusion d'entités entre universités (ex. langue de Dublin répondue avec la fiche de Valence) ;
- abstention à tort quand la réponse est éclatée sur deux sections ;
- l'agent qui demande la confirmation en texte au lieu d'appeler l'outil ;
- tâche à plusieurs vœux où un vœu inéligible bloque toute la liste (task05) ;
- question ambiguë traitée comme une question précise (amb01).

## 6. Limites et coût (≈ ½ page)
- Corpus fictif et petit ; données d'outils figées ; un seul modèle autorisé ; juge LLM du même modèle (biais).
- Coût par requête de chaque niveau ; facteur multiplicatif de l'agent par rapport au RAG.
- Variabilité des réponses (pass^3) et ce qu'elle implique pour une action réelle.
