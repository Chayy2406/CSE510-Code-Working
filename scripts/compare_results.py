#!/usr/bin/env python3
import csv
import glob
import os
import sys

TIMING = {"time_ms", "time_min_ms", "time_max_ms"}
new_dir = sys.argv[1] if len(sys.argv) > 1 else "results"
ref_dir = sys.argv[2] if len(sys.argv) > 2 else "reported_results"

def load(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))

files = rows = differences = 0
for path in sorted(glob.glob(os.path.join(new_dir, "*.csv"))):
    name = os.path.basename(path)
    reference = os.path.join(ref_dir, name)
    if not os.path.exists(reference):
        continue
    new, ref = load(path), load(reference)
    diff = abs(len(new) - len(ref))
    for a, b in zip(ref, new):
        diff += sum(1 for k in a if k not in TIMING and a[k] != b.get(k))
    print(f"{name:<16}{len(new):>5} rows  {diff:>5} non-timing differences")
    files += 1
    rows += len(new)
    differences += diff

print(f"\nCompared {files} files, {rows} rows: {differences} non-timing differences")
if files == 0:
    sys.exit(1)
sys.exit(1 if differences else 0)
