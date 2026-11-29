#!/usr/bin/env bash
# Modul-Tests gegen den Kern-Stand dieses Checkouts (Review 29.11.2026, Welle 1, Etappe A).
#
# Gleiche Logik wie hydrahive2-modules/.github/workflows/module-tests.yml, dort
# die Referenz. Was dort geändert wird, hier nachziehen. Die Modul-Auswahl samt
# Abhängigkeiten (deps) und ffmpeg-Bedarf kommt direkt aus dem Modul-Repo:
# scripts/changed_modules.py --all. Kopiert sind nur die Schritte, die dort
# inline im Workflow stehen (requirements, Symlinks, gen-modules).
#
# Umgebung:  KERN = Wurzel des Kern-Checkouts, MODS = Wurzel des Modul-Checkouts
# Aufrufe:
#   module_tests.sh list <shard> <shards>   Backend-Module dieses Teils (Zeile je Modul)
#   module_tests.sh needs-ffmpeg <s> <n>    „true“, wenn ein Modul des Teils ffmpeg braucht
#   module_tests.sh requirements <s> <n>    pip install der requirements.txt der Module
#   module_tests.sh backend <s> <n>         ruff (F) + pytest je Modul
#   module_tests.sh frontend                Frontends einhängen, tsc, vitest je Modul
# Ein rotes Modul bricht den Lauf nicht ab; am Ende stehen alle roten Module
# in der Ausgabe (und in $GITHUB_STEP_SUMMARY), Exit-Code 1.
set -uo pipefail

: "${KERN:?KERN fehlt}" "${MODS:?MODS fehlt}"
KERN=$(cd "$KERN" && pwd)
MODS=$(cd "$MODS" && pwd)
MATRIX=$(python3 "$MODS/scripts/changed_modules.py" --all) || { echo "changed_modules.py fehlgeschlagen" >&2; exit 2; }

# Felder aus der Matrix: modules <feld> [shard shards] -> Modulnamen mit feld=true
modules() {
  MATRIX="$MATRIX" python3 - "$@" <<'PY'
import json, os, sys
field = sys.argv[1]
shard, shards = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (0, 1)
mods = sorted(m["module"] for m in json.loads(os.environ["MATRIX"])["include"] if m.get(field))
print("\n".join(m for i, m in enumerate(mods) if i % shards == shard))
PY
}
field_of() {  # field_of <modul> <feld>
  MATRIX="$MATRIX" python3 -c 'import json,os,sys
m={x["module"]:x for x in json.loads(os.environ["MATRIX"])["include"]}[sys.argv[1]]
v=m.get(sys.argv[2]); print(str(v).lower() if isinstance(v,bool) else v)' "$1" "$2"
}

FAILED=()
report() {
  local title=$1
  if [ ${#FAILED[@]} -eq 0 ]; then
    echo "== $title: alle Module grün"
    [ -n "${GITHUB_STEP_SUMMARY:-}" ] && echo "$title: alle Module grün" >> "$GITHUB_STEP_SUMMARY"
    return 0
  fi
  echo "== $title: ROT: ${FAILED[*]}"
  [ -n "${GITHUB_STEP_SUMMARY:-}" ] && echo "$title: **rot: ${FAILED[*]}**" >> "$GITHUB_STEP_SUMMARY"
  return 1
}
group() { [ -n "${GITHUB_ACTIONS:-}" ] && echo "::group::$*" || echo "---- $*"; }
endgroup() { [ -n "${GITHUB_ACTIONS:-}" ] && echo "::endgroup::"; return 0; }

cmd=${1:-}
case "$cmd" in
  list)
    modules pytest "$2" "$3" ;;

  needs-ffmpeg)
    r=false
    for mod in $(modules pytest "$2" "$3"); do
      [ "$(field_of "$mod" ffmpeg)" = "true" ] && r=true
    done
    echo "$r" ;;

  requirements)
    # Zusatzpakete der Module (z. B. vitrine/renderer: pyusb). Eine Datei mit
    # „nicht automatisch“ im Kopf (opentor) wird übersprungen – wie im Modul-Repo.
    for mod in $(modules pytest "$2" "$3"); do
      while IFS= read -r req; do
        [ -z "$req" ] && continue
        if head -3 "$req" | grep -qi "nicht automatisch"; then echo "übersprungen: $req"; continue; fi
        echo "pip install -r $req"
        python -m pip install --quiet -r "$req" || exit 1
      done < <(find "$MODS/$mod" -name requirements.txt -not -path "*/node_modules/*")
    done ;;

  backend)
    for mod in $(modules pytest "$2" "$3"); do
      group "Backend $mod"
      start=$SECONDS
      ok=1
      ruff check --select F --line-length 120 --target-version py312 "$MODS/$mod/" || ok=0
      (cd "$MODS/$mod" && PYTHONPATH="$KERN/core/src:." python -m pytest tests -q --tb=short -p no:cacheprovider) || ok=0
      endgroup
      if [ $ok = 1 ]; then echo "OK   $mod ($((SECONDS - start)) s)"; else echo "ROT  $mod ($((SECONDS - start)) s)"; FAILED+=("$mod"); fi
    done
    report "Backend Teil $(( $2 + 1 ))/$3" ;;

  frontend)
    FE="$KERN/frontend"
    LINKS=()
    unlink_all() { for l in "${LINKS[@]}"; do rm -f "$l"; done; LINKS=(); }
    link() { ln -sfn "$MODS/$1/frontend" "$FE/src/modules/$1"; LINKS+=("$FE/src/modules/$1"); }
    trap unlink_all EXIT
    # Node sucht Pakete ab dem echten Pfad (Modul-Checkout) – dort die Kern-Pakete
    # bereitstellen (sonst z. B. „Cannot find package @xyflow/react/…css“).
    [ -e "$MODS/node_modules" ] || ln -s "$FE/node_modules" "$MODS/node_modules"

    # 1) TypeScript einmal mit ALLEN Modul-Frontends (Symlink statt Kopie, wie im
    #    Modul-Repo). Ein Lauf statt 38: tsc -b braucht so ~20 s statt je Modul neu.
    all=$(modules frontend)
    expected=$(echo "$all" | grep -c .)
    for mod in $all; do link "$mod"; done
    (cd "$FE" && node scripts/gen-modules.mjs) | tee /tmp/gen-modules.log || exit 1
    # gen-modules.mjs entfernt Module mit fehlender Abhängigkeit still – dann
    # prüfte tsc weniger als gedacht. Anzahl muss stimmen.
    got=$(grep -o '\[gen-modules\] [0-9]* Modul' /tmp/gen-modules.log | grep -o '[0-9]*')
    if [ "$got" != "$expected" ]; then echo "gen-modules: $got statt $expected Module eingebunden" >&2; exit 1; fi
    group "TypeScript (Kern + $expected Module)"
    (cd "$FE" && npx tsc -b) || FAILED+=("tsc")
    endgroup
    unlink_all

    # 1b) Icon-Resolver ohne Mock gegen alle von Modulen genutzten Iconnamen
    #     (manifest.json + icon:/moduleIcon("…") im Modul-Frontend). Die
    #     blueprint-Tests mocken @/shared/module-icon, deshalb prüft das der Kern
    #     (Review 29.11.2026, Etappe B2).
    group "Icon-Resolver gegen Modul-Iconnamen"
    (cd "$FE" && HH_MODULES_DIR="$MODS" npx vitest run src/shared/module-icon.resolver.test.ts) || FAILED+=("module-icons")
    endgroup

    # 2) vitest je Modul, nur das Modul und seine Abhängigkeiten eingehängt – genau
    #    wie im Modul-Repo. Ein gemeinsamer Lauf aller Module ist NICHT gleichwertig:
    #    Tests, die das Modul-Register laden, ziehen dann fremde Module mit
    #    (gemessen 29.11.: studio-Tests scheitern an atelier → ../videoeditor).
    for mod in $(modules vitest); do
      for dep in $mod $(field_of "$mod" deps); do link "$dep"; done
      (cd "$FE" && node scripts/gen-modules.mjs > /dev/null) || { FAILED+=("$mod(gen-modules)"); unlink_all; continue; }
      group "Vitest $mod"
      start=$SECONDS
      if (cd "$FE" && npx vitest run "src/modules/$mod/"); then r=OK; else r=ROT; FAILED+=("$mod"); fi
      endgroup
      echo "$r  $mod ($((SECONDS - start)) s)"
      unlink_all
    done
    # Register wieder ohne Module erzeugen, damit der Checkout sauber bleibt.
    (cd "$FE" && node scripts/gen-modules.mjs > /dev/null)
    report "Frontend" ;;

  *)
    sed -n '2,20p' "$0"; exit 2 ;;
esac
