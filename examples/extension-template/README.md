# Gabarit d'extension GeoStudio

Point de départ d'un widget tiers : un custom element (`widget.js`) et son manifeste
(`manifest.json`, contrat DOM v1). Le cœur l'adapte en **manifeste de composant v2**
(ADR 0042) sans que vous ayez à l'écrire.

1. Copiez ce dossier, puis remplacez `editeur.mon-widget` (id) et `editeur-mon-widget` (tag,
   dans `manifest.json` **et** `widget.js`).
2. Déclarez vos props, `events` (noms de `CustomEvent` émis) et `actions` (méthodes publiques).
3. Hébergez `widget.js` en HTTPS avec `Access-Control-Allow-Origin: *`, mettez son URL dans
   `moduleUrl`, puis recalculez `integrity` à chaque publication :
   `echo "sha384-$(openssl dgst -sha384 -binary widget.js | openssl base64 -A)"`.
4. Vérifiez la conformité (depuis le dépôt) :
   `cd core && uv run pytest tests/test_extension_template_conformance.py`.

Guide complet : `docs/guides/2026-07-13-ecrire-un-widget-web-component.md`.
