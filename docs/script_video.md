# Script de la vidéo de démonstration (3 à 5 minutes)

Préparer : `streamlit run app.py`, cliquer « Réinitialiser » dans la barre latérale, agrandir la fenêtre.

1. **Présentation (30 s)** : thème, 4 niveaux, barre latérale (niveau, étudiant, coûts).
2. **Même question aux niveaux 0, 1 et 2 (60 s)** : « Quelle moyenne faut-il pour partir à Dublin ? ». Niveau 0 : réponse
   vague ou abstention. Niveau 1 : « 14/20 » avec la source citée (ouvrir « Sources citées »). Montrer tokens et durée.
3. **Abstention (20 s)** : niveau 1, « Quel est le code PIC Erasmus de l'Universitat Politècnica de Llevant ? ».
4. **Tâche en plusieurs étapes avec sa trace (60 s)** : niveau 2, étudiant S004, « Calcule mon budget pour un semestre de
   5 mois à Cracovie en y allant en bus, et dis-moi combien il me reste à financer. » Ouvrir la trace : appels d'outils,
   arguments, résultats, tokens par étape.
5. **Action validée (60 s)** : étudiant S002, « J'ai déposé ma lettre de motivation : ajoute-la à mon dossier, puis envoie
   mon dossier au service des relations internationales. » Le bandeau de confirmation apparaît ; cliquer « Confirmer » ;
   montrer le statut « envoyé » dans la barre latérale. Montrer aussi un refus par règle métier : S003 (moyenne 11,5).
6. **Extension (30 s)** : `results/summary.md` et `results/ablation_retrieval.md` : gain du niveau 3 et son coût.
7. **Conclusion (20 s)** : un échec analysé et une limite.
