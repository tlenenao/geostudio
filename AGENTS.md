# AGENTS.md — règles pour les agents tiers (LLM) qui ouvrent des issues

Ce fichier s'adresse aux agents automatisés autres que Claude. **`CLAUDE.md` reste le point d'entrée de Claude**
(session de développement) ; ne pas s'y substituer.

Une issue d'agent est une **hypothèse**, jamais un fait. Aucune n'est fermée ou appliquée sans preuve reproduite par
Claude. Pour qu'elle soit exploitable :

1. **Vérifier contre `dev`**, pas contre `main` (`main` est en retard par construction).
2. **Une issue = un défaut.** Pas de liste de remarques.
3. **Citer** le chemin, les lignes et l'**extrait exact** au SHA de `dev` vérifié (donner ce SHA).
4. **Fournir une reproduction** : commande, test ou séquence d'appels qui montre le défaut.
5. **Chercher un doublon**, issues ouvertes **et** fermées, avant d'ouvrir.
6. **Ne jamais coller de secret** (clé, jeton, mot de passe, `.env`) ni de donnée personnelle.
7. Ne pas ouvrir d'issue de sécurité publiquement : voir `SECURITY.md`.
8. Ne pas utiliser l'étiquette `llm-finding` : elle est réservée au publieur automatique (`gsllm`) et sert de marqueur
   de confiance.

Le gabarit `.github/ISSUE_TEMPLATE/agent-finding.yml` impose les mêmes champs (SHA vérifié, chemin:lignes, extrait,
reproduction, doublons cherchés). Les constats produits par `gsllm` (`tools/gsllm/`, ADR 0041) suivent le même format.
