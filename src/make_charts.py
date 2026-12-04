"""Charts for the README / portfolio, generated from pipeline outputs.
All figures are from SYNTHETIC data and are labelled as such."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
IMG = ROOT / "docs" / "images"
NOTE = "Synthetic data — fictional company (SwiftServe Fulfilment)"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False})


def save(fig, name):
    fig.text(0.01, 0.01, NOTE, fontsize=8, color="#666")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(IMG / name, dpi=150)
    plt.close(fig)


def main():
    IMG.mkdir(parents=True, exist_ok=True)
    tva = pd.read_csv(OUT / "target_vs_actual.csv")
    branches = ["Pune", "Mumbai", "Nashik", "Nagpur", "Aurangabad"]

    # 1. On-time % vs target by branch and month
    fig, ax = plt.subplots(figsize=(9, 4.5))
    months = sorted(tva["month"].unique())
    w = 0.26
    for i, m in enumerate(months):
        sub = tva[tva["month"] == m].set_index("branch").loc[branches]
        ax.bar([x + (i - 1) * w for x in range(len(branches))], sub["actual_on_time_pct"] * 100, w, label=m)
    for x, b in enumerate(branches):
        tgt = tva[tva["branch"] == b]["target_on_time_pct"].iloc[0] * 100
        ax.hlines(tgt, x - 1.5 * w, x + 1.5 * w, colors="black", linestyles="--", linewidth=1.2)
    ax.set_xticks(range(len(branches)), branches)
    ax.set_ylabel("On-time delivery %")
    ax.set_ylim(50, 108)
    ax.set_title("On-time delivery % by branch and month (dashed line = SLA target)")
    ax.legend(title="Month", ncol=3, loc="upper center", frameon=False)
    save(fig, "on_time_vs_target.png")

    # 2. Weekly on-time trend
    wk = pd.read_csv(OUT / "weekly_mis.csv")
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for b in branches:
        s = wk[wk["branch"] == b]
        ax.plot(s["iso_week"].str[-3:], s["on_time_delivery_rate"] * 100, marker="o", ms=3, label=b)
    ax.set_ylabel("On-time delivery %")
    ax.set_title("Weekly on-time delivery % (ISO weeks, Jul–Sep 2026)")
    ax.tick_params(axis="x", rotation=45)
    ax.legend(ncol=5, fontsize=8, loc="lower left")
    save(fig, "weekly_on_time_trend.png")

    # 3. Data quality: validation + reconciliation
    log = pd.read_csv(OUT / "validation_log.csv")
    v = log[(log["step"] == "Validate") & (log["rows_affected"] > 0) & ~log["check"].str.startswith("Rows moved")]
    rs = pd.read_csv(OUT / "reconciliation_summary.csv")
    rs = rs[rs["recon_status"] != "Matched"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    axes[0].barh(v["check"].str.replace("_", " "), v["rows_affected"], color="#c0504d")
    axes[0].set_title("Validation failures (rows excluded)")
    axes[1].barh(rs["recon_status"], rs["records"], color="#4f81bd")
    axes[1].set_title("Reconciliation breaks (ops vs billing)")
    for ax in axes:
        for p in ax.patches:
            ax.text(p.get_width() + 0.5, p.get_y() + p.get_height() / 2, int(p.get_width()), va="center", fontsize=9)
    save(fig, "data_quality.png")
    print("charts saved to docs/images/")


if __name__ == "__main__":
    main()
