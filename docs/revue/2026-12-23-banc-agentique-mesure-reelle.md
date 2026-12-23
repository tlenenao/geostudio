# Banc agentique : première mesure réelle (P19, REV-484)

> 2026-12-23, couloir C du plan post-nuit. Mesure locale, gratuite, sur deux modèles ouverts servis par
> Ollama (GPU RTX 4060 8 Go). **La porte « ≥ 85 % sur deux fournisseurs » est rouge.** Elle n'est pas
> démontrée pour un fournisseur hébergé : c'est une action propriétaire (secrets `BENCH_*`).

## Ce qui a été joué

Le banc réel (`core/scripts/agentic_bench.py`, 40 tâches de `core/evals/agentic/tasks.jsonl`) : un agent opère
GeoStudio par le vrai serveur MCP (loopback ASGI), sous les droits d'un utilisateur, puis l'état de la base est
vérifié. Base jetable `gis_bench` migrée à `head` (0321), température 0, 12 tours au plus par tâche.

| Fournisseur (client) | Modèle | Réussite | Jetons d'entrée | Durée |
|---|---|---|---|---|
| `ollama` (client natif `/api/chat`, REV-542) | `qwen2.5:7b` Q4_K_M | **8/40 (20 %)** | 3,7 M | 17 min |
| `openai` (compatible, `/v1/chat/completions` d'Ollama) | `llama3.1:8b` Q4_K_M | **5/40 (12 %)** | 1,0 M | 11 min |

`agentic_bench.py report … --floor 0.85` : porte **rouge** (code 1). Réussites : R01, R03, R05, R12, W01, W04,
W05, W06 (qwen) ; R01, R03, W01, W04, W06 (llama).

Rejouer :

```bash
docker run -d --gpus all --name ollama -p 127.0.0.1:11435:11434 \
  -e OLLAMA_CONTEXT_LENGTH=32768 -e OLLAMA_FLASH_ATTENTION=1 ollama/ollama   # catalogue MCP ≈ 24 k jetons
curl -s localhost:11435/api/pull -d '{"model":"qwen2.5:7b"}'
BENCH_DATABASE_URL=postgresql+psycopg://…/gis_bench BENCH_LLM_PROVIDER=ollama \
  BENCH_LLM_API_URL=http://127.0.0.1:11435/api/chat BENCH_LLM_MODEL=qwen2.5:7b BENCH_LLM_ALLOW_PRIVATE=1 \
  scripts/ci/agentic-bench.sh ollama-qwen
```

## Causes des échecs

| Cause | qwen2.5:7b | llama3.1:8b |
|---|---|---|
| Identifiant inventé (`item not found`) au lieu d'une recherche préalable | 15 | 19 |
| Arguments refusés par le schéma de l'outil | 4 | 13 |
| Réponse finale sans l'information attendue (souvent sans appeler d'outil) | 6 | 2 |
| Boucle sans réponse finale en 12 tours | 5 | 0 |
| Délai (180 s) dépassé | 1 | 0 |
| Autre (titre non modifié, refus mal formulé) | 1 | 1 |

Lecture : des modèles de 7-8 milliards de paramètres ne tiennent pas la consigne « cherche l'identifiant avant
d'agir » face à un catalogue de ≈ 24 000 jetons d'outils. L'écart vient du modèle, pas du protocole : le même
banc rejoué par trajectoires de référence passe 40/40 (`tests/test_agentic_bench.py`), et les deux clients
(natif Ollama, compatible OpenAI) ont échangé appels et résultats d'outils sans erreur de format.

## Pièges rencontrés

- **Base recréée par `DROP SCHEMA public`** : le droit `USAGE` de `PUBLIC` sur le schéma disparaît, le rôle
  d'exécution RLS ne lit plus les collections (`permission denied for schema public`, rendu en 500 masqué).
  Toujours partir d'un `CREATE DATABASE` neuf + `CREATE EXTENSION postgis`. Le premier run de qwen (6/40) a été
  écarté pour cette raison.
- **Premier appel à froid** : chargement du modèle + 24 k jetons de prompt dépassent `BENCH_LLM_TIMEOUT`
  (180 s) ; un appel de préchauffe avant le banc l'évite (fait pour les deux runs ci-dessus ; W08 de qwen a
  quand même expiré une fois).
- **Contexte Ollama** : la valeur par défaut tronque le catalogue d'outils ; `OLLAMA_CONTEXT_LENGTH=32768`.

## Décisions à prendre (Tanguy)

1. **Fournisseurs de la porte.** Les modèles ouverts tenables sur un poste (≤ 8 Go) sont loin de 85 %. La
   porte n'a de sens qu'avec un fournisseur hébergé de premier plan (`BENCH_LLM_PROVIDER=anthropic|mistral`,
   URL par défaut) et un modèle ouvert ≥ 30 B sur vLLM. Action propriétaire : secrets `BENCH_A_*`,
   `vars.BENCH_A_PROVIDER`, `BENCH_VLLM_*`, puis `workflow_dispatch` de `agentic-bench`.
2. **Erreur d'outil = échec immédiat.** Le banc échoue une tâche dès la première erreur d'outil, même si
   l'agent se corrige ensuite (recherche puis bon identifiant). C'est plus strict qu'un usage réel ; le
   relâcher (juger seulement l'état final) relèverait les taux mais changerait la définition de la porte.
   Non modifié ici.
3. **Robustesse des outils face aux petits modèles** (pistes, non faites) : `create_alert_rule` refuse
   `query.order: null` au lieu d'appliquer la valeur par défaut ; `create_item` reçoit un `$ref` littéral copié
   du schéma (`$defs/BuilderConfig`) ; `list_groups` refuse `q` vide.
