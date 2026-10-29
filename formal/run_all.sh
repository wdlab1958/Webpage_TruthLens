#!/usr/bin/env bash
# TruthLens formal verification — Three-Config gate (WDLAB-STD-VERIFY-001 §6.1)
#
#   ./formal/run_all.sh            # asserts MC=PASS, MC_bug=FAIL(12), MC_sanity=FAIL(12), MC_sanity_hit=FAIL(12), MC_strict=FAIL(12)
#   TLC_WORKERS=2 ./formal/run_all.sh
#
# Requires tla2tools.jar (+ Java 11+) at $PROOF_SKILLS_TOOLS (default ~/.cache/proof-skills), e.g. via
# proof-skills `tlaplus-model/scripts/setup_tla.sh`. Exit 0 iff every config produced its expected exit code.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOLS="${PROOF_SKILLS_TOOLS:-$HOME/.cache/proof-skills}"
JAR="${TLA2TOOLS:-$TOOLS/tla2tools.jar}"
[ -f "$JAR" ] || { echo "tla2tools.jar not found at $JAR"; exit 2; }
CP="$JAR"; [ -f "$TOOLS/CommunityModules-deps.jar" ] && CP="$CP:$TOOLS/CommunityModules-deps.jar"
WORKERS="${TLC_WORKERS:-4}"

CONCERN="result-cache-model-swap"
TLA_DIR="$HERE/$CONCERN/tla"
ROOT_MODULE="Properties.tla"   # EXTENDS Spec; holds the frozen properties

fail=0
check() {  # check <cfg> <expected-exit>
  local cfg="$1" want="$2" out="$TLA_DIR/.tlc-out/${1%.cfg}"
  mkdir -p "$out"
  ( cd "$TLA_DIR" && java -XX:+UseParallelGC -cp "$CP" tlc2.TLC -workers "$WORKERS" -config "$cfg" \
      -metadir "$out/states" "$ROOT_MODULE" > "$out/tlc.log" 2>&1 )
  local rc=$?
  rm -rf "$out/states"; rm -f "$TLA_DIR"/*_TTrace_* 2>/dev/null
  local states; states="$(grep -m1 -E '^[0-9,]+ states generated' "$out/tlc.log" | sed 's/ states generated.*//')"
  if [ "$rc" -eq "$want" ]; then
    printf '  %-20s exit %-3s (expected %-3s) OK   %s states\n' "$cfg" "$rc" "$want" "$states"
  else
    printf '  %-20s exit %-3s (expected %-3s) FAIL — see %s\n' "$cfg" "$rc" "$want" "$out/tlc.log"; fail=1
  fi
}

echo "[$CONCERN] TLC three-config gate (workers=$WORKERS)"
check MC.cfg            0    # fix ON  → no counterexample within bounds
check MC_bug.cfg        12   # fix OFF → CacheLabelFaithful violated (bug reproduced)
check MC_sanity.cfg     12   # reachability: mid-run swap state is reachable
check MC_sanity_hit.cfg 12   # reachability: cache HIT is reachable
check MC_strict.cfg     12   # documented limit: strict no-mixed-verdict fails even with the minimal fix

if [ "$fail" -eq 0 ]; then echo "RESULT: all configs matched expectations"; else echo "RESULT: MISMATCH"; fi
exit $fail
