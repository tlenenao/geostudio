# Protocole d'évaluation des parcours personas (porte V11, 1.0)

## Objet

Rejouer les 6 parcours de l'audit du 2026-10-16 (`docs/revue/audit-2026-10-16/parcours/`, moyenne 5,2/10)
sur la version candidate, avec un barème fixe, pour décider la porte V11 : **chaque persona ≥ 7/10 en
moyenne et aucune étape < 5**.

## Conditions

- Version : la version candidate en cours de gel (v0.6.0 et ses correctifs), installée **à neuf** par
  `install.sh` sur images publiées, entrée réseau ACME ou reverse-proxy, OIDC réel. Jamais la stack de dev.
- Données : jeux d'exemple chargés depuis l'UI ; pour l'analyste, un GeoPackage de 50 000 entités.
- Comptes : un par persona, rôle de la colonne `compte` de `scenarios.json` ; le décideur reçoit le rôle par
  défaut (Lecteur, D3).
- Décideur : viewport 360×740 (Chromium) **et** un téléphone réel pour les étapes dec-2 à dec-10.

## Déroulé

1. **Pré-passe d'agent** (facultative, recommandée) : un agent rejoue chaque étape (Playwright sur la stack
   réelle, captures dans `docs/revue/personas-1.0/captures/<persona>/`), chronomètre et décrit ; il remplit
   `pre-passe-agent.json` (`personas.py template --role agent`). Ses notes ne font **jamais** preuve.
2. **Notation du propriétaire** (action humaine) : le propriétaire rejoue ou observe chaque étape avec la fiche
   (`personas.py sheet`), note de 0 à 10 selon le barème, commente toute note < 7, et enregistre
   `resultats.json` (`personas.py template --role proprietaire`, rôle `proprietaire`).
3. **Vérification** : `python3 scripts/release/personas.py check docs/revue/personas-1.0/resultats.json`
   (aussi lu par la porte V11 de `scripts/release/check_gates.py`).
4. Une étape < 5 ou une moyenne < 7 ouvre un `REV-nnn` (correctif pendant le gel), puis on rejoue **toutes**
   les étapes du persona concerné.

## Barème d'une étape

| Note | Sens |
|---|---|
| 10 | réussie du premier coup, sans hésitation |
| 8-9 | réussie, une hésitation ou une lenteur mineure |
| 7 | réussie avec une friction réelle mais sans aide |
| 5-6 | réussie avec un contournement que la documentation décrit |
| 3-4 | réussie seulement avec une aide extérieure, la CLI ou un contournement non documenté |
| 1-2 | partiellement réussie |
| 0 | impossible |

Note du persona = moyenne simple des étapes, arrondie au dixième (l'audit 2026-10-16 pondérait : écart
assumé, la moyenne simple est vérifiable et l'étape < 5 éliminatoire protège les étapes critiques).

## Traçabilité

`resultats.json`, `pre-passe-agent.json` et les captures sont commités sous `docs/revue/personas-1.0/` dans un
commit `docs(revue): …` ; le champ `version` donne le tag ou le sha rejoué.
