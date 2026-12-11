"""厚労省の薬価基準収載品目リストから「口頭で言う薬の名前」の辞書を作る。

出典: 厚生労働省「薬価基準収載品目リスト及び後発医薬品に関する情報について」
      https://www.mhlw.go.jp/topics/2026/04/tp20260401-01.html （令和8年12月適用版を加工）

  成分名「アムロジピンベシル酸塩」→ アムロジピン, アムロジピンベシル酸塩
  品名「ノルバスクOD錠5mg」      → ノルバスク
"""
from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data/yakka"
CACHE = SRC / "drug_names.json"

SALTS = ["ベシル酸塩", "塩酸塩", "臭化水素酸塩", "硫酸塩", "マレイン酸塩", "酒石酸塩", "メシル酸塩", "フマル酸塩",
         "クエン酸塩", "リン酸塩", "酢酸塩", "ナトリウム水和物", "カルシウム水和物", "水和物", "ナトリウム", "カリウム",
         "カルシウム", "マグネシウム", "エステル", "トシル酸塩", "コハク酸塩", "乳酸塩", "硝酸塩", "プロピオン酸エステル"]
FORMS = ["OD錠", "口腔内崩壊錠", "徐放錠", "腸溶錠", "チュアブル錠", "フィルム", "錠", "カプセル", "細粒", "顆粒", "散",
         "ドライシロップ", "シロップ", "内用液", "液", "ゼリー", "テープ", "パップ", "貼付剤", "パッチ", "軟膏", "クリーム",
         "ローション", "ゲル", "点眼液", "点眼", "点鼻液", "吸入", "エアゾール", "坐剤", "注射液", "注", "キット", "ペン",
         "シリンジ", "配合", "外用", "経皮吸収型製剤", "ミニ", "ブリーズヘラー", "エリプタ", "レスピマット", "タービュヘイラー"]


LEAD = re.compile(r"[ァ-ヶー]{3,}")


def _stem(name: str) -> str:
    s = unicodedata.normalize("NFKC", name)
    s = re.sub(r"「.*?」", "", s)
    s = re.sub(r"[0-9.]+\s*(mg|μg|g|mL|ml|%|単位|万単位).*$", "", s)
    s = re.sub(r"[0-9.]+.*$", "", s)
    changed = True
    while changed:
        changed = False
        for f in FORMS:
            if s.endswith(f) and len(s) > len(f) + 1:
                s, changed = s[: -len(f)], True
    return s.strip()


def build() -> list[str]:
    import openpyxl

    names: set[str] = set()
    for x in sorted(SRC.glob("tp*.xlsx")):
        ws = openpyxl.load_workbook(x, read_only=True).active
        for i, r in enumerate(ws.iter_rows(values_only=True)):
            if i == 0 or not r[2]:
                continue
            seibun = unicodedata.normalize("NFKC", str(r[2]))
            names.add(seibun)
            base = seibun
            changed = True
            while changed:  # 塩・水和物を繰り返し外す（クエン酸塩水和物 など）
                changed = False
                for salt in SALTS + ["臭化物", "クエン酸", "二ナトリウム"]:
                    if base.endswith(salt) and len(base) > len(salt) + 1:
                        base, changed = base[: -len(salt)], True
            names.add(base)
            for part in re.split(r"[・ ]", seibun):
                names.add(part)
            hin = unicodedata.normalize("NFKC", str(r[7] or ""))
            names.add(_stem(hin))
            for x in (seibun, hin):  # 先頭のカタカナ部分（ハルナールD錠 → ハルナール）
                m = LEAD.match(x)
                if m:
                    names.add(m.group(0))
    names = {n for n in names if len(n) >= 2}
    out = sorted(names)
    CACHE.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


@lru_cache
def names() -> frozenset[str]:
    if not CACHE.exists():
        build()
    return frozenset(json.loads(CACHE.read_text(encoding="utf-8")))


KATA = re.compile(r"[ァ-ヶー]{3,}")


@lru_cache
def _sorted() -> list[str]:
    return sorted(names())


def is_known(word: str) -> bool:
    """辞書にあるか。前方一致も認める（「アデホス」→「アデホスコーワ」、「ロキソニンテープ」→「ロキソニン」）。"""


    w = unicodedata.normalize("NFKC", word)
    if w in names():
        return True
    if len(w) < 4:
        return False
    # 辞書の名前のあとに剤形などが付いた形だけ認める（途中で切れた「アピキサバ」は認めない）
    return any(w[:k] in names() for k in range(4, len(w)))


if __name__ == "__main__":
    out = build()
    print(len(out), "names")
    for w in ["アムロジピン", "ノルバスク", "エリキュース", "アピキサバン", "リバスタッチ", "ランタス", "ロキソニン", "アノーロ"]:
        print(w, w in names())
