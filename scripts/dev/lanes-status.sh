#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Supervision des couloirs d'agents (worktrees ../geostudio-plan-<X>, branche plan/<X>) : une ligne
# par couloir (avance, activité, ledger), la machine, les files de verrou. Lecture seule.
# Un couloir est SUSPECT s'il n'a eu ni commit ni fichier modifié depuis STUCK_MIN minutes
# (défaut 45) sans processus de test en cours. Usage : scripts/dev/lanes-status.sh
set -u
ROOT=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
PARENT=$(dirname "$ROOT")
STUCK_MIN=${STUCK_MIN:-45}
LANES_DONE=${LANES_DONE:-}   # couloirs dont le workflow est terminé (ex. "D E") : jamais suspects
now=$(date +%s)
printf '%-3s %7s %9s %9s %5s %5s %5s  %s\n' LANE COMMITS DERN.COM ACTIVITE DONE BLOQ WAIT ETAT
for wt in "$PARENT"/geostudio-plan-*; do
  [ -d "$wt" ] || continue
  l=${wt##*-}
  ahead=$(git -C "$wt" rev-list --count dev..HEAD 2>/dev/null || echo ?)
  lastc=$(git -C "$wt" log -1 --format=%ct 2>/dev/null || echo "$now")
  newest=$(git -C "$wt" status --porcelain 2>/dev/null | awk '{print $2}' | grep -v -e node_modules -e pycache |
    while read -r f; do stat -c %Y "$wt/$f" 2>/dev/null; done | sort -n | tail -1)
  act=${newest:-0}; [ "$lastc" -gt "$act" ] && act=$lastc
  led="$ROOT/.superpowers/sdd/plan-$l-progress.md"
  done_n=$(grep -c '| DONE' "$led" 2>/dev/null); blk=$(grep -c 'BLOQU' "$led" 2>/dev/null)
  wait_n=$(grep -c 'WAITING' "$led" 2>/dev/null)
  procs=$(pgrep -fc "geostudio-plan-$l/" 2>/dev/null || true)
  age=$(( (now - act) / 60 ))
  etat=ok
  [ "${blk:-0}" -gt 0 ] && etat="BLOQUÉ"
  case " $LANES_DONE " in *" $l "*) etat="terminé" ;; esac
  [ "$etat" = ok ] && [ "$age" -ge "$STUCK_MIN" ] && [ "${procs:-0}" -eq 0 ] && etat="SUSPECT (inactif ${age} min)"
  printf '%-3s %7s %7s m %7s m %5s %5s %5s  %s\n' "$l" "$ahead" "$(( (now - lastc) / 60 ))" "$age" "${done_n:-0}" "${blk:-0}" "${wait_n:-0}" "$etat"
done
echo
read -r l1 l5 l15 _ < /proc/loadavg
mem=$(awk '/MemAvailable/{printf "%.1f", $2/1048576}' /proc/meminfo)
swap=$(awk '/SwapTotal/{t=$2}/SwapFree/{f=$2}END{printf "%.1f", (t-f)/1048576}' /proc/meminfo)
psi=$(awk -F'[ =]' '/some/{print $3}' /proc/pressure/cpu 2>/dev/null)
echo "machine : charge ${l1}/${l5}/${l15} (8 cœurs) | RAM dispo ${mem} Go | swap ${swap} Go | pression CPU ${psi:-?} %"
for q in heavy docker; do
  n=$(find "/tmp/gs-queue-$q" -type f 2>/dev/null | wc -l)
  holder=$(fuser "/tmp/gs-$q.lock" 2>/dev/null | wc -w)
  echo "verrou $q : ${holder} détenteur(s), ${n} en file équitable"
done
"$ROOT/scripts/dev/net-budget" status 2>/dev/null || true
awk -v l5="$l5" -v m="$mem" 'BEGIN{
  if (l5>14 || m<3) print "ALERTE : saturation (charge5>14 ou RAM<3 Go) — proposer une pause de couloirs";
}'
