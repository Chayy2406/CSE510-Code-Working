#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

CONFIG_DIR="${1:-configs}"

if [ -x .venv/bin/python ]; then
  export PATH="$PWD/.venv/bin:$PATH"
fi

CMAKE_ARGS=(-DCMAKE_BUILD_TYPE=Release)
if [ "$(uname -s)" = Linux ]; then
  probe="$(mktemp -d)"
  echo 'int main() {}' > "$probe/probe.cpp"
  if ! clang++ -stdlib=libc++ "$probe/probe.cpp" -o "$probe/probe" >/dev/null 2>&1; then
    rm -rf "$probe"
    echo "run_all.sh: on Linux, clang++ with libc++ is required to regenerate the same data as the report." >&2
    echo "run_all.sh: run ./scripts/install_deps.sh first." >&2
    exit 1
  fi
  rm -rf "$probe"
  CMAKE_ARGS+=(-DCMAKE_CXX_COMPILER=clang++ -DCMAKE_CXX_FLAGS=-stdlib=libc++ -DCMAKE_EXE_LINKER_FLAGS=-stdlib=libc++)
fi

echo "== Build (Release) =="
cmake -S . -B build "${CMAKE_ARGS[@]}"
cmake --build build -j 4

echo
echo "== Unit tests =="
ctest --test-dir build --output-on-failure

ORDERED=()
for name in smoke qa_methods e1 e2 e3 e4 e5 e6; do
  f="${CONFIG_DIR}/${name}.json"
  [ -e "$f" ] && ORDERED+=("$f")
done
for f in "${CONFIG_DIR}"/*.json; do
  [[ " ${ORDERED[*]:-} " == *" $f "* ]] || ORDERED+=("$f")
done

FAIL=0
for cfg in "${ORDERED[@]}"; do
  echo
  echo "== Experiment: ${cfg} =="
  if ! python3 scripts/run_experiments.py "${cfg}"; then
    echo "run_all.sh: ${cfg} FAILED" >&2
    FAIL=1
  fi
done

OTHER_CSVS=()
for f in results/*.csv; do
  [ -e "$f" ] || continue
  case "$f" in
    results/e1.csv|results/e2.csv) continue ;;
  esac
  OTHER_CSVS+=("$f")
done
if [ "${#OTHER_CSVS[@]}" -gt 0 ]; then
  echo
  echo "== make_plots.py summary over remaining results =="
  python3 scripts/make_plots.py "${OTHER_CSVS[@]}" --figures-dir figures || FAIL=1
fi

if [ "$CONFIG_DIR" = configs ] && [ "$FAIL" -eq 0 ]; then
  echo
  echo "== Correctness sweep: every QB, QC and QD plan against SQLite =="
  build/src/gen_data --out-dir data/plancheck --scale 0.1 --seed 7
  python3 scripts/check_qb_plans.py --data-dir data/plancheck > results/check_qb_plans.log || FAIL=1
  tail -n 3 results/check_qb_plans.log
  python3 scripts/check_qcd_plans.py --data-dir data/plancheck > results/check_qcd_plans.log || FAIL=1
  tail -n 5 results/check_qcd_plans.log

  echo
  echo "== Example query handling (results/example_plan.txt) =="
  {
    echo "=== QA (smj) ==="
    build/src/run_query --query qa --data-dir data/plancheck --method smj --buffer-pages 15 \
      --rmin 4 --dmin 100 --explain on
    echo
    echo "=== QB (order1, bnlj+bnlj, pushdown=both) ==="
    build/src/run_query --query qb --data-dir data/plancheck --join-order order1 --method1 bnlj \
      --method2 bnlj --pushdown both --buffer-pages 15 --rmin 4 --amax 60 --color 3 \
      --d1 50 --d2 300 --explain on
  } > results/example_plan.txt

  echo
  echo "== Report numbers and figures from this run =="
  python3 scripts/report_numbers.py results > results/report_numbers.txt || FAIL=1
  python3 scripts/make_report_figures.py --results results --out figures/report || FAIL=1
  echo "Numbers written to results/report_numbers.txt"

  echo
  echo "== Comparison with the results used in the report (timings ignored) =="
  python3 scripts/compare_results.py results reported_results ||
    echo "run_all.sh: WARNING: counts differ from reported_results (see README, Reproducibility)"
fi

echo
if [ "$FAIL" -ne 0 ]; then
  echo "run_all.sh: FAILED (see above for which config/oracle check)" >&2
  exit 1
fi
echo "run_all.sh: all configs in ${CONFIG_DIR} passed"
