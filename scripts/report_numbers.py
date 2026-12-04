#!/usr/bin/env python3
import collections
import csv
import os
import statistics
import sys

RESULTS = sys.argv[1] if len(sys.argv) > 1 else "results"

def load(name):
    with open(os.path.join(RESULTS, name + ".csv"), newline="") as f:
        return list(csv.DictReader(f))

def io(r):
    return int(r["page_reads"]) + int(r["page_writes"])

def ms(r):
    return float(r["time_ms"])

def method(r):
    if r["plan_id"].startswith("pushdown"):
        return "bnlj"
    return r["plan_id"].split("+")[0].split("_")[0].split(" ")[0]

data = {e: load(e) for e in ("e1", "e2", "e3", "e4", "e5", "e6")}

print(f"Results directory: {RESULTS}")
every = [r for rows in data.values() for r in rows]
print(f"E1-E6 rows: {len(every)}; all match SQLite oracle: "
      f"{all(r['oracle_ok'] == 'True' for r in every)}; empty results: "
      f"{sum(r['tuples_out'] == '0' for r in every)}")

print("\n== Measured / estimated page I/O (QA and QB rows of E1-E6) ==")
ratios = collections.defaultdict(list)
for rows in data.values():
    for r in rows:
        if r["est_io"]:
            ratios[method(r)].append(io(r) / float(r["est_io"]))
print(f"{'method':<7}{'runs':>6}{'within25%':>11}{'min':>8}{'median':>8}{'max':>8}")
for m in ("bnlj", "smj", "ghj", "inlj"):
    v = ratios[m]
    print(f"{m.upper():<7}{len(v):>6}{sum(abs(x - 1) <= .25 for x in v):>11}"
          f"{min(v):>8.2f}{statistics.median(v):>8.2f}{max(v):>8.2f}")
allv = [x for v in ratios.values() for x in v]
print(f"{'All':<7}{len(allv):>6}{sum(abs(x - 1) <= .25 for x in allv):>11}")

print("\n== Estimator's top-ranked plan is the measured fastest (uses timings) ==")
total_hit = total = 0
for e in ("e1", "e3", "e4", "e5"):
    groups = collections.defaultdict(list)
    for r in data[e]:
        if r["est_io"]:
            key = (r["query"], r["scale"]) if e == "e1" else r["x_value"]
            groups[key].append(r)
    hit = sum(min(g, key=lambda r: float(r["est_io"]))["plan_id"] == min(g, key=ms)["plan_id"]
              for g in groups.values())
    print(f"{e.upper()}: {hit} of {len(groups)}")
    total_hit += hit
    total += len(groups)
print(f"Total: {total_hit} of {total}")

print("\n== Estimated vs. actual output rows ==")
card = [r for e in ("e1", "e2", "e3", "e5") for r in data[e] if r["est_out_rows"]]
for order in ("order1", "order2"):
    v = [r for r in data["e1"] if r["query"] == "QB" and f"({order})" in r["plan_id"]]
    est = [float(r["est_out_rows"]) for r in v]
    act = [int(r["tuples_out"]) for r in v]
    rel = [a / b for a, b in zip(est, act)]
    print(f"E1 QB {order}: estimated {min(est):.1f}-{max(est):.1f}, actual {min(act)}-{max(act)}, "
          f"estimated/actual {min(rel):.4f}-{max(rel):.2f}")
qa = [float(r["est_out_rows"]) / int(r["tuples_out"])
      for e in ("e1", "e4", "e6") for r in data[e] if r["query"] == "QA" and r["est_out_rows"]]
print(f"QA estimated/actual: {min(qa):.2f}-{max(qa):.2f}")

print("\n== E1: slowest/fastest time and largest/smallest page I/O per query ==")
for q in ("QA", "QB", "QC", "QD"):
    t_spread, io_spread = [], []
    for scale in sorted({r["scale"] for r in data["e1"]}, key=float):
        v = [r for r in data["e1"] if r["query"] == q and r["scale"] == scale]
        t_spread.append(max(map(ms, v)) / min(map(ms, v)))
        io_spread.append(max(map(io, v)) / min(map(io, v)))
    print(f"{q}: time {min(t_spread):.1f}x-{max(t_spread):.1f}x, "
          f"page I/O up to {max(io_spread):.1f}x")
print("E1 at scale 0.4:")
for r in data["e1"]:
    if r["scale"] == "0.4" and r["query"] in ("QA", "QB"):
        print(f"  {r['query']} {r['plan_id']:<22} {ms(r):8.1f} ms  {io(r):>7} I/O")
print("E1 QA at scale 0.1, INLJ buffer hits and reads:")
for r in data["e1"]:
    if r["scale"] == "0.1" and r["query"] == "QA" and r["plan_id"].startswith("inlj"):
        print(f"  hits {r['buffer_hits']}, reads {r['page_reads']}")

print("\n== E2: pushdown (time, page I/O, output rows) ==")
for r in data["e2"]:
    print(f"{r['panel'][:4]:<5} x={r['x_value']:<4} {r['plan_id']:<15} {ms(r):6.1f} ms "
          f"{io(r):>6} I/O {r['tuples_out']:>6} rows")

for e, title in (("e3", "E3: buffer size"), ("e4", "E4: skew"), ("e5", "E5: correlation"),
                 ("e6", "E6: indexes and clustering")):
    print(f"\n== {title} ==")
    for r in data[e]:
        extra = f" est_rows={float(r['est_out_rows']):.1f}" if r["est_out_rows"] else ""
        print(f"x={r['x_value']:<5} {r['plan_id']:<22} {ms(r):7.1f} ms {io(r):>7} I/O "
              f"rows={r['tuples_out']:<6} overflow={r['ghj_overflow_partitions']}{extra}")
