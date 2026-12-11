"""読み × 辞書で「もしかして」を出す最小の例（標準ライブラリだけ）。

AmiVoice のハイブリッドエンジンの結果（tokens に spoken がある）と、
「読み（ひらがな）→ 正しい表記」の辞書を渡すと、読みが辞書の語に近いのに表記が違う部分を返す。
薬の名前に限らず、地名・駅名・商品名など、読みの分かる辞書なら何でも使える。

  python examples/yomi_min.py runs/rec/clean/-a-general/s11.json
"""
import json
import sys


def edit(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def hira(s):
    s = "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)
    return s.replace("ー", "")  # 長音は表記がゆれるので外す


def maybe(tokens, dictionary, max_dist=1):
    """tokens: AmiVoice の tokens。dictionary: {読み: 表記}。"""
    words = [(hira(t["spoken"]), t["written"]) for t in tokens if t.get("spoken") not in (None, "", "_")]
    out, i = [], 0
    while i < len(words):
        best = None
        for j in range(i + 1, min(i + 6, len(words) + 1)):  # 1〜5語のつながりを試す
            yomi = "".join(w[0] for w in words[i:j])
            for y, name in dictionary.items():
                d = edit(yomi, hira(y))
                if len(y) >= 6 and d <= max_dist and yomi[:1] == hira(y)[:1] and (best is None or d < best[0]):
                    best = (d, j, name)
        if best:
            heard = "".join(w[1] for w in words[i:best[1]])
            if heard != best[2]:
                out.append((heard, best[2]))
            i = best[1]
        else:
            i += 1
    return out


if __name__ == "__main__":
    res = json.load(open(sys.argv[1], encoding="utf-8"))
    tokens = [t for r in res["results"] for t in r["tokens"]]
    dictionary = {"バラシクロビル": "バラシクロビル", "ゲンタマイシン": "ゲンタマイシン", "アメナメビル": "アメナメビル"}
    for heard, name in maybe(tokens, dictionary):
        print(f"「{heard}」→ もしかして {name}")
