# Supervision des couloirs d'agents

Contexte : le plan post-nuit tourne en couloirs (worktrees `../geostudio-plan-<X>`, branches `plan/<X>`),
chacun piloté par un workflow. Ce runbook décrit les outils qui évitent saturation, famine et
couloirs muets (leçons du 2026-12-23 : un couloir a attendu le verrou lourd plus d'une heure, deux
e2e simultanés se détruisaient sur le port 4173, une charge de 22 sur 8 cœurs rendait les tests
intermittents).

## Outils
- `scripts/dev/gs-heavy [--lock heavy|docker] [--slots 3] [--max-load 18] [--max-wait 1800] -- cmd…` : verrou
  **équitable** (file FIFO par tickets horodatés, tickets morts purgés) sur le même fichier que
  `flock /tmp/gs-<nom>.lock`, avec garde de charge (n'entre pas si la charge à 5 min dépasse le
  seuil, sauf après `--max-wait`). Toute suite lourde (vitest complet, playwright — même un seul
  spec —, pytest complet, `npm ci`, `uv sync`) et tout Docker passent par lui.
- `scripts/dev/lanes-status.sh` : une ligne par couloir (commits d'avance, dernier commit,
  dernière activité, DONE/BLOQUÉ/WAITING du ledger), la machine (charge, RAM, swap, pression CPU),
  les files de verrou, et une alerte de saturation. `LANES_DONE="D E"` marque les couloirs finis ;
  un couloir sans commit ni fichier modifié depuis `STUCK_MIN` (45) minutes et sans processus est
  SUSPECT.
- `scripts/dev/net-budget status|check|reset [--limit-gb N]` : budget de volume réseau (rx+tx de
  l'interface de la route par défaut, cumulé entre redémarrages de WSL), **10 Go** par défaut.
  `gs-heavy` refuse de démarrer (code 75) une fois le plafond atteint (npm ci, pull Docker…) ;
  `lanes-status.sh` l'affiche. Repartir de zéro ou relever le plafond = décision de Tanguy.
- `geostudio-plan-harness-v2.js` (scripts de workflow de la session) : un seul script
  paramétré, `Workflow({scriptPath, args: {lanes: {X: [[id, titre, source, effort], …]}}})` ; worktree
  `geostudio-plan-X`, port PostgreSQL `5450 + rang de la lettre`. Les agents consignent une ligne
  `START` au début de chaque tâche et finissent toujours par DONE/BLOQUÉ/WAITING.

## Règles de pilotage
- Charge à 5 min > 14 ou RAM disponible < 3 Go : proposer une pause de couloirs (jamais d'arrêt
  sans accord) ; ne pas en ajouter. Un workflow arrêté reprend avec `resumeFromRunId`.
- Chaque check-up : `scripts/dev/lanes-status.sh`, puis les PR (`gh pr checks`), puis les
  ledgers `.superpowers/sdd/plan-*`.
