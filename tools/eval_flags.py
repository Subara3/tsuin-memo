"""「要確認」の印がどれだけ役に立つかを測る。

薬の名前（terms の drug）1件ごとに、正しく認識されたかを score.py と同じ方法で判定し、
  拾えた率 = 誤認識された薬のうち、その行に印が1つでも付いた割合
  空振り率 = 正しく認識された薬のうち、薬の語そのものに印が付いた割合
  余計な印 = 世間話の行100行あたりの印の数
を出す。印の方式（辞書だけ／confidenceだけ／両方）と confidence の閾値を振る。
"""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from memo import flag, merge_katakana, tokens_of  # noqa: E402
import yomi  # noqa: E402
from score import CONDS, ENGINES, norm  # noqa: E402


def load():
    data = []
    for cond in CONDS:
        for eng in ENGINES:
            for sp in sorted((ROOT / "data/scripts").glob("s*.json")):
                rp = ROOT / "runs/rec" / cond / eng / f"{sp.stem}.json"
                sc = json.loads(sp.read_text(encoding="utf-8"))
                tm = json.loads((ROOT / "data/timing" / f"{sp.stem}.json").read_text(encoding="utf-8"))
                res = json.loads(rp.read_text(encoding="utf-8"))
                data.append((cond, eng, sc, {x["line"]: x for x in tm["lines"]}, tokens_of(res), yomi.raw_tokens(res)))
    return data


def evaluate(data, low_conf, use_dict, rows=None):
    stat = {}
    for cond, eng, sc, lt, raw, _ in data:
        toks = flag([dict(t) for t in raw], low_conf=low_conf, use_dict=use_dict)

        def in_line(i):
            a, b = lt[i]["start"] - 0.2, lt[i]["end"] + 0.2
            return [t for t in toks if a <= (t["s"] + t["e"]) / 2 <= b]

        s = stat.setdefault((cond, eng), dict(n=0, miss=0, caught=0, ok=0, false=0, small_lines=0, small_flags=0))
        for i, ln in enumerate(sc["lines"]):
            if ln["kind"] == "smalltalk":
                s["small_lines"] += 1
                s["small_flags"] += sum(1 for t in in_line(i) if t["flag"])
        for t in sc["terms"]:
            if t["category"] != "drug":
                continue
            lt_toks = in_line(t["line"])
            hit = norm(t["surface"]) in norm("".join(x["w"] for x in lt_toks))
            s["n"] += 1
            if hit:
                s["ok"] += 1
                # 薬の語そのもの（正解の表記と重なる語）に印が付いたか
                on = any(x["flag"] and len(norm(x["w"])) >= 2 and norm(x["w"]) in norm(t["surface"]) for x in lt_toks)
                s["false"] += on
            else:
                s["miss"] += 1
                caught = any(x["flag"] for x in lt_toks)
                s["caught"] += caught
                if rows is not None:
                    rows.append(dict(cond=cond, engine=eng, scene=sc["id"], drug=t["surface"], caught=int(caught),
                                     hyp="".join(f"⟦{x['w']}⟧" if x["flag"] else x["w"] for x in lt_toks)))
    return stat


def show(stat, title):
    print(f"\n### {title}")
    print("cond    engine          薬  誤認識  拾えた         空振り        世間話100行あたりの印")
    for (cond, eng), s in stat.items():
        print(f"{cond:7} {eng:15} {s['n']:4} {s['miss']:5}   {s['caught']:3} ({100*s['caught']/max(1,s['miss']):5.1f}%)"
              f"   {s['false']:3} ({100*s['false']/max(1,s['ok']):4.1f}%)   {100*s['small_flags']/max(1,s['small_lines']):6.1f}")


def eval_yomi(data):
    """読み照合: 誤認識された薬のうち、同じ行で正しい薬の名前を「もしかして」に出せた割合と、世間話の行での誤提案。"""
    print("\n### 読み照合（spoken × 薬価リスト）")
    print("cond    engine          誤認識  正しい名前を復元   別の名前を提案   世間話100行あたりの提案")
    for (cond, eng) in sorted({(d[0], d[1]) for d in data}, key=lambda x: (CONDS.index(x[0]), ENGINES.index(x[1]))):
        miss = rec = wrong = sl = sf = 0
        for c, e, sc, lt, raw, toks in data:
            if (c, e) != (cond, eng):
                continue
            sug = yomi.find(toks)
            mtoks = tokens_of({"results": [{"tokens": toks}]})

            def sug_in(i):
                a, b = lt[i]["start"] - 0.2, lt[i]["end"] + 0.2
                return [s for s in sug if a <= (s["start"] + s["end"]) / 2 <= b]

            for i, ln in enumerate(sc["lines"]):
                if ln["kind"] == "smalltalk":
                    sl += 1; sf += len(sug_in(i))
            for t in sc["terms"]:
                if t["category"] != "drug":
                    continue
                i = t["line"]
                a, b = lt[i]["start"] - 0.2, lt[i]["end"] + 0.2
                text = "".join(w for s_, e_, w, _ in [(x["s"], x["e"], x["w"], 0) for x in mtoks] if a <= (s_ + e_) / 2 <= b)
                if norm(t["surface"]) in norm(text):
                    continue
                miss += 1
                names = [norm(s["suggest"]) for s in sug_in(i)]
                if any(n == norm(t["surface"]) or norm(t["surface"]).startswith(n) or n.startswith(norm(t["surface"])) for n in names):
                    rec += 1
                elif names:
                    wrong += 1
        if eng == "-a2-ja-general":
            print(f"{cond:7} {eng:15} {miss:5}   （E2E は spoken を返さないので対象外）")
            continue
        print(f"{cond:7} {eng:15} {miss:5}   {rec:3} ({100*rec/max(1,miss):5.1f}%)      {wrong:3}            {100*sf/max(1,sl):6.1f}")


if __name__ == "__main__":
    data = load()
    rows = []
    show(evaluate(data, 0.6, True, rows), "辞書照合 + confidence<0.6（アプリの既定）")
    show(evaluate(data, -1, True), "辞書照合だけ")
    for th in (0.3, 0.5, 0.7):
        show(evaluate(data, th, False), f"confidence<{th} だけ")
    eval_yomi(data)
    out = ROOT / "runs/score/flag_misses.csv"
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
