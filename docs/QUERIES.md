# How queries are formatted and handled

This engine has no SQL parser. Each query (QA/QB/QC/QD) is a fixed C++ template whose
constants (predicate thresholds, join order, join method, pushdown mode, buffer pages) are
supplied as CLI flags to `run_query` or as fields in a JSON experiment config consumed by
`scripts/run_experiments.py`. The SQL below is the authoritative specification of each query's
semantics (it is also exactly what `scripts/oracle_check.py` runs against SQLite to validate the
engine's output) — there is no separate query language inside the engine itself.

## The four queries

**QA** (2-table join, `src/tools/run_query.cpp:RunQA`):
```sql
SELECT S.sid, S.rating, R.bid, R.day FROM S JOIN R ON S.sid = R.sid
WHERE S.rating > :rmin AND R.day >= :dmin
```
Parameters: `--method {bnlj|smj|ghj|inlj}`, `--rmin`, `--dmin`, `--buffer-pages`.

**QB** (3-table join, `src/plan/qb_plan.h:BuildQBPlan`, invoked from `RunQB`):
```sql
SELECT S.sid, R.day, B.color FROM S JOIN R ON S.sid = R.sid JOIN B ON R.bid = B.bid
WHERE S.rating > :rmin AND S.age < :amax AND B.color = :color AND R.day BETWEEN :d1 AND :d2
```
Parameters: `--join-order {order1|order2}`, `--method1`, `--method2`,
`--pushdown {off|left|right|both}`, `--rmin`, `--amax`, `--color`, `--d1`, `--d2`,
`--buffer-pages`.

**QC** (QB + GROUP BY, `RunQC`): same join and WHERE as QB, plus
```sql
SELECT S.rating, COUNT(*) FROM (...QB join and filter...) GROUP BY S.rating HAVING COUNT(*) > :h
```
Reuses `BuildQBPlan`/`QBArgs` for the join tree, adds `--h`.

**QD** (QB + ORDER BY, `RunQD`): same join and WHERE as QB, plus `ORDER BY S.sid`. Reuses
`BuildQBPlan`/`QBArgs`; if `join_order=order2` and `method2=smj`, the SMJ output is already
sorted on `sid` and no extra sort step runs (`free_order` in `RunQD`); otherwise an explicit
`ExternalSort` + `FusedMerge` produces the final order. `run_query` prints `OrderOk: true/false`
based on an in-process check as it scans the output.

## Pushdown modes (QB/QC/QD only)

`BuildQBPlan` splits QB's three predicates into two groups:
- **left** target: `S.rating`, `S.age` (the Sailors-side filter, pushed to S's scan)
- **right** target: `R.day` range, `B.color` (the Reserves/Boats-side filters, pushed to R's and
  B's scans)

`--pushdown off` pushes neither (one post-join `Select` with all three predicates);
`--pushdown left` pushes only the S predicates; `--pushdown right` pushes only the R/B
predicates; `--pushdown both` pushes everything (this is what the engine used to call
`--pushdown on`, kept as an alias for compatibility). E2 plots `off`/`left`/`right` as three bars
per sweep point; `both` is exercised by the correctness checkers
(`scripts/check_qb_plans.py`/`check_qcd_plans.py`) and used for the E1 sweep, but not plotted in
E2 since the professor asked specifically for the left/right split.

## From config/flags to an operator tree

1. A JSON config point (or a set of CLI flags) carries constants like `rmin`, `d1`/`d2`,
   `join_order`, `method1`/`method2`, `pushdown`. `scripts/run_experiments.py` (`run_phase9`)
   translates each point into a `run_query` invocation via `QUERY_FLAGS`.
2. `run_query` builds a `PlanNode` tree (`src/plan/plan_node.h`): `Scan`, `Select` (predicate
   list), and `Join` (method name + join keys) nodes. For QB/QC/QD this tree comes from
   `BuildQBPlan` (`src/plan/qb_plan.h`); for QA it's built directly in `RunQA`.
3. `PlanBuilder::Build` (`src/plan/plan_builder.cpp`) walks the `PlanNode` tree and constructs the
   actual `Operator` tree: a `Scan` node becomes a `SeqScan` (or, when the child of a join needs
   indexed lookups and the table has a bound index, an index-scan path via
   `PlanBuilder::ResolveIndexInput`); a `Select` node wraps its child in a `Selection` operator
   with resolved column offsets; a `Join` node becomes a `BNLJ`/`SMJ`/`GHJ`/`INLJ` operator
   depending on `node.method`.
4. Every `Operator` implements `Open()` / `Next(Tuple*)` / `Close()` (`src/exec/operator.h`) —
   the standard iterator (Volcano-style) protocol. `Open()` prepares state (e.g. starts a sort or
   builds a hash table), repeated `Next()` calls pull one tuple at a time, `Close()` releases
   resources.
5. When a join's input isn't a raw scan or pushed-down selection (e.g. the output of a prior
   join), `PlanBuilder::ResolveHeapInput` calls `PlanBuilder::Materialize` (`plan_builder.cpp`):
   it opens the sub-tree, drains it tuple-by-tuple into a temporary `HeapFile`
   (`{temp_prefix}_materialize_N`), and hands the second join a `HeapFile*` to scan — this is how
   a 3-table join's first join result becomes the second join's input.
6. `Sink::Run()` (`src/exec/sink.h`) drives the top of the final operator tree: it calls
   `Open()`, loops `Next()` until exhaustion counting rows and folding each tuple into a running
   FNV-style checksum (`AccumulateChecksum`, `src/exec/checksum.h`), then `Close()`. This
   `{row_count, checksum}` pair is what gets compared against the oracle.
7. The SQLite oracle (`scripts/oracle_check.py`) runs the literal SQL above (loaded from the same
   generated CSVs) independently of the C++ engine and computes the same FNV checksum
   (`tuple_hash`/`checksum` in that file) over its result rows, so a match confirms both row
   count and row content/order-independent content.
8. `src/plan/cost_estimator.*` walks the same predicate/join structure (via `EstimateQB` in
   `run_query.cpp` for QB/QC/QD, inline in `RunQA` for QA) using per-table/per-column statistics
   from `catalog/catalog.*` to produce `est_rows`/`est_io` per step — this is a separate,
   non-executing cost model, not a second execution path.

`run_query --explain on` prints the substituted SQL text, then the per-node cardinality/I/O
estimates, then the plan description and actual measured stats, in that order. See
`reported_results/example_plan.txt` for a captured example (QB, order1, bnlj+bnlj, pushdown=both).

## Notes on platforms

- **Cross-platform data.** `std::uniform_int_distribution`, `std::discrete_distribution` and
  `std::shuffle` may produce different sequences with different standard libraries, even with
  the same seed. The reported data was generated with libc++ (macOS). On Linux,
  `scripts/run_all.sh` builds with clang and libc++, which regenerates the same data.
- **Grace hash join.** A duplicate-output bug after repeated partitioning was fixed after the
  report was written; see "Change made after the report" in the README.
