# Comparing Query Plans in a Paged C++ Query Engine

CSE 510 (Database Management System Implementation), Fall 2026, Group 9:
Surya Chaitanya Buse and Rimpa Nandi.

## Highlights

- A paged query engine written from scratch in C++17, with no external DBMS.
- Four join algorithms (block nested loop, index nested loop, sort-merge, Grace hash),
  an LRU buffer pool that counts every page read and write, a paged B+ tree,
  group-by, order-by and a System R-style cost estimator.
- Every plan's result is checked against SQLite (row count and checksum).
- One command builds the code, generates all data, runs every experiment and compares
  the new results with the ones used in the technical report.

## Quick start

From this folder:

```bash
./scripts/install_deps.sh    # installs tools and creates .venv with matplotlib
./scripts/run_all.sh         # builds, tests, runs everything (a few minutes at most)
```

A successful run ends with:

```
Compared 8 files, 274 rows: 0 non-timing differences
run_all.sh: all configs in configs passed
```

If your unzip tool dropped the executable bit, use `bash scripts/install_deps.sh` and
`bash scripts/run_all.sh`.

## Installation

| Platform        | What `install_deps.sh` does                                                                                                 |
| --------------- | --------------------------------------------------------------------------------------------------------------------------- |
| macOS           | Checks for the Xcode Command Line Tools; installs CMake and Python with Homebrew if missing                                 |
| Ubuntu / Debian | Uses `apt-get` (asks for `sudo`) to install build-essential, cmake, clang, libc++-dev, libc++abi-dev, python3, python3-venv |
| Windows         | Not supported directly; use WSL with Ubuntu                                                                                 |

On both platforms it then creates a virtual environment in `.venv` and installs
`scripts/requirements.txt` (matplotlib). SQLite comes with Python. Internet access is
needed for this step only.

Requirements: CMake 3.16 or newer, a C++17 compiler, Python 3.

**Linux uses clang with libc++ on purpose.** The data generator uses the C++ standard
library's random distributions, whose output differs between libraries. libc++ is the
library macOS uses, so it regenerates the same data as the report. `run_all.sh` selects
it automatically.

| Tested environment                                        | Compiler                 | CMake  | Python / matplotlib |
| --------------------------------------------------------- | ------------------------ | ------ | ------------------- |
| Reported results: MacBook, Apple M2, 8 GB RAM, macOS 27.0 | Apple clang 17.0.0       | 4.3.0  | 3.12.5 / 3.9.2      |
| Reproduction check: Ubuntu 24.04 (x86-64)                 | clang 18.1.3 + libc++ 18 | 3.28.3 | 3.13 / 3.11         |

## Datasets

All data is **synthetic**. No public dataset is used, so there is nothing to download.
The generator is `src/gen/data_generator.cpp` with the command-line tool
`build/src/gen_data`. The scripts call it automatically and write to `data/`.

| Table        | Columns (32-bit integers)       | Rows at scale 1.0 | Tuple bytes |
| ------------ | ------------------------------- | ----------------- | ----------- |
| Sailors `S`  | sid, rating (1-10), age (16-70) | 40,000            | 50          |
| Reserves `R` | sid, bid, day (1-365)           | 100,000           | 100         |
| Boats `B`    | bid, color (0-4)                | 100               | 50          |

Row counts are multiplied by the scale factor. Pages are 4096 bytes. At scale 0.1, `S` is
50 pages and `R` is 250 pages.

| Generator flag                                                           | Meaning                                                          |
| ------------------------------------------------------------------------ | ---------------------------------------------------------------- |
| `--seed`                                                                 | random seed                                                      |
| `--scale`                                                                | table size factor                                                |
| `--key-dist uniform\|zipf`, `--zipf-theta`                               | distribution of `R.sid` and `R.bid`                              |
| `--corr` (0-1)                                                           | correlates `S.rating` with `S.age`, and `B.color` with `bid`     |
| `--order random\|sorted`, `--cluster-by sid\|bid`                        | physical row order (`--cluster-by` picks the sort column of `R`) |
| `--sailors-tuple-bytes`, `--reserves-tuple-bytes`, `--boats-tuple-bytes` | tuple widths                                                     |
| `--out-dir`                                                              | output folder (heap files, CSV copies for SQLite)                |

Example: `build/src/gen_data --out-dir data/demo --scale 0.1 --seed 7`

## Experiments

| ID  | Question                        | Query and plans                                                      | Dataset (seed 7)              | Varies                                                                        | Repeats | Config            |
| --- | ------------------------------- | -------------------------------------------------------------------- | ----------------------------- | ----------------------------------------------------------------------------- | ------- | ----------------- |
| E1  | Cost spread across table sizes  | QA-QD, four methods, both join orders for QB-QD, pushdown both, B=15 | uniform; color = 0            | scale 0.02, 0.05, 0.1, 0.2, 0.3, 0.4                                          | 3       | `configs/e1.json` |
| E2  | When does pushdown help?        | QB, BNLJ on both joins, order1, B=15                                 | uniform, scale 0.1; color = 3 | `rmin` 1-9, and `R.day` window 20-364 days, each with pushdown off/left/right | 9       | `configs/e2.json` |
| E3  | Join method vs. buffer size     | QB, order1, same method on both joins                                | uniform, scale 0.1; color = 3 | B = 5, 10, 20, 40, 80                                                         | 5       | `configs/e3.json` |
| E4  | Effect of key skew              | QA, SMJ and GHJ, B=15                                                | Zipf, scale 0.1               | theta = 0, 0.5, 1, 1.5, 2                                                     | 5       | `configs/e4.json` |
| E5  | Effect of correlated predicates | QB, order1, same method on both joins, B=15                          | uniform, scale 0.1; color = 3 | corr = 0, 0.25, 0.5, 0.75, 1                                                  | 5       | `configs/e5.json` |
| E6  | Indexes and clustering          | QA, B=15                                                             | uniform, scale 0.1            | no index (BNLJ, SMJ, GHJ), INLJ unclustered, INLJ clustered                   | 5       | `configs/e6.json` |

Each point runs once as a warm-up (discarded) and then the listed number of repeats; the
median time is reported with the minimum and maximum. Two small extra configs,
`smoke.json` and `qa_methods.json`, are quick end-to-end checks of QA.

The SQL for QA-QD, the pushdown modes and how a query becomes an operator tree are
described in [docs/QUERIES.md](docs/QUERIES.md).

## Running experiments

All of them (this is what `run_all.sh` does):

1. Release build and 16 unit-test executables.
2. All configs: generate data, run every plan, check each result against SQLite.
3. A correctness sweep of all 128 QB, 128 QC and 128 QD plans
   (join order x method pair x pushdown mode).
4. `results/example_plan.txt`, the report numbers, the report figures, and the comparison
   with `reported_results/`.

One experiment (after a first `run_all.sh`, so that `build/` and `.venv` exist):

```bash
source .venv/bin/activate
python3 scripts/run_experiments.py configs/e3.json    # writes results/e3.csv and figures/e3.png
```

A single query:

```bash
build/src/gen_data --out-dir data/demo --scale 0.1 --seed 7
build/src/run_query --query qb --data-dir data/demo --join-order order1 \
    --method1 bnlj --method2 smj --pushdown both --buffer-pages 15 \
    --rmin 4 --amax 60 --color 3 --d1 50 --d2 300 --explain on
```

## Where each report result comes from

| Report item                                                                                                          | Produced by                                                                                            | Output                         |
| -------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ | ------------------------------ |
| Architecture figure                                                                                                  | `report_figures_src/fig1_architecture.tex` (optional, needs LaTeX: `pdflatex`, or paste into Overleaf) | PDF                            |
| Table of cost formulas                                                                                               | `src/plan/cost_estimator.cpp`                                                                          |                                |
| E1 graph                                                                                                             | `scripts/make_report_figures.py`                                                                       | `figures/report/report_E1.png` |
| E2 graph (three pushdown bars)                                                                                       | `scripts/make_report_figures.py`                                                                       | `figures/report/report_E2.png` |
| E1-E6 detailed plots                                                                                                 | `scripts/run_experiments.py`, `scripts/make_plots.py`                                                  | `figures/e*.png`               |
| Measured vs. estimated I/O table, within-25% counts, estimator ranking, cardinality ranges, numbers quoted for E1-E6 | `scripts/report_numbers.py`                                                                            | `results/report_numbers.txt`   |
| Correctness claims                                                                                                   | `scripts/check_qb_plans.py`, `scripts/check_qcd_plans.py`, `ctest`                                     | `results/check_*.log`          |

To print the numbers exactly as measured for the report, without rerunning anything:

```bash
python3 scripts/report_numbers.py reported_results
```

## Reproducibility

- `reported_results/` holds the CSV files and figures from the Mac runs behind the report.
  `run_all.sh` never overwrites it; new output goes to `results/` and `figures/`.
- **Exact:** generated data, page reads and writes, buffer hits, output rows, checksums
  and cost estimates. On the Ubuntu setup above, all 274 result rows matched
  `reported_results/` in every non-timing column.
- **Machine dependent:** query times, and therefore anything derived from them (speed-up
  factors, which plan is fastest, how often the estimator's first choice is fastest).
  Close plans can swap places on another machine. Times include operating system page
  cache effects.
- A different standard library (for example g++ with libstdc++) generates different data,
  so counts will not match. With it, some E1 constants select no rows and the pipeline
  stops on purpose.

Compare any two result folders with
`python3 scripts/compare_results.py results reported_results`.

## Change made after the report

The report notes that `test_ghj` failed on Linux with g++ and had not been investigated.
While preparing these artifacts we traced one of its two failed checks to a bug in Grace
hash join: when a partition had to be split again right after another partition had
produced output, the previous output rows could be returned a second time. The fix is two
lines at the start of `GHJ::ProcessNextPending` in `src/exec/ghj.cpp`. It does not change
the reported results: rerunning all configs with the fix gives the same rows, checksums
and I/O counts. With libc++ all 16 tests pass. The other failed check under g++ is a fixed
I/O tolerance applied to data that g++'s library generates differently.

## Repository layout

```
src/                  engine: storage, heap files, B+ tree, operators, joins, planner,
                      cost estimator, data generator, command-line tools
tests/                16 unit test executables
configs/              experiment definitions (JSON)
scripts/              install, run, check, plot and summary scripts
docs/QUERIES.md       query definitions and execution
report_figures_src/   source of the architecture figure
reported_results/     results used in the report
data/ build/ results/ figures/    created when you run the scripts
```

## Troubleshooting

| Symptom                                   | Fix                                                             |
| ----------------------------------------- | --------------------------------------------------------------- |
| `clang++ with libc++ is required`         | run `./scripts/install_deps.sh`                                 |
| CMake complains that the compiler changed | delete the `build/` folder and rerun                            |
| `No module named matplotlib`              | run `./scripts/install_deps.sh`, or `source .venv/bin/activate` |

## LLM prompts and AI assistance

The system and experiments do not call any language model, so there are no input prompts
needed to reproduce the results. We used Claude Code (Anthropic) to help implement the
engine, tests, and pipeline.

## Contact

Group 9: Surya Chaitanya Buse and Rimpa Nandi.
