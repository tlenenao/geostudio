# Vérifier l'intégrité du journal d'audit (Z03)

`audit_log` est append-only (trigger `audit_log_guard`) et chaîné par tenant : chaque ligne
scellée porte `chain_seq`, `prev_hash` et `hash` = SHA-256 de (seq, empreinte précédente,
tenant, acteur, action, objet, horodatage). Le `payload` n'est **pas** haché : il reste effaçable
au titre du RGPD. Le scellement est périodique (tâche `seal_audit_chain_task`, chaque minute).

Le hachage n'est pas une signature : quelqu'un qui peut écrire en base peut réécrire toute la
chaîne de façon cohérente, ou en supprimer la queue. Seule une **ancre conservée hors de la
base** (dernière empreinte relevée) le révèle. D'où la routine ci-dessous.

## Commande

```bash
docker compose exec core python -m scripts.verify_audit_chain \
  [--tenant T] [--archive-dir DIR] [--anchors FILE] [--seal]
```

- Lecture seule par défaut (utilisable sur une sauvegarde restaurée) ; `--seal` scelle d'abord.
- Sortie JSON `{tenant: {ok, checked, lastSeq, headHash, brokenAtSeq, unsealed, anchorOk}}` ;
  **code de sortie 1** si une chaîne est rompue (`ok: false`) ou si une ancre ne correspond plus
  (`anchorOk: false`). `anchorOk: null` = pas d'ancre, ou ancre antérieure aux lignes conservées
  (fournir alors les archives).
- `--archive-dir DIR` : archives de rétention (`CORE_AUDIT_RETENTION_DAYS`) recopiées depuis le
  préfixe `audit/` du bucket des exports, arborescence `DIR/<tenant>/*.jsonl`. La chaîne
  archive + base doit alors partir de seq 1 : une archive manquante est une rupture.

## Routine (hebdomadaire, ou avant tout export DPO/SIEM)

1. `python -m scripts.verify_audit_chain --seal --anchors ancres-precedentes.json > ancres.json`
2. Code 0 : archiver `ancres.json` **hors de la plateforme** (coffre, ticket, SIEM) ; il sert
   d'`--anchors` au passage suivant.
3. Code 1 : incident de sécurité. `brokenAtSeq` donne la première ligne altérée ; comparer avec
   la dernière sauvegarde et les archives S3, ne rien purger avant l'analyse.

L'équivalent REST, sans ancre ni archive, reste `GET /v1/compliance/audit/verify`
(privilège `compliance.manage`).
