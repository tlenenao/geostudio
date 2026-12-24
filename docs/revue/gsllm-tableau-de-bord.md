# Tableau de bord gsllm — 2026-12-23 07:31 UTC

> Page générée par `python3 -m gsllm --state <état> dashboard --out <page>` (ADR 0041, runbook `docs/runbooks/gsllm.md`) depuis la branche `automation/state` : ne pas éditer à la main. L'état d'une route ne lit que le registre ; clés, consentement et portes se lisent avec `status` en CI.

## Quotas

| Route | Famille | Utilisé / limite | Remise dans | Appels | Précision | État |
|---|---|---|---|---|---|---|
| aihorde/to-confirm | aihorde-unknown | rpm 0/2, rpd 0/20 | 16.5 h | 0 ok / 0 échec | - | désactivé |
| cloudflare/@​cf/zai-org/glm-4.7-flash | glm | rpm 0/30, tpm 0/12000, tpd 0/100000 | 16.5 h | 0 ok / 3 échec | - | disponible |
| gemini/gemini-3.8-flash | gemini | rpm 0/1, rpd 1/5, tpm 0/12000, tpd 11011/50000 | 0.5 h | 1 ok / 2 échec | - | disponible |
| gemini/gemini-3.6-flash | gemini | rpm 0/1, rpd 2/5, tpm 0/12000, tpd 11582/50000 | 0.5 h | 1 ok / 4 échec | - | disponible |
| gemini/gemini-3.5-flash-lite | gemini | rpm 0/1, rpd 5/5, tpm 0/12000, tpd 36069/50000 | 0.5 h | 5 ok / 0 échec | - | budget épuisé |
| gemini/gemini-3.1-flash-lite | gemini | rpm 0/1, rpd 5/5, tpm 0/12000, tpd 39316/50000 | 0.5 h | 5 ok / 0 échec | - | budget épuisé |
| github-models/to-confirm | github-unknown | rpm 0/5, rpd 0/50 | 16.5 h | 0 ok / 0 échec | - | désactivé |
| groq/openai/gpt-oss-20b | gpt-oss | rpm 0/10, rpd 0/100, tpm 0/8000, tpd 0/200000 | 16.5 h | 0 ok / 2 échec | - | bloqué (auth) |
| groq/openai/gpt-oss-120b | gpt-oss | rpm 0/10, rpd 0/100, tpm 0/8000, tpd 0/200000 | 16.5 h | 0 ok / 2 échec | - | bloqué (auth) |
| kilo/kilo-auto/free | kilo-auto | rpm 0/3, tpm 0/12000, tpd 0/50000 | 16.5 h | 0 ok / 0 échec | - | désactivé |
| nvidia/nvidia/nemotron-3-ultra-550b-a55b | nemotron | rpm 0/1, rpd 1/10, tpm 0/8000, tpd 1079/40000 | 16.5 h | 4 ok / 2 échec | - | disponible |
| openrouter/google/gemma-4-26b-a4b-it:free | gemma | rpm 0/20, rpd 0/50, tpm 0/12000, tpd 0/50000 | 16.5 h | 0 ok / 0 échec | - | désactivé |
| ovh/to-confirm | ovh-unknown | rpm 0/2, rpd 0/20 | 16.5 h | 0 ok / 0 échec | - | désactivé |

## Bilan du dry-run

- observation : 0.5 jour(s) depuis le premier constat
- cloudflare : 0 ok / 3 échec
- gemini : 12 ok / 6 échec
- groq : 0 ok / 4 échec
- nvidia : 4 ok / 2 échec
- constats acceptés : 0/0 (-)
- décision : moins de 7 jours observés : continuer le dry-run
- coût zéro : toutes les routes appelées sont derrière une porte économique
- file : 10 job(s)

## Couverture des audits

6/60 paires module × thème auditées au moins une fois.

| Module | Thèmes audités | Dernier audit |
|---|---|---|
| core | 5/6 | 2026-12-22 |
| shell | 1/6 | 2026-12-22 |
| sdk | 0/6 | - |
| desktop-etl | 0/6 | - |
| deploy | 0/6 | - |
| scripts | 0/6 | - |
| docs | 0/6 | - |
| core/alembic | 0/6 | - |
| .github/workflows | 0/6 | - |
| docs/adr | 0/6 | - |

## Constats

Par statut : confirmed : 2, unverified : 2 ; triage : 7 (jamais publiable, non listé) ; non vérifiés : 2 (comptés, non listés).
Chaque affirmation est une sortie de modèle non fiable (texte neutralisé) : une hypothèse à reproduire.

| Empreinte | Statut | Jugement | Vu le | Affirmation |
|---|---|---|---|---|
| 0c26f14a97825d97 | confirmed | - | 2026-12-22 | Le script de mesure des tuiles mentionne une variable d'environnement 'DATABASE_URL' dans sa documen […] |
| b5abb04502b78ccd | confirmed | - | 2026-12-22 | Le contrat OpenAPI déclare l'authentification optionnelle sur les 294 opérations, y compris les écri […] |
