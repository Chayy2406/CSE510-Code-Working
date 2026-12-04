#!/usr/bin/env python3
import argparse
import csv
import os
import statistics
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

NUMERIC_FLOAT_FIELDS = ["time_ms", "time_min_ms", "time_max_ms", "est_io", "est_out_rows",
                        "x_value", "scale", "zipf_theta", "corr"]
NUMERIC_INT_FIELDS = ["page_reads", "page_writes", "run", "ghj_overflow_partitions", "tuples_out"]

# Fallback x-axis labels for the standalone CLI path (plot_experiment's callers normally pass
# the real label from the experiment config; this covers invoking make_plots.py directly on a
# results CSV without --x-label).
KNOWN_X_LABELS = {
    "e1": "Scale factor / query",
    "e2": "Selectivity (rmin or day-window width)",
    "e3": "x",
    "e4": "x",
    "e5": "x",
    "e6": "x",
}

def load_csv_rows(path):
    with open(path, newline="") as f:
        rows = [dict(r) for r in csv.DictReader(f)]
    for r in rows:
        for field in NUMERIC_FLOAT_FIELDS:
            if r.get(field) not in (None, ""):
                try:
                    r[field] = float(r[field])
                except ValueError:
                    pass
        for field in NUMERIC_INT_FIELDS:
            if r.get(field) not in (None, ""):
                try:
                    r[field] = int(float(r[field]))
                except ValueError:
                    pass
        r["oracle_ok"] = str(r.get("oracle_ok")).lower() == "true"
    return rows

def plot_experiment(experiment, rows, x_label, figures_dir):
    os.makedirs(figures_dir, exist_ok=True)
    by_plan = {}
    for r in rows:
        by_plan.setdefault(r["plan_id"], []).append(r)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))
    for plan, plan_rows in by_plan.items():
        plan_rows = sorted(plan_rows, key=lambda r: r["x_value"])
        xs = [r["x_value"] for r in plan_rows]
        times = [r["time_ms"] for r in plan_rows]
        ios = [r["page_reads"] + r["page_writes"] for r in plan_rows]
        ax1.plot(xs, times, marker="o", label=plan)
        ax2.plot(xs, ios, marker="o", label=plan)
    ax1.set_xlabel(x_label)
    ax1.set_ylabel("Time (ms, median of repeats)")
    ax1.set_title(f"{experiment}: time vs. {x_label}")
    ax1.legend(fontsize="small")
    ax2.set_xlabel(x_label)
    ax2.set_ylabel("Page I/O (reads + writes)")
    ax2.set_title(f"{experiment}: I/O vs. {x_label}")
    ax2.legend(fontsize="small")
    fig.tight_layout()
    fig_path = os.path.join(figures_dir, f"{experiment}.png")
    fig.savefig(fig_path)
    plt.close(fig)
    print(f"Graph written to {fig_path}")

    print(f"\n{'Plan':<20}{'x':>10}{'Time (ms)':>12}{'I/O':>10}{'Est I/O':>10}{'Oracle':>8}")
    for r in sorted(rows, key=lambda r: (r["plan_id"], r["x_value"])):
        io = r["page_reads"] + r["page_writes"]
        est = f"{r['est_io']:.0f}" if r.get("est_io") not in (None, "") else "-"
        print(f"{r['plan_id']:<20}{r['x_value']:>10}{r['time_ms']:>12.2f}{io:>10}{est:>10}"
              f"{str(r['oracle_ok']):>8}")

    pairs = [(r["page_reads"] + r["page_writes"], r["est_io"]) for r in rows
             if r.get("est_io") not in (None, "", 0)]
    if pairs:
        ratio_values = [m / e for m, e in pairs]
        print(f"\nMeasured/estimated I/O ratio: min={min(ratio_values):.2f} "
              f"max={max(ratio_values):.2f} mean={statistics.mean(ratio_values):.2f}")

    by_run = {}
    for r in rows:
        by_run.setdefault(r["run"], []).append(r)
    comparable = {run: rs for run, rs in by_run.items()
                  if len(rs) > 1 and all(r.get("est_io") not in (None, "") for r in rs)}
    if comparable:
        agree = 0
        for run, rs in comparable.items():
            est_best = min(rs, key=lambda r: r["est_io"])["plan_id"]
            measured_best = min(rs, key=lambda r: r["time_ms"])["plan_id"]
            if est_best == measured_best:
                agree += 1
        print(f"Estimator's top plan == measured fastest: {agree}/{len(comparable)} points")

    return fig_path

def plot_e1_grid(rows, figures_dir):
    """E1: one panel per query (QA/QB/QC/QD), lines = plan, x = scale, log-y time."""
    os.makedirs(figures_dir, exist_ok=True)
    queries = sorted({r["query"] for r in rows})

    fig, axes = plt.subplots(2, 2, figsize=(11, 9))
    for ax, query in zip(axes.flat, queries):
        q_rows = [r for r in rows if r["query"] == query]
        by_plan = {}
        for r in q_rows:
            by_plan.setdefault(r["plan_id"], []).append(r)
        for plan, plan_rows in by_plan.items():
            plan_rows = sorted(plan_rows, key=lambda r: r["x_value"])
            xs = [r["x_value"] for r in plan_rows]
            times = [r["time_ms"] for r in plan_rows]
            ax.plot(xs, times, marker="o", label=plan, markersize=3)
        ax.set_yscale("log")
        ax.set_xlabel("Scale factor")
        ax.set_ylabel("Time (ms, log scale)")
        ax.set_title(f"{query}: time vs. scale")
        ax.legend(fontsize="x-small")
    for ax in axes.flat[len(queries):]:
        ax.axis("off")
    fig.tight_layout()
    fig_path = os.path.join(figures_dir, "e1_grid.png")
    fig.savefig(fig_path)
    plt.close(fig)
    print(f"Graph written to {fig_path}")

    fig2, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))
    for query in queries:
        q_rows = [r for r in rows if r["query"] == query]
        by_scale = {}
        for r in q_rows:
            by_scale.setdefault(r["x_value"], []).append(r)
        xs = sorted(by_scale)
        time_spread = []
        io_spread = []
        for x in xs:
            rs = by_scale[x]
            times = [r["time_ms"] for r in rs]
            ios = [r["page_reads"] + r["page_writes"] for r in rs]
            time_spread.append(max(times) / min(times) if min(times) > 0 else float("nan"))
            io_spread.append(max(ios) / min(ios) if min(ios) > 0 else float("nan"))
        ax1.plot(xs, time_spread, marker="o", label=query)
        ax2.plot(xs, io_spread, marker="o", label=query)
    ax1.set_xlabel("Scale factor")
    ax1.set_ylabel("max(time) / min(time) across plans")
    ax1.set_title("E1: time cost spread vs. scale")
    ax1.legend(fontsize="small")
    ax2.set_xlabel("Scale factor")
    ax2.set_ylabel("max(I/O) / min(I/O) across plans")
    ax2.set_title("E1: I/O cost spread vs. scale")
    ax2.legend(fontsize="small")
    fig2.tight_layout()
    fig2_path = os.path.join(figures_dir, "e1_spread.png")
    fig2.savefig(fig2_path)
    plt.close(fig2)
    print(f"Graph written to {fig2_path}")
    return fig_path, fig2_path

def plot_e2_bars(rows, figures_dir):
    """E2: grouped bars, x = selectivity value, one bar per pushdown mode, two sweep panels."""
    os.makedirs(figures_dir, exist_ok=True)
    panels = sorted({r.get("panel", "default") for r in rows})
    modes = ["off", "left", "right"]
    colors = {"off": "#888888", "left": "#1f77b4", "right": "#d62728"}

    fig, axes = plt.subplots(2, len(panels), figsize=(5.5 * len(panels), 8), squeeze=False)
    for col, panel in enumerate(panels):
        p_rows = [r for r in rows if r.get("panel", "default") == panel]
        xs = sorted({r["x_value"] for r in p_rows})
        width = 0.8 / len(modes)
        for row_idx, metric in enumerate(("time_ms", "io")):
            ax = axes[row_idx][col]
            for i, mode in enumerate(modes):
                ys = []
                for x in xs:
                    match = next((r for r in p_rows
                                  if r["x_value"] == x and r["plan_id"] == f"pushdown_{mode}"),
                                 None)
                    if match is None:
                        ys.append(0)
                    elif metric == "time_ms":
                        ys.append(match["time_ms"])
                    else:
                        ys.append(match["page_reads"] + match["page_writes"])
                offsets = [j + (i - (len(modes) - 1) / 2) * width for j in range(len(xs))]
                ax.bar(offsets, ys, width=width, label=mode, color=colors.get(mode))
            ax.set_xticks(range(len(xs)))
            ax.set_xticklabels([str(x) for x in xs])
            ax.set_xlabel(panel)
            ax.set_ylabel("Time (ms)" if metric == "time_ms" else "Page I/O (reads + writes)")
            ax.set_title(f"{panel}: {'time' if metric == 'time_ms' else 'I/O'} vs. pushdown mode",
                         fontsize=10)
            # Headroom so bars never reach the top of the panel.
            ax.set_ylim(0, ax.get_ylim()[1] * 1.15)
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, title="pushdown", loc="upper center", ncol=len(modes),
               bbox_to_anchor=(0.5, 1.0), fontsize="small")
    fig.tight_layout(pad=1.5, rect=(0, 0, 1, 0.93))
    fig_path = os.path.join(figures_dir, "e2.png")
    fig.savefig(fig_path)
    plt.close(fig)
    print(f"Graph written to {fig_path}")
    return fig_path

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", nargs="+", help="results CSV file(s), e.g. results/e1.csv")
    parser.add_argument("--x-label", default=None)
    parser.add_argument("--figures-dir", default="figures")
    args = parser.parse_args()

    ok = True
    for path in args.csv:
        rows = load_csv_rows(path)
        if not rows:
            print(f"{path}: no rows", file=sys.stderr)
            continue
        experiment = rows[0].get("experiment") or os.path.splitext(os.path.basename(path))[0]
        x_label = args.x_label or KNOWN_X_LABELS.get(experiment, f"x ({experiment})")
        print(f"=== {experiment} ({path}) ===")
        plot_experiment(experiment, rows, x_label, args.figures_dir)
        if not all(r["oracle_ok"] for r in rows):
            ok = False
        print()
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
