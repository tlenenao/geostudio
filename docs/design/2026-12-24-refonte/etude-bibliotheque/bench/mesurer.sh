#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Rejoue la mesure de poids de l'étude, HORS de shell/ : installe les candidats dans un
# répertoire jetable (≈1,2 Go de node_modules) puis bundle chaque entrée avec esbuild
# (minifié, React externe, CSS ignorée). Usage : bench/mesurer.sh <répertoire-jetable>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"; work="${1:?répertoire jetable}"
mkdir -p "$work/out" && cd "$work"
[ -f package.json ] || npm init -y >/dev/null
npm i --no-audit --no-fund --ignore-scripts react@19 react-dom@19 esbuild radix-ui @base-ui/react \
  @ark-ui/react @mantine/core @mantine/hooks @chakra-ui/react @emotion/react @emotion/styled \
  @mui/material @fluentui/react-components react-aria-components @carbon/react >/dev/null
for f in "$here"/entrees/*.jsx; do
  [ "$(basename "$f")" = shellradix.jsx ] && continue   # exige les node_modules de shell/ (NODE_PATH)
  n=$(basename "$f" .jsx)
  ./node_modules/.bin/esbuild "$f" --bundle --minify --format=esm --external:react --external:react-dom \
    --external:react/jsx-runtime --loader:.css=empty --log-level=error \
    --define:process.env.NODE_ENV='"production"' --outfile="out/$n.js"
  printf "%-8s brut %6.1f Ko  gzip %6.1f Ko\n" "$n" \
    "$(echo "$(stat -c%s "out/$n.js")/1024" | bc -l)" "$(echo "$(gzip -9c "out/$n.js" | wc -c)/1024" | bc -l)"
done
