# Banc agentique (GEO-13)

Mesure : `core/scripts/agentic_bench.py`, 40 tâches de bout en bout contre le vrai serveur MCP
(`core/evals/agentic/tasks.jsonl`), état vérifié en base. Porte 1.0 : **≥ 85 % sur 2 fournisseurs**,
dont un modèle servi par vLLM (D7b). Mode scripté (trajectoires de référence) : 100 % en CI à chaque PR
(`core/tests/test_agentic_bench.py`). Le mode « fournisseur réel » et le rapport sont outillés et
testés contre un faux serveur compatible OpenAI en loopback (`core/tests/test_agentic_bench_report.py`).

**Statut : outillé, non mesuré.** Aucune exécution réelle n'a eu lieu (aucune clé ni point d'accès
disponible lors de la livraison). Ne reporter aucun chiffre qui ne vienne pas d'un run.

| Date | Fournisseur | Modèle | Réussite | Run |
|---|---|---|---|---|
| en attente d'exécution | hébergé | — | — | action propriétaire |
| en attente d'exécution | vLLM | — | — | action propriétaire |

**Limite assumée** : le banc appelle `/mcp` directement. Le circuit de confirmation d'écriture du
copilote (jetons HMAC de confirmation) n'est donc **pas** exercé ; il reste couvert par les tests du
copilote, pas par ce banc.

## Procédure (propriétaire)

1. **vLLM** (GPU, joignable depuis GitHub), par ex. :
   `vllm serve Qwen/Qwen2.5-7B-Instruct --enable-auto-tool-choice --tool-call-parser hermes`
   (API compatible OpenAI, `CORE_LLM_PROVIDER=openai`, aucun nouveau « kind », D7b).
2. Secrets du dépôt : `BENCH_A_API_URL`, `BENCH_A_MODEL`, `BENCH_A_API_KEY` (fournisseur hébergé,
   URL complète `…/v1/chat/completions`) ; `BENCH_VLLM_API_URL`, `BENCH_VLLM_MODEL`, facultatif
   `BENCH_VLLM_API_KEY`. Sans les quatre premiers, le workflow s'arrête en notice. Variable de
   dépôt facultative `BENCH_A_PROVIDER=anthropic|mistral|ollama` : le fournisseur hébergé est
   alors joué dans son protocole natif (REV-542, URL complète de l'API native, par ex.
   `…/v1/messages`) ; défaut `openai`.
3. Lancer `gh workflow run agentic-bench.yml` (aussi planifié le dimanche). L'appel au fournisseur
   passe par la garde d'egress du copilote, en fournisseur d'instance : une URL vers une adresse
   privée est **refusée** sauf opt-in. Si le vLLM est sur un réseau privé, définir la variable de
   dépôt `BENCH_VLLM_ALLOW_PRIVATE=1` (équivaut à `CORE_LLM_ALLOW_PRIVATE_ENDPOINT=true` ; seul le
   couple (hôte, port) de l'URL est admis, e3ebce1b).
4. Reporter les deux taux (artefact `agentic-bench`, résumé du job) dans le tableau ci-dessus.

## Rejouer en local

Base jetable migrée (nom avec un segment « bench » ou « test » délimité par `_`), puis, par fournisseur :
`BENCH_DATABASE_URL=… BENCH_LLM_API_URL=… BENCH_LLM_MODEL=… [BENCH_LLM_PROVIDER=…] OUT_DIR=$SCRATCH scripts/ci/agentic-bench.sh vllm`,
et `agentic_bench.py report a.json b.json --floor 0.85` (détails en tête du script).
