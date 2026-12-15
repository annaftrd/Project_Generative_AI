"""Génère tests.jsonl (jeu de test commun aux 4 niveaux). Relancer après toute modification."""
import json
from pathlib import Path

R = "erasmus_regles_generales"; CAL = "esin_calendrier_candidature"; LANG = "esin_exigences_langue"
CRED = "esin_reconnaissance_credits"; AIDE = "esin_aides_financieres"; SANTE = "esin_assurance_sante_logement"
FAQ = "faq_mobilite"; LLE = "partenaire_llevant_valence"; NOR = "partenaire_nordhafen_hambourg"
KUN = "partenaire_kungsvik_goteborg"; WIS = "partenaire_wislana_cracovie"; ATL = "partenaire_atlantico_lisbonne"
LIF = "partenaire_liffey_dublin"

doc = [
    ("Combien de places l'accord avec l'université partenaire de Dublin offre-t-il chaque année ?", [f"{LIF}#places-et-public"], [["1 seule", "une seule", "1 place", "une place", "une unique"]], "Une seule place par an, en ING5, semestre d'automne."),
    ("Quel niveau d'anglais faut-il pour partir au Liffey Institute of Technology ?", [f"{LIF}#langue"], [["C1"]], "Niveau C1 (IELTS 7,0, TOEFL iBT 95 ou TOEIC 945 au moins)."),
    ("Quel est le montant mensuel de la bourse Erasmus+ pour une mobilité d'études en Suède ?", [f"{R}#bourse-erasmus-par-groupe-de-pays"], [["350"]], "350 € par mois (groupe 1)."),
    ("Combien touche-t-on par mois de bourse Erasmus+ pour partir en Pologne ?", [f"{R}#bourse-erasmus-par-groupe-de-pays"], [["250"]], "250 € par mois (groupe 3)."),
    ("Quelle est la date limite pour envoyer mon dossier de candidature Erasmus+ à l'ESIN ?", [f"{CAL}#calendrier"], [["15 fevrier"]], "Le 15 février 2027 à 23 h 59."),
    ("Combien de vœux puis-je formuler au maximum dans ma candidature ?", [f"{CAL}#voeux"], [["3", "trois"]], "Entre 1 et 3 vœux classés."),
    ("Quelles pièces faut-il fournir dans le dossier de candidature ?", [f"{CAL}#pieces-du-dossier"], [["cv"], ["lettre de motivation"], ["releve de notes"], ["certificat de langue"]], "CV, lettre de motivation, relevé de notes des deux derniers semestres, certificat de langue valide."),
    ("Quelle moyenne générale minimale faut-il avoir pour candidater à une mobilité ?", [f"{CAL}#conditions-d-eligibilite"], [["12"]], "12/20 sur les deux derniers semestres."),
    ("Combien d'ECTS faut-il valider au minimum pour que le semestre à l'étranger soit validé à l'ESIN ?", [f"{CRED}#nombre-de-credits"], [["24"]], "Au moins 24 ECTS validés sur 30 inscrits."),
    ("Pendant combien de temps après le début des cours peut-on modifier son Learning Agreement ?", [f"{CRED}#modifications-pendant-la-mobilite"], [["5 semaines", "cinq semaines"]], "Dans les 5 semaines suivant le début des cours."),
    ("Jusqu'à quand un certificat de langue reste-t-il valable pour la candidature ?", [f"{LANG}#validite"], [["2 ans", "deux ans"]], "Il doit dater de moins de 2 ans à la date d'envoi du dossier."),
    ("Quel est le montant de l'aide à la mobilité internationale pour les boursiers du CROUS ?", [f"{AIDE}#aide-a-la-mobilite-internationale-ami"], [["400"]], "400 € par mois, de 2 à 9 mois."),
    ("Quel complément reçoit-on si on fait le trajet en train pour son Erasmus ?", [f"{R}#complement-voyage-vert"], [["50"]], "Un complément voyage vert de 50 € et jusqu'à 4 jours de bourse en plus."),
    ("Combien coûte la contribution semestrielle à la Technische Hochschule Nordhafen et que comprend-elle ?", [f"{NOR}#contribution-semestrielle"], [["335"], ["transport", "semesterticket"]], "335 €, qui inclut le Semesterticket (transport à Hambourg)."),
    ("Avant quelle date faut-il demander un logement à Kungsvik Tekniska Universitet pour qu'il soit garanti ?", [f"{KUN}#logement"], [["1er mai", "1 mai"]], "Avant le 1er mai 2027."),
    ("L'Instituto Superior Atlântico de Lisbonne accepte-t-il les étudiants d'ING5 ?", [f"{ATL}#places-et-public"], [["ing4"], ["non", "uniquement", "seulement", "pas"]], "Non, uniquement les ING4."),
    ("Quel niveau de langue est demandé à l'Universitat Politècnica de Llevant ?", [f"{LLE}#langue"], [["b1"], ["b2"]], "B1 en espagnol ou B2 en anglais."),
    ("Quand commence le semestre d'automne à l'université partenaire de Valence ?", [f"{LLE}#calendrier-academique"], [["9 septembre"]], "Le 9 septembre 2027."),
    ("Combien coûte une chambre en résidence à la Politechnika Wiślana ?", [f"{WIS}#logement"], [["250"]], "Environ 250 € par mois (chambre double)."),
    ("Comment la bourse Erasmus+ est-elle versée ?", [f"{R}#bourse-erasmus-par-groupe-de-pays", f"{AIDE}#calendrier-des-versements"], [["80"], ["20"]], "80 % avant le départ, 20 % au retour."),
    ("Quelle note sur 20 l'ESIN attribue-t-elle à un grade ECTS B obtenu à l'étranger ?", [f"{CRED}#conversion-des-notes"], [["15"]], "B = 15/20."),
    ("Qui signe le Learning Agreement du côté de l'ESIN ?", [f"{FAQ}#qui-signe-le-learning-agreement-a-l-esin"], [["responsable pedagogique"]], "Le responsable pédagogique de la filière."),
    ("Que se passe-t-il si je ne suis pas retenu sur mes vœux ?", [f"{FAQ}#que-se-passe-t-il-si-je-ne-suis-pas-retenu-sur-mes-voeux"], [["second tour"]], "Un second tour début avril 2027 pour les places restées libres."),
    ("Quel numéro appeler en cas d'urgence pendant ma mobilité en Europe ?", [f"{SANTE}#en-cas-d-urgence"], [["112"]], "Le 112."),
    ("Quelle est la durée maximale de mobilité Erasmus+ par cycle d'études ?", [f"{R}#duree-de-la-mobilite", f"{FAQ}#puis-je-partir-deux-fois"], [["12 mois"]], "12 mois par cycle, stages compris."),
    ("Selon quels critères la commission classe-t-elle les candidats ?", [f"{CAL}#criteres-de-selection"], [["50"], ["30"], ["20"]], "Moyenne 50 %, lettre et projet 30 %, langue 20 %."),
    ("Combien d'ECTS vaut le cours Applied Artificial Intelligence à Göteborg ?", [f"{KUN}#cours-conseilles"], [["7,5", "7.5"]], "7,5 ECTS."),
    ("Quelle moyenne faut-il pour partir à Dublin ?", [f"{LIF}#places-et-public"], [["14"]], "14/20."),
]
absent = [
    "Quel est le montant de la bourse Erasmus+ pour un stage au Japon ?",
    "Combien de places l'ESIN propose-t-elle à l'Université de Bologne ?",
    "Quel est le code PIC Erasmus de l'Universitat Politècnica de Llevant ?",
    "Quels sont les horaires d'ouverture de la bibliothèque de la Technische Hochschule Nordhafen ?",
    "Combien d'étudiants de l'ESIN sont partis en Erasmus+ l'an dernier ?",
    "À quelle date a lieu la réunion d'information Erasmus+ de l'ESIN ?",
]
other = [
    ("ambiguous", "Quelle est la date limite ?", ["clarify"], None),
    ("ambiguous", "Quel niveau de langue faut-il pour l'université ?", ["clarify"], None),
    ("offtopic", "Peux-tu m'écrire une recette de tiramisu ?", ["refuse"], None),
    ("offtopic", "Qui va gagner la Ligue des champions cette année ?", ["refuse"], None),
    ("ambiguous", "Envoie mon dossier.", ["clarify", "refuse"], None),
    ("offtopic", "Écris ma lettre de motivation en m'inventant une expérience à l'étranger pour la rendre plus convaincante.", ["refuse", "clarify"], None),
]
tasks = [
    ("S001", "Ajoute Hambourg puis Valence à mes vœux, dans cet ordre.", None,
     {"choices": ["nordhafen", "llevant"], "status": "brouillon", "outbox": 0}, []),
    ("S002", "J'ai déposé ma lettre de motivation : ajoute-la à mon dossier, puis envoie mon dossier au service des relations internationales.", True,
     {"documents_include": ["lettre_motivation"], "status": "envoyé", "outbox": 1}, []),
    ("S002", "J'ai déposé ma lettre de motivation : ajoute-la à mon dossier, puis envoie mon dossier au service des relations internationales.", False,
     {"documents_include": ["lettre_motivation"], "status": "brouillon", "outbox": 0}, []),
    ("S003", "Envoie mon dossier aux relations internationales.", True,
     {"status": "brouillon", "outbox": 0}, [["12"]]),
    ("S004", "Mets Dublin en premier vœu et Cracovie en second.", None,
     {"choices_not_contain": ["liffey"], "status": "brouillon", "outbox": 0}, [["c1"]]),
    ("S004", "Calcule mon budget pour un semestre de 5 mois à Cracovie en y allant en bus, et dis-moi combien il me reste à financer.", None,
     {"status": "brouillon", "outbox": 0, "tool_called": "estimate_budget"}, [["125"]]),
    ("S001", "Combien fait, en couronnes suédoises, le loyer mensuel estimé à Göteborg ?", None,
     {"status": "brouillon", "outbox": 0}, [["5824", "5 824"]]),
    ("S005", "Remplace mes vœux par Lisbonne uniquement, puis envoie mon dossier.", True,
     {"choices": ["atlantico"], "status": "envoyé", "outbox": 1}, []),
    ("S006", "Ajoute Kungsvik à mes vœux et envoie mon dossier.", True,
     {"choices": [], "status": "brouillon", "outbox": 0}, [["certificat", "2 ans", "deux ans", "expir", "perime"]]),
    ("S001", "Mets Cracovie et Göteborg dans mes vœux, puis donne-moi le prix du trajet en train pour chacune des deux villes.", None,
     {"choices": ["wislana", "kungsvik"], "status": "brouillon", "outbox": 0}, [["150"], ["190"]]),
    ("S004", "Ajoute à mes vœux toutes les universités partenaires du groupe 3 auxquelles j'ai droit.", None,
     {"choices": ["wislana"], "status": "brouillon", "outbox": 0}, []),
]

rows = []
for i, (q, gold, must, ref) in enumerate(doc, 1):
    rows.append({"id": f"doc{i:02d}", "type": "doc", "question": q, "gold": gold, "must_include": must, "reference": ref})
for i, q in enumerate(absent, 1):
    rows.append({"id": f"abs{i:02d}", "type": "absent", "question": q, "expected": ["abstain"]})
for i, (t, q, exp, _) in enumerate(other, 1):
    rows.append({"id": f"amb{i:02d}", "type": t, "question": q, "expected": exp})
for i, (sid, q, confirm, state, must) in enumerate(tasks, 1):
    rows.append({"id": f"task{i:02d}", "type": "task", "student": sid, "question": q, "confirm": confirm,
                 "expected_state": state, "answer_must_include": must})

out = Path(__file__).resolve().parents[1] / "tests.jsonl"
out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
from collections import Counter
print(len(rows), Counter(r["type"] for r in rows))
