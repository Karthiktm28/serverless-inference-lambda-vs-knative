import argparse
import csv
from collections import defaultdict

import matplotlib.pyplot as plt


def percentile(data, p):
    data = sorted(data)
    k = (len(data) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(data) - 1)
    return data[lo] + (data[hi] - data[lo]) * (k - lo)


def load(path):
    groups = defaultdict(list)
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            if row["status"] == "200":
                groups[row["type"]].append(float(row["latency_ms"]))
    return {
        kind: {"n": len(values), "p50": percentile(values, 50), "p95": percentile(values, 95)}
        for kind, values in groups.items()
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--knative", default="benchmarks/knative_results.csv")
    ap.add_argument("--lambda-csv", default="benchmarks/lambda_results.csv")
    ap.add_argument("--chart", default="benchmarks/comparison_chart.png")
    args = ap.parse_args()

    data = {
        "Knative": load(args.knative),
        "Lambda": load(args.lambda_csv),
    }

    print(f"{'platform':<8} {'cold n':>6} {'cold p50':>9} {'warm n':>6} {'warm p50':>9} {'penalty':>9}")
    penalties = []
    for name, stats in data.items():
        penalty = stats["cold"]["p50"] - stats["warm"]["p50"]
        penalties.append(penalty)
        print(
            f"{name:<8} {stats['cold']['n']:>6} {stats['cold']['p50']:>9.1f} "
            f"{stats['warm']['n']:>6} {stats['warm']['p50']:>9.1f} {penalty:>9.1f}"
        )

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.8))

    categories = ["cold p50", "cold p95", "warm p50", "warm p95"]
    width = 0.38
    for i, (name, stats) in enumerate(data.items()):
        values = [
            stats["cold"]["p50"],
            stats["cold"]["p95"],
            stats["warm"]["p50"],
            stats["warm"]["p95"],
        ]
        positions = [x + (i - 0.5) * width for x in range(len(categories))]
        bars = ax1.bar(positions, values, width, label=name)
        ax1.bar_label(bars, fmt="%.0f", fontsize=8)
    ax1.set_xticks(range(len(categories)))
    ax1.set_xticklabels(categories)
    ax1.set_ylabel("Latency (ms)")
    ax1.set_title("Latency by platform")
    ax1.legend()

    bars = ax2.bar(list(data.keys()), penalties, color=["tab:blue", "tab:orange"])
    ax2.bar_label(bars, fmt="%.0f")
    ax2.set_ylabel("Cold p50 minus warm p50 (ms)")
    ax2.set_title("Cold-start penalty")

    fig.text(
        0.5,
        0.01,
        "Knative: Minikube on a laptop, local tunnel. Lambda: over the internet via API Gateway. "
        "Compare the penalty, not the raw latency.",
        ha="center",
        fontsize=8,
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(args.chart, dpi=150)
    print(f"Chart saved to {args.chart}")


if __name__ == "__main__":
    main()