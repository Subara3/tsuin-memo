"""読みで薬の名前を探す。

AmiVoice のハイブリッドエンジンは単語ごとに spoken（ひらがなの読み）を返す。
表記が「ばらし黒ビール」に化けても、読み「ばらしくろびーる」は薬の名前「バラシクロビル」に近い。
認識結果の読みをつないだ列の中から、薬価リストの薬の名前（カタカナ）の読みに近い部分を探し、
表記が薬の名前になっていなければ「もしかして」の候補として返す。

End to End エンジンは spoken を返さないので、この方法は使えない。
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

import drugdict

KATA_ONLY = re.compile(r"^[ァ-ヶー]+$")


def to_hira(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)
    s = s.replace("ゔ", "ぶ").replace("ー", "")  # 長音は認識結果でも表記がゆれるので外す
    return re.sub(r"[^ぁ-ゖ]", "", s)


@lru_cache
def index() -> dict[str, list[tuple[str, str]]]:
    """読みの先頭1文字 → [(読み, 薬の名前)]。読み4文字以上のカタカナ名だけ。"""
    idx: dict[str, list[tuple[str, str]]] = {}
    for n in drugdict.names():
        if not KATA_ONLY.match(n):
            continue
        y = to_hira(n)
        if len(y) < 4:
            continue
        idx.setdefault(y[0], []).append((y, n))
        idx.setdefault("+" + y[1:3], []).append((y, n))  # 先頭の1文字を聞き違えた場合用（「匹サヴァン」）
    return idx


def edit(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def allowed(n: int) -> int:
    return 0 if n < 6 else 1 if n < 9 else 2


def find(tokens: list[dict]) -> list[dict]:
    """tokens: AmiVoice の tokens（written, spoken, starttime, endtime）。

    返り値: [{heard, suggest, start, end, dist}]  heard は該当部分の表記
    """
    chars, owner = [], []
    for k, t in enumerate(tokens):
        y = to_hira(t.get("spoken") or "")
        if t.get("spoken") in (None, "", "_"):
            continue
        chars.append(y)
        owner += [k] * len(y)
    stream = "".join(chars)
    found = []
    i = 0
    while i < len(stream):
        best = None
        cands = index().get(stream[i], []) + index().get("+" + stream[i: i + 2], [])
        for y, name in cands:
            L = len(y)
            for span in (L - 1, L, L + 1):
                if span < 4 or i + span > len(stream):
                    continue
                d = edit(stream[i: i + span], y)
                if d <= allowed(L) and (best is None or (d, -L) < (best[0], -best[3])):
                    best = (d, name, span, L)
        if best:
            d, name, span, _ = best
            k0, k1 = owner[i], owner[i + span - 1]
            # 単語の途中から始まる・途中で終わる一致は、別の語の一部なので捨てる
            starts_clean = i == 0 or owner[i - 1] != k0
            ends_clean = i + span == len(stream) or owner[i + span] != k1
            heard = "".join(tokens[k]["written"] for k in range(k0, k1 + 1))
            # 認識器が普通の単語として出したもの（「先週」「体操」）や、数字・句読点を含むものは捨てる
            single_word = k0 == k1 and re.fullmatch(r"[一-龥々]+", heard)
            noisy = re.search(r"[0-9０-９、。,.?？!！]", heard)
            if starts_clean and ends_clean and not single_word and not noisy:
                if unicodedata.normalize("NFKC", heard) != name and not drugdict.is_known(heard):
                    found.append(dict(heard=heard, suggest=name, dist=d,
                                      start=tokens[k0]["starttime"] / 1000, end=tokens[k1]["endtime"] / 1000))
                i += span
                continue
        i += 1
    return found


def raw_tokens(res: dict) -> list[dict]:
    return [t for r in res.get("results", []) for t in r.get("tokens", []) if t.get("starttime") is not None]


if __name__ == "__main__":
    import json
    import sys

    res = json.loads(open(sys.argv[1], encoding="utf-8").read())
    for f in find(raw_tokens(res)):
        print(f"{f['start']:7.2f}  「{f['heard']}」 → もしかして {f['suggest']}  (読みの差 {f['dist']})")
