"""採点。

自作の診察会話（clean/room15/room5）:
  - 用語の正解率: 台本の terms（drug/disease/test/dose/date）が、その行の時間帯の認識結果に表記どおり出たか
  - 行ごとの文字誤り率（CER）: 医療の行と世間話の行に分けて集計
harari（患者説明の独白）:
  - critical_entities の正解率、全体のCER

出力: runs/score/terms.csv, lines.csv, harari.csv と、標準出力に集計表
"""
import csv
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from common import ROOT  # noqa: E402

ENGINES = ["-a-general", "-a-medical", "-a2-ja-general"]
CONDS = ["clean", "room15", "room5"]
OUT = ROOT / "runs/score"

KNUM = {"〇": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
UNITS = [("マイクログラム", "μg"), ("ミリグラム", "mg"), ("ミリリットル", "ml"), ("グラム", "g"),
         ("キログラム", "kg"), ("センチ", "cm"), ("ミリ", "mm"), ("パーセント", "%"), ("リットル", "l")]
# 同じ語の表記ゆれ（正解・認識結果の両方にかけて、表記の違いを誤りに数えない）
SAME = [("ヶ月", "か月"), ("カ月", "か月"), ("ケ月", "か月"), ("ヵ月", "か月"), ("箇月", "か月"), ("癌", "がん"),
        ("水疱瘡", "水ぼうそう"), ("眩暈", "めまい"), ("骨粗鬆症", "骨粗しょう症"), ("鬱", "うつ"), ("痺れ", "しびれ"),
        ("浮腫み", "むくみ"), ("膵", "すい"), ("嚥下", "えん下"), ("褥瘡", "床ずれ")]


def kanji_num(s: str) -> str:
    """単純な漢数字（十・百まで）をアラビア数字に。両方に同じ変換をかけるので完全でなくてよい。"""
    def conv(m):
        t = m.group(0)
        if all(c in KNUM for c in t):
            return "".join(str(KNUM[c]) for c in t)
        n, cur = 0, 0
        for c in t:
            if c in KNUM:
                cur = KNUM[c]
            elif c == "十":
                n += (cur or 1) * 10; cur = 0
            elif c == "百":
                n += (cur or 1) * 100; cur = 0
        return str(n + cur)
    return re.sub(r"[〇一二三四五六七八九十百]+(?=[日回錠週か月ヶ年時分秒才歳度番枚本粒滴mgμ%.０-９0-9]|$)", conv, s)


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    for a, b in SAME + UNITS:
        s = s.replace(a, b)
    s = kanji_num(s)
    s = s.lower()
    s = re.sub(r"[\s、。,.，．・?？!！「」『』()（）:：;；…ー〜~\-]", "", s)  # 長音も外す（表記ゆれ対策）
    return s


def edit(a: str, b: str) -> int:
    if not a:
        return len(b)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def tokens(res: dict):
    out = []
    for r in res.get("results", []):
        for t in r.get("tokens", []):
            if t.get("starttime") is None:
                continue
            out.append((t["starttime"] / 1000, t["endtime"] / 1000, t["written"], t.get("confidence", 1.0)))
    return out


def window_text(toks, a: float, b: float) -> str:
    return "".join(w for s, e, w, _ in toks if a <= (s + e) / 2 <= b)


def score_dialogues(term_rows, line_rows):
    for cond in CONDS:
        for eng in ENGINES:
            for sp in sorted((ROOT / "data/scripts").glob("s*.json")):
                rp = ROOT / "runs/rec" / cond / eng / f"{sp.stem}.json"
                if not rp.exists():
                    continue
                sc = json.loads(sp.read_text(encoding="utf-8"))
                tm = json.loads((ROOT / "data/timing" / f"{sp.stem}.json").read_text(encoding="utf-8"))
                toks = tokens(json.loads(rp.read_text(encoding="utf-8")))
                lt = {x["line"]: x for x in tm["lines"]}
                for i, ln in enumerate(sc["lines"]):
                    a, b = lt[i]["start"] - 0.2, lt[i]["end"] + 0.2
                    hyp = norm(window_text(toks, a, b))
                    ref = norm(ln["text"])
                    line_rows.append(dict(cond=cond, engine=eng, scene=sc["id"], line=i, kind=ln["kind"],
                                          speaker=ln["speaker"], ref_len=len(ref), errors=edit(ref, hyp),
                                          ref=ln["text"], hyp=window_text(toks, a, b)))
                for t in sc["terms"]:
                    i = t["line"]
                    a, b = lt[i]["start"] - 0.2, lt[i]["end"] + 0.2
                    raw = window_text(toks, a, b)
                    hit = norm(t["surface"]) in norm(raw)
                    term_rows.append(dict(cond=cond, engine=eng, scene=sc["id"], line=i, category=t["category"],
                                          surface=t["surface"], hit=int(hit), hyp_line=raw))


def score_harari(rows):
    meta = {r["audio_id"]: r for r in csv.DictReader(open(ROOT / "data/harari/picked.csv", encoding="utf-8"))}
    for eng in ENGINES:
        for aid, m in meta.items():
            rp = ROOT / "runs/rec/harari" / eng / f"{aid}.json"
            if not rp.exists():
                continue
            res = json.loads(rp.read_text(encoding="utf-8"))
            hyp_raw = "".join(w for _, _, w, _ in tokens(res))
            hyp, ref = norm(hyp_raw), norm(m["reference_text"])
            ents = [e for e in m["critical_entities"].split("|") if e]
            hits = [int(norm(e) in hyp) for e in ents]
            rows.append(dict(engine=eng, audio_id=aid, category=m["category"], ref_len=len(ref),
                             errors=edit(ref, hyp), ent_total=len(ents), ent_hit=sum(hits),
                             missed="|".join(e for e, h in zip(ents, hits) if not h), hyp=hyp_raw))


def write(rows, name):
    if not rows:
        return
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / name, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)


def pct(n, d):
    return f"{100 * n / d:5.1f}%" if d else "   - "


if __name__ == "__main__":
    term_rows, line_rows, har = [], [], []
    score_dialogues(term_rows, line_rows)
    score_harari(har)
    write(term_rows, "terms.csv"); write(line_rows, "lines.csv"); write(har, "harari.csv")

    cats = ["drug", "disease", "test", "dose", "date"]
    print("\n## 用語の正解率（自作の診察会話）")
    print("cond    engine          " + " ".join(f"{c:>7}" for c in cats) + "   all")
    for cond in CONDS:
        for eng in ENGINES:
            rs = [r for r in term_rows if r["cond"] == cond and r["engine"] == eng]
            if not rs:
                continue
            cells = []
            for c in cats:
                x = [r["hit"] for r in rs if r["category"] == c]
                cells.append(pct(sum(x), len(x)))
            print(f"{cond:7} {eng:15} " + "  ".join(cells) + "  " + pct(sum(r["hit"] for r in rs), len(rs)))

    print("\n## 行ごとの文字誤り率 CER（医療の行 / 世間話の行）")
    for cond in CONDS:
        for eng in ENGINES:
            rs = [r for r in line_rows if r["cond"] == cond and r["engine"] == eng]
            if not rs:
                continue
            agg = defaultdict(lambda: [0, 0])
            for r in rs:
                agg[r["kind"]][0] += r["errors"]; agg[r["kind"]][1] += r["ref_len"]
            print(f"{cond:7} {eng:15} medical {pct(*agg['medical'])}   smalltalk {pct(*agg['smalltalk'])}")

    print("\n## harari 患者説明（93本）")
    for eng in ENGINES:
        rs = [r for r in har if r["engine"] == eng]
        if rs:
            print(f"{eng:15} CER {pct(sum(r['errors'] for r in rs), sum(r['ref_len'] for r in rs))}"
                  f"   重要語 {pct(sum(r['ent_hit'] for r in rs), sum(r['ent_total'] for r in rs))}  (n={len(rs)})")
