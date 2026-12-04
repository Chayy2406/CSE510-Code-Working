#!/usr/bin/env python3
import argparse
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

COLORS = {"bnlj": "#1f77b4", "smj": "#ff7f0e", "ghj": "#2ca02c", "inlj": "#d62728"}
SCALES = [0.02, 0.05, 0.1, 0.2, 0.3, 0.4]

def load(results, name):
    with open(os.path.join(results, name + ".csv"), newline="") as f:
        return list(csv.DictReader(f))

def save(fig, out, name):
    for ext in ("png", "pdf"):
        fig.savefig(os.path.join(out, f"{name}.{ext}"), dpi=300)
    plt.close(fig)

def figure_e1(results, out):
    rows = load(results, "e1")

    def series(query, method, order=None):
        times = []
        for scale in SCALES:
            for r in rows:
                pid = r["plan_id"]
                if (r["query"] == query and float(r["scale"]) == scale
                        and pid.split("+")[0].split(" ")[0] == method
                        and (order is None or f"({order})" in pid)):
                    times.append(float(r["time_ms"]))
        return times

    fig, ax = plt.subplots(2, 1, figsize=(3.5, 4.0))
    for m, c in COLORS.items():
        ax[0].plot(SCALES, series("QA", m), marker="o", color=c, label=m.upper())
        for order, style in (("order1", "-"), ("order2", "--")):
            ax[1].plot(SCALES, series("QB", m, order), marker="o", color=c, ls=style)
    ax[0].set_title("(a) QA: time vs. table scale")
    ax[1].set_title("(b) QB: solid = order1, dashed = order2")
    ax[0].legend(loc="upper left")
    for a in ax:
        a.set_yscale("log")
        a.set_xlabel("Scale factor")
        a.set_ylabel("Time (ms, log)")
        a.grid(alpha=.25, lw=.4)
    fig.tight_layout(pad=.4)
    save(fig, out, "report_E1")

def figure_e2(results, out):
    rows = load(results, "e2")
    fig, ax = plt.subplots(2, 1, figsize=(3.5, 3.8))
    modes = [("off", "#8c8c8c", "none"), ("left", "#1f77b4", "S-side"),
             ("right", "#d62728", "R,B-side")]
    panels = ((ax[0], "rmin", "S.rating > rmin", "(a) vary S.rating selectivity"),
              (ax[1], "day", "R.day window width (days)", "(b) vary R.day window (rmin = 4)"))
    for a, prefix, xlabel, title in panels:
        subset = [r for r in rows if r["panel"].startswith(prefix)]
        xs = sorted({float(r["x_value"]) for r in subset})
        width = 0.26
        for k, (mode, color, label) in enumerate(modes):
            ys, low, high = [], [], []
            for x in xs:
                r = next(r for r in subset
                         if float(r["x_value"]) == x and r["plan_id"] == "pushdown_" + mode)
                t = float(r["time_ms"])
                ys.append(t)
                low.append(t - float(r["time_min_ms"]))
                high.append(float(r["time_max_ms"]) - t)
            a.bar([i + (k - 1) * width for i in range(len(xs))], ys, width, color=color,
                  label=label, yerr=[low, high], error_kw={"lw": .5, "capsize": 1})
        a.set_xticks(range(len(xs)))
        a.set_xticklabels([str(int(x)) for x in xs])
        a.set_xlabel(xlabel)
        a.set_ylabel("Time (ms)")
        a.set_title(title)
        a.grid(alpha=.25, lw=.4, axis="y")
        a.set_ylim(0, a.get_ylim()[1] * 1.35)
    ax[1].legend(title="Pushdown", loc="upper left", ncol=3, fontsize=6, title_fontsize=6)
    fig.tight_layout(pad=.4)
    save(fig, out, "report_E2")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default="results")
    parser.add_argument("--out", default="figures/report")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    plt.rcParams.update({"font.size": 7, "axes.titlesize": 7.5, "axes.labelsize": 7,
                         "legend.fontsize": 6, "xtick.labelsize": 6.5, "ytick.labelsize": 6.5,
                         "lines.linewidth": 1.1, "lines.markersize": 3, "axes.linewidth": 0.6})
    figure_e1(args.results, args.out)
    figure_e2(args.results, args.out)
    print(f"Report figures written to {args.out}")

if __name__ == "__main__":
    main()
