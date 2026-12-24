# Écrire un traducteur GenUI

Un traducteur GenUI convertit une description d'interface produite par un agent dans un format
étranger (A2UI, OpenUI…) en **document éphémère** GeoStudio : un `AppConfig` restreint, rendu
par le même `AppRenderer` que les applications (ADR 0043 § 7). Ce guide s'adresse aux
contributeurs du cœur ; il décrit le contrat de `core/app/genui/` tel qu'il est codé.

Trois traducteurs existent et servent de modèles :

| Format | Module | Enregistrement | Entrée |
| --- | --- | --- | --- |
| A2UI 1.0, catalogue de base | `core/app/genui/a2ui.py` | `TRANSLATORS["a2ui"]` | liste JSON de messages `createSurface` puis `updateComponents` |
| OpenUI Lang 1.x | `core/app/genui/openui.py` | `TRANSLATORS["openui"]` | programme texte `nom = Expression`, entrée `root` |
| JSON Forms 3.x (UI schema) | `core/app/genui/jsonforms.py` | `TRANSLATORS["jsonforms"]` | objet JSON `{uischema, schema?, data?}` |

La table exacte nœud étranger → widget natif, la licence et la maturité de chaque format sont
consignées dans le
[spike OpenUI/A2UI](https://github.com/tlenenao/geostudio/blob/main/docs/superpowers/specs/2026-12-22-spike-openui-a2ui.md)
et dans le
[spike JSON Forms](https://github.com/tlenenao/geostudio/blob/main/docs/superpowers/specs/2026-12-23-spike-jsonforms.md).
Un nouveau format commence par le même travail : **lire la spécification publique à un commit
précis** et citer ce commit dans la docstring du module. Ne rien présumer d'une interface tierce.

## Le contrat

Un traducteur est une fonction pure :

```python
def translate_monformat(source: str) -> Translation: ...
```

- `source` est la chaîne brute reçue de l'agent (déjà bornée en taille par l'adaptateur).
- Il rend `Translation(document, depth)` : le document (dict d'`AppConfig`) et la **profondeur
  de l'arbre source** qu'il a parcouru, conteneurs aplatis compris.
- Il refuse en levant `TranslationRefused(nodes)`, où chaque `RefusedNode(path, type, reason,
  detail)` désigne un nœud de l'entrée. Listez **tous** les nœuds refusés, dans l'ordre du
  parcours : même entrée, même liste, même ordre.
- Il s'enregistre à l'import de son module (`TRANSLATORS["monformat"] = translate_monformat`),
  et le module est importé dans `core/app/genui/__init__.py`.

Le traducteur n'appelle jamais lui-même `translate()` : c'est l'adaptateur
(`core/app/genui/adapter.py`) qui l'orchestre et qui applique, une seule fois pour tous les
formats :

1. format inconnu → refus `unsupported_format` ;
2. source plus longue que **32 000** caractères → refus `limit`, **avant** traduction ;
3. profondeur déclarée supérieure à **8** → refus `limit` ;
4. plus de **12** widgets dans le document (comptés récursivement, onglets compris) → refus
   `limit` ;
5. un widget `text` dont le texte contient un jeton `{{var:x}}` ou `{{champ}}` (interpolé au
   rendu par le widget) → refus `binding` : le traducteur n'a pas à l'échapper lui-même ;
6. revalidation **obligatoire** du document par le validateur `EphemeralUi` fourni par
   l'appelant : chaque erreur devient un refus `invalid_document` ;
7. toute exception non typée (traducteur ou validateur) → refus `internal`, journalisé.

Rien d'autre ne sort de l'adaptateur qu'un document validé ou un `Refusal`. Un traducteur ne
décide donc jamais seul de ce qui est admis, et ne duplique pas le validateur.

## Fermé par défaut

À l'inverse de certains moteurs étrangers qui ignorent ce qu'ils ne savent pas rendre, un
traducteur GeoStudio **refuse** tout ce qui n'est pas dans sa table. Pas de traduction partielle
silencieuse. Motifs disponibles (`RefusalReason`) :

| Motif | Quand |
| --- | --- |
| `unknown_node` | type de nœud absent de la table (ou sans natif équivalent) |
| `unsupported_prop` | propriété inconnue, ou valeur hors de l'énumération admise |
| `binding` | liaison vers l'état ou les données de l'agent (`@path`, `$var`, `@call`, expression, saisie liée) |
| `action` | bouton, modale, gestionnaire d'événement, mutation |
| `url` | image, média, lien, toute ressource désignée par une URL |
| `inline_data` | données portées par l'entrée (graphique, tableau, `dataModel`) au lieu d'une collection GeoStudio |
| `limit` | borne dépassée (profondeur, colonnes, widgets, taille) |
| `syntax` | entrée mal formée, référence pendante, cycle, nœud partagé ou orphelin |
| `envelope` | message, version ou catalogue non admis par le format |
| `unsupported_format` | réservé à l'adaptateur |
| `invalid_document` | réservé à l'adaptateur (sortie rejetée par le validateur) |
| `internal` | réservé à l'adaptateur (échec fermé) |

Règles qui ont coûté un bug aux traducteurs existants :

- **Bornez la récursion vous-même.** L'adaptateur vérifie la profondeur *après* la traduction :
  un parcours récursif doit lever `limit` dès qu'il dépasse `MAX_DEPTH`, sans descendre plus
  loin. Les alias ou références comptent dans la profondeur (sinon `RecursionError` sur une
  chaîne de 2 000 alias, trouvé par le fuzz d'OpenUI).
- **Méfiez-vous des valeurs non hachables** (`value in {…}` sur une liste lève `TypeError`) et
  des nombres extrêmes (`inf`, `NaN`, entiers géants) : bornez avant de calculer.
- **Ne laissez passer aucun lien** dans un texte riche (liens, images, autoliens, HTML) : motif
  `url`.
- **Aucun nœud ignoré** : un composant déclaré mais jamais atteint depuis la racine est un refus
  `syntax`, pas un oubli.

## Mise en page

Les traducteurs existants produisent une page `dashboard` en grille de 12 colonnes
(`{"kind": "dashboard", "layout": {"type": "grid", "items": [...]}}`). Les conteneurs étrangers
(colonne, ligne, carte, pile) sont **aplatis** : un empilement vertical incrémente `y`, une
ligne partage les 12 colonnes (au prorata d'un poids s'il existe) et refuse en `limit` s'il y a
plus d'enfants que de colonnes. Seuls les nœuds de présentation deviennent des widgets natifs
(`text`, `richSection`, `tabs`). Réutilisez `GRID_COLUMNS`, `TEXT_HEIGHT` et `_item` de
`core/app/genui/a2ui.py` plutôt que de les redéfinir.

Les ids de widget doivent être stables et uniques : id du nœud source quand il en a un, sinon un
chemin dérivé de la position.

## Tester

Chaque traducteur a son fichier `core/tests/test_genui_<format>.py`, sur le modèle de
`test_genui_a2ui.py` :

- une **table de cas par nœud** : aller simple vers le document attendu, et refus attendu
  (`(path, type, reason)`) pour chaque nœud hors table ;
- un validateur réel : `BuilderConfig.model_validate` puis `document_warnings` ;
- un **fuzz hypothesis** sur trois générateurs (arbres bien formés aléatoires, JSON ou texte
  arbitraire) qui vérifie : aucune exception non typée (jamais de refus `internal`), aucune
  sortie hors bornes (≤ 12 widgets, `x + w ≤ 12`), refus déterministe (deux appels, même
  résultat) ;
- une **falsification** avant le commit : retirez un contrôle (orphelins, borne de profondeur,
  refus de liaison) et vérifiez qu'un test rougit.

Le format doit aussi entrer dans le **corpus de conformité** `core/tests/fixtures/genui_conformance.json`,
rejoué par `test_genui_conformance.py` contre le vrai validateur `ephemeral_ui_errors` : au moins un
cas par nœud de la table du spike (porte de complétude), chaque motif de refus du traducteur
atteint, une paire `equivalences` par structure partagée avec les autres formats (même UI, même
document), et toute source du corpus donnée sous un autre format doit être refusée.

Portes : `uv run ruff check . && uv run ruff format --check .`, `uv run mypy --strict app/genui`
et `uv run lint-imports` (`app.genui` est un module feuille : il n'importe aucun paquet de
domaine).

## Ce qui n'est pas encore branché

L'outil MCP `compose_ui` (paramètre `format`) et le rendu éphémère dans le chat appartiennent au
couloir B (ADR 0043 § 2 et § 3) ; tant qu'ils ne sont pas livrés, un traducteur n'est atteignable
que par `translate()` dans les tests. Les KPI, graphiques et tableaux restent refusés en
`inline_data` : leur traduction suppose un vocabulaire GeoStudio référençant une collection
(spike § 8), qui n'est pas arbitré.
