#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Construit le site de doc (QDC-14). Versions épinglées ici seulement (BSD-2, MIT, MIT, BSD-3).
#   scripts/docs/build.sh            # site/ en --strict
#   scripts/docs/build.sh --serve    # aperçu local
#   scripts/docs/build.sh --deploy <mineure>   # (une pré-version -X ne déplace pas latest) mike deploy --push (CI, sur tag)
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
TOOLS=(--from "mkdocs==1.6.1" --with "mkdocs-material==9.8.2" --with "mkdocs-static-i18n==1.3.1" --with "mike==2.2.0")
case "${1:-}" in
  --serve) exec uvx "${TOOLS[@]}" mkdocs serve ;;
  --deploy)
    case "${2:?mineure requise}" in
      *-*) # pré-version (-rc, -beta, -alpha…) : publiée sous son numéro, l'alias latest reste sur la dernière finale
        exec uvx "${TOOLS[@]}" mike deploy --push "$2" ;;
    esac
    uvx "${TOOLS[@]}" mike deploy --push --update-aliases "${2:?mineure requise}" latest
    exec uvx "${TOOLS[@]}" mike set-default --push latest ;;
  *) # M08 : --strict refuse liens et ancres cassés ; un lien vers une page exclue
     # (plafonné à INFO par mkdocs) serait un 404 publié : refusé ici.
    log="$(mktemp)"; trap 'rm -f "$log"' EXIT
    uvx "${TOOLS[@]}" mkdocs build --strict -d site 2>&1 | tee "$log"
    if grep -q "excluded from the built site" "$log"; then
      echo "ERREUR : lien ou entrée de nav vers une page exclue du site (exclude_docs)" >&2
      exit 1
    fi ;;
esac
