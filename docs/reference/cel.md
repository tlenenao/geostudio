# Référence des expressions CEL

> Fichier **généré** par `core/scripts/gen_reference_docs.py` — ne pas l'éditer ; `core/tests/test_reference_docs.py` échoue s'il est périmé.

GeoStudio évalue des expressions [CEL](https://cel.dev) dans le builder (côté navigateur) et le cœur. Chaque contexte n'expose que certaines racines.

| Contexte | Racines disponibles |
|---|---|
| `actionCondition` | `ctx`, `record`, `user`, `vars` |
| `binding` | `user`, `vars` |
| `computedColumn` | `record`, `user`, `vars` |
| `visibleWhen` | `user`, `vars` |

## Exemples (vérifiés par le test)

| Contexte | Expression | Usage |
|---|---|---|
| `visibleWhen` | `vars.mode == "edition"` | visible seulement en mode édition |
| `visibleWhen` | `user.name != ""` | visible pour un utilisateur connecté |
| `binding` | `"Bonjour " + user.name` | texte dynamique |
| `computedColumn` | `record.population / record.surface` | densité |
| `computedColumn` | `record.severite >= 4 ? "grave" : "mineur"` | classe |
| `actionCondition` | `record.severite >= 4 && vars.alertes` | action conditionnelle |
