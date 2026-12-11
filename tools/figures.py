"""記事用の図（PNG）。runs/score/*.csv から作る。出力: docs/img/"""
import csv
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from common import ROOT  # noqa: E402

plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]
ENG = [("-a-general", "会話_汎用", "#257de0"), ("-a-medical", "会話_医療", "#f47230"),
       ("-a2-ja-general", "End to End 汎用", "#00b894")]
CONDS = [("clean", "雑音なし"), ("room15", "診察室\nSN比15dB"), ("room5", "騒がしい\nSN比5dB")]
TEXT, SUB, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
OUT = ROOT / "docs/img"


def style(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#bdbdbd")
    ax.tick_params(colors=SUB, length=0)
    ax.yaxis.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def grouped(values, title, ylabel, fname, ylim=100, fmt="{:.0f}%"):
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
    style(ax)
    w, gap = 0.26, 0.02
    for k, (eng, label, color) in enumerate(ENG):
        xs = [i + (k - 1) * (w + gap) for i in range(len(CONDS))]
        ys = [values[(c, eng)] for c, _ in CONDS]
        bars = ax.bar(xs, ys, width=w, color=color, label=label, zorder=2)
        for b, y in zip(bars, ys):
            ax.text(b.get_x() + b.get_width() / 2, y + ylim * 0.015, fmt.format(y), ha="center", va="bottom",
                    fontsize=9, color=TEXT)
    ax.set_xticks(range(len(CONDS)), [c[1] for c in CONDS], color=TEXT)
    ax.set_ylim(0, ylim * 1.08)
    ax.set_ylabel(ylabel, color=SUB)
    ax.set_title(title, loc="left", color=TEXT, fontsize=12, pad=30)
    ax.legend(frameon=False, ncol=3, loc="lower left", bbox_to_anchor=(0, 1.0), fontsize=9, labelcolor=TEXT, handlelength=1.2)
    fig.tight_layout()
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / fname)
    print(OUT / fname)


def main():
    terms = list(csv.DictReader(open(ROOT / "runs/score/terms.csv", encoding="utf-8-sig")))
    acc = defaultdict(lambda: [0, 0])
    for r in terms:
        if r["category"] == "drug":
            acc[(r["cond"], r["engine"])][0] += int(r["hit"])
            acc[(r["cond"], r["engine"])][1] += 1
    grouped({k: 100 * a / b for k, (a, b) in acc.items()},
            f"薬の名前を表記どおりに書き起こせた割合（架空の診察20本・薬{acc[('clean','-a-general')][1]}件）",
            "正解率", "drug_accuracy.png")

    lines = list(csv.DictReader(open(ROOT / "runs/score/lines.csv", encoding="utf-8-sig")))
    cer = defaultdict(lambda: [0, 0])
    for r in lines:
        if r["kind"] == "smalltalk":
            cer[(r["cond"], r["engine"])][0] += int(r["errors"])
            cer[(r["cond"], r["engine"])][1] += int(r["ref_len"])
    grouped({k: 100 * a / b for k, (a, b) in cer.items()}, "世間話の行の文字誤り率（低いほどよい）",
            "文字誤り率", "smalltalk_cer.png", ylim=25, fmt="{:.1f}%")


if __name__ == "__main__":
    main()
