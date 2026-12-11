"""記事用の図（2）。
  yomi_example.png   「ばらし黒ビール」: confidence は高いが、読みは薬の名前に近い
  conf_hist.png      正しく認識できた世間話の単語の confidence の分布（エンジン別）
"""
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from common import ROOT  # noqa: E402

plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]
TEXT, SUB, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
SHU, KON = "#c8442f", "#24476b"
OUT = ROOT / "docs/img"


def toks(p):
    return [t for r in json.loads(Path(p).read_text(encoding="utf-8"))["results"] for t in r["tokens"]]


def yomi_example():
    t = toks(ROOT / "runs/rec/clean/-a-general/s11.json")
    i = next(k for k, x in enumerate(t) if x["written"] == "ばらし")
    seg = t[i - 2: i + 4]
    fig, ax = plt.subplots(figsize=(8.4, 3.9), dpi=150)
    ax.set_xlim(0, 10); ax.set_ylim(0, 5.4); ax.axis("off")
    ax.text(0.1, 5.1, "先生が言ったのは「それはバラシクロビルですね」", color=TEXT, fontsize=12, va="top")
    x = 0.3
    w_unit = 1.45
    xs = []
    for k, tk in enumerate(seg):
        drug = i <= i - 2 + k <= i + 2
        col = SHU if drug else "#9aa3ab"
        ax.add_patch(plt.Rectangle((x, 3.0), w_unit - 0.12, 0.9, fc="#fff", ec=col, lw=1.6))
        ax.text(x + (w_unit - 0.12) / 2, 3.45, tk["written"], ha="center", va="center", fontsize=13,
                color=SHU if drug else TEXT)
        ax.text(x + (w_unit - 0.12) / 2, 2.62, tk.get("spoken", ""), ha="center", va="center", fontsize=10.5, color=KON)
        # confidence バー
        c = tk["confidence"]
        ax.add_patch(plt.Rectangle((x, 2.05), (w_unit - 0.12), 0.18, fc="#ececec", ec="none"))
        ax.add_patch(plt.Rectangle((x, 2.05), (w_unit - 0.12) * c, 0.18, fc=SUB, ec="none"))
        ax.text(x + (w_unit - 0.12) / 2, 1.78, f"conf {c:.2f}", ha="center", va="center", fontsize=9, color=SUB)
        xs.append(x)
        x += w_unit
    ax.text(0.1, 4.25, "表記（written）", fontsize=9, color=SUB)
    ax.text(0.1, 2.85, "", fontsize=9)
    # 読みの照合
    x0, x1 = xs[2], xs[4] + w_unit - 0.12
    ax.annotate("", xy=(x0, 1.3), xytext=(x1, 1.3), arrowprops=dict(arrowstyle="-", color=KON, lw=1.4))
    ax.text((x0 + x1) / 2, 0.95, "読みをつなぐ「ばらしくろびーる」 ≒ 薬価リストの「バラシクロビル」（長音を除けば一致）",
            ha="center", va="center", fontsize=10.5, color=KON)
    ax.text((x0 + x1) / 2, 0.35, "→ もしかして バラシクロビル", ha="center", va="center", fontsize=13, color=KON,
            fontweight="bold")
    ax.text(9.9, 4.25, "confidence は 0.86〜1.0。自信満々に間違えている", ha="right", fontsize=9.5, color=SHU)
    fig.tight_layout()
    fig.savefig(OUT / "yomi_example.png")
    print(OUT / "yomi_example.png")


def conf_hist():
    import csv
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from score import norm  # noqa: E402

    engines = [("-a-general", "会話_汎用", "#257de0"), ("-a-medical", "会話_医療", "#f47230"),
               ("-a2-ja-general", "End to End 汎用", "#00b894")]
    fig, axes = plt.subplots(1, 3, figsize=(9, 3.2), dpi=150, sharey=True)
    bins = np.linspace(0, 1, 21)
    for ax, (eng, label, color) in zip(axes, engines):
        vals = []
        for sp in sorted((ROOT / "data/scripts").glob("s*.json")):
            sc = json.loads(sp.read_text(encoding="utf-8"))
            tm = json.loads((ROOT / "data/timing" / f"{sp.stem}.json").read_text(encoding="utf-8"))
            tk = toks(ROOT / f"runs/rec/clean/{eng}/{sp.stem}.json")
            for ln, lt in zip(sc["lines"], tm["lines"]):
                if ln["kind"] != "smalltalk":
                    continue
                ref = norm(ln["text"])
                for x in tk:
                    m = (x["starttime"] + x["endtime"]) / 2000
                    w = norm(x["written"])
                    if lt["start"] - 0.2 <= m <= lt["end"] + 0.2 and len(w) >= 2 and w in ref:
                        vals.append(x["confidence"])
        vals = np.array(vals)
        ax.hist(vals, bins=bins, color=color, weights=np.ones_like(vals) / len(vals) * 100, rwidth=0.88)
        below = 100 * np.mean(vals < 0.7)
        ax.axvline(0.7, color=SUB, lw=1, ls="--")
        ax.set_title(f"{label}\n0.7未満 {below:.0f}%", fontsize=10, color=TEXT)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.tick_params(colors=SUB, length=0)
        ax.yaxis.grid(True, color=GRID); ax.set_axisbelow(True)
        ax.set_xlabel("confidence", color=SUB, fontsize=9)
    axes[0].set_ylabel("単語の割合（%）", color=SUB)
    fig.suptitle("正しく認識できた世間話の単語の confidence（雑音なし）", x=0.02, ha="left", color=TEXT, fontsize=11)
    fig.tight_layout()
    fig.savefig(OUT / "conf_hist.png")
    print(OUT / "conf_hist.png")


if __name__ == "__main__":
    yomi_example()
    conf_hist()
