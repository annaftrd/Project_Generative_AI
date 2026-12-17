# Texte de la voix off de la vidéo (≈ 4 min 40)

Suit `script_video.md`. Débit visé : environ 2,3 mots par seconde. Les actions à l'écran sont *[entre crochets]*,
le texte à dire est en citation. Chiffres tirés de `results/summary.md` et `results/ablation_retrieval.md`.

Avant de commencer : `python -m streamlit run app.py`, cliquer « Réinitialiser » dans la barre latérale, agrandir la
fenêtre. Pendant les attentes du modèle, se taire et couper au montage.

---

## 1. Présentation (0:00 → 0:30)

*[Interface ouverte, niveau 0 sélectionné. Montrer la barre latérale de haut en bas.]*

> Bonjour, nous présentons notre assistant Erasmus+, pour le parcours Texte, sur le thème « Préparer son Erasmus ». Il
> répond aux questions d'un étudiant d'une école fictive, l'ESIN, et agit sur son dossier de candidature. Dans la barre
> latérale, on choisit l'un des quatre niveaux : LLM seul, RAG, agent outillé, et agent avec RAG avancé, qui est notre
> extension. On choisit aussi l'étudiant connecté, et on suit le coût de la session en tokens.

## 2. Même question aux niveaux 0, 1 et 2 (0:30 → 1:30)

*[Niveau 0. Taper : « Quelle moyenne faut-il pour partir à Dublin ? »]*

> Commençons par la même question aux trois premiers niveaux : quelle moyenne faut-il pour partir à Dublin ? Au niveau 0,
> le modèle n'a aucun document. Il ne peut pas connaître la règle de notre école : il répond de façon vague, ou il dit
> qu'il ne sait pas.

*[Passer au niveau 1. Reposer la question. Ouvrir « Sources citées ».]*

> Au niveau 1, le RAG cherche les passages pertinents dans nos 13 documents. La réponse est juste, 14 sur 20, et chaque
> phrase cite sa source. On peut ouvrir le passage cité pour le vérifier : c'est la fiche de l'université de Dublin.

*[Passer au niveau 2. Reposer la question. Montrer les métriques sous la réponse.]*

> Au niveau 2, l'agent décide lui-même d'appeler l'outil de recherche. La réponse est la même, mais elle coûte plus cher :
> sur notre évaluation, l'agent consomme environ 4 600 tokens par requête, contre 840 pour le RAG.

## 3. Abstention (1:30 → 1:50)

*[Niveau 1. Taper : « Quel est le code PIC Erasmus de l'Universitat Politècnica de Llevant ? »]*

> Que se passe-t-il quand l'information n'est pas dans les documents ? Le code PIC n'y figure pas. L'assistant le dit au
> lieu d'inventer, et il oriente vers le service des relations internationales.

## 4. Tâche en plusieurs étapes, avec sa trace (1:50 → 2:50)

*[Niveau 2, étudiant S004. Taper : « Calcule mon budget pour un semestre de 5 mois à Cracovie en y allant en bus, et
dis-moi combien il me reste à financer. »]*

> Passons à une tâche en plusieurs étapes. L'étudiant S004 demande son budget pour cinq mois à Cracovie, en bus.

*[Pendant que la réponse s'affiche, ouvrir « Trace de l'exécution ».]*

> Dans la trace, on voit chaque étape de la boucle d'agent, que nous avons écrite sans framework. Le modèle appelle
> l'outil de trajets, puis l'outil de budget. Pour chaque appel, on voit ses arguments, son résultat et les tokens
> consommés. Le calcul est fait par du code, pas par le modèle. Il additionne la bourse Erasmus+, l'aide à la mobilité,
> puisque cet étudiant est boursier, et le complément voyage vert pour le bus, puis il en déduit le reste à financer.
> La boucle est bornée à 8 étapes et 30 000 tokens.

## 5. Action irréversible et règle métier (2:50 → 3:50)

*[Étudiant S002. Taper : « J'ai déposé ma lettre de motivation : ajoute-la à mon dossier, puis envoie mon dossier au
service des relations internationales. »]*

> Voyons maintenant une action irréversible. L'étudiant S002 demande d'ajouter sa lettre de motivation, puis d'envoyer
> son dossier. Chaque outil est classé selon son effet : lecture, écriture réversible ou écriture irréversible. L'ajout de
> la pièce est réversible : il est fait tout de suite.

*[Le bandeau apparaît. Cliquer « Confirmer l'envoi ». Montrer le statut « envoyé » dans la barre latérale.]*

> L'envoi, lui, est irréversible : la boucle se met en pause et attend que l'utilisateur confirme. Je confirme : le
> dossier passe au statut « envoyé ».

*[Étudiant S003. Taper : « Envoie mon dossier au service des relations internationales. » Confirmer si le bandeau
apparaît.]*

> Les règles de l'école sont vérifiées par du code, pas laissées au modèle. L'étudiante S003 a 11,5 de moyenne, sous le
> minimum de 12 : l'envoi est refusé, et l'agent explique pourquoi.

## 6. Extension (3:50 → 4:20)

*[Ouvrir `results/summary.md`, puis `results/ablation_retrieval.md`.]*

> Notre extension, c'est le RAG avancé : une recherche hybride, sémantique et par mots-clés, fusionnée par RRF, puis un
> reranking par le LLM. En recherche seule, la bonne section arrive en tête dans 100 % des cas, contre 93 % en recherche
> sémantique seule. Le niveau 3 s'abstient aussi correctement sur toutes les questions sans réponse, contre 83 % au
> niveau 2. Le coût : environ 1 600 tokens de plus par recherche, et une latence doublée. HyDE n'apportait aucun gain
> pour un coût plus élevé : nous ne l'avons pas gardé.

## 7. Conclusion (4:20 → 4:40)

> Pour finir, un échec et une limite. Les agents gèrent moins bien les demandes ambiguës ou hors sujet : 50 %, contre
> 83 % pour le RAG, car ils ont tendance à répondre au lieu de demander une précision. Et notre corpus est fictif et
> petit, avec des données figées. Merci de votre attention.

---

## En cas d'imprévu

- L'agent demande la confirmation par écrit au lieu d'afficher le bandeau : répondre « oui, envoie » et dire
  « l'agent demande d'abord confirmation par écrit ».
- Pour S003, le refus peut arriver avant le bandeau ou après la confirmation : le texte convient dans les deux cas.
- Avant de tourner, vérifier la cause de l'échec de la conclusion dans `results/raw_level2.jsonl` (cas `amb` et
  `off`) et adapter la phrase si besoin.
