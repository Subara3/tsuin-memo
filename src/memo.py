"""通院メモ: 診察の録音を、家族に送れるメモにする。

  python src/memo.py 録音.wav                 # AmiVoice(医療エンジン, ログ保存なし) → メモ
  python src/memo.py --json 認識結果.json      # 認識済みの結果から

流れ
  1. AmiVoice 会話_医療（-a-medical）で認識。単語ごとの表記・時刻・confidence を受け取る
  2. 薬の名前らしいのに厚労省の薬価リストにない語と、confidence の低い語に印を付ける
  3. 印付きの文字起こしを Claude に渡し、薬・次回・注意をまとめる。印の付いた語は「要確認」として残す
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import drugdict  # noqa: E402
from common import amivoice_recognize  # noqa: E402

LOW_CONF = 0.6
KATA = re.compile(r"^[ァ-ヶー・]{3,}$")
# 薬の話をしている目印（この近くのカタカナ語を薬の候補とみなす）
DRUG_CUE = re.compile(r"(mg|ミリ|μg|錠|カプセル|包|吸入|点眼|貼|塗|飲|服|処方|お薬|薬|注射|単位|商品名|ジェネリック)")
# 薬ではないのによく出るカタカナ語（候補から外す）
NOT_DRUG = {"カメラ", "エコー", "リハビリ", "レントゲン", "カルテ", "クリニック", "センター", "シート", "カード",
            "テープ", "パッチ", "ペン", "インスリン", "ジェネリック", "サプリ", "サプリメント", "ポリープ", "コレステロール",
            "カロリー", "マーク", "ストレス", "スポーツ", "ウォーキング", "トイレ", "ベッド", "タイミング", "ペース", "チェック", "サラサラ", "ドロドロ", "ヒヤヒヤ", "ドキドキ", "フラフラ", "クラクラ", "ズキズキ", "チクチク", "ムカムカ", "ゴロゴロ"}


def tokens_of(res: dict) -> list[dict]:
    out = []
    for r in res.get("results", []):
        for t in r.get("tokens", []):
            if t.get("starttime") is None:
                continue
            out.append({"w": t["written"], "s": t["starttime"] / 1000, "e": t["endtime"] / 1000,
                        "c": float(t.get("confidence", 1.0))})
    return out


def merge_katakana(toks: list[dict]) -> list[dict]:
    """連続するカタカナの単語を1語にまとめる（「アピ」「キサバン」→「アピキサバン」）。"""
    out: list[dict] = []
    for t in toks:
        w = unicodedata.normalize("NFKC", t["w"])
        if out and KATA.match(w) and KATA.match(out[-1]["w"]) and t["s"] - out[-1]["e"] < 0.15:
            p = out[-1]
            out[-1] = {"w": p["w"] + w, "s": p["s"], "e": t["e"], "c": min(p["c"], t["c"])}
        else:
            out.append({**t, "w": w})
    return out


def flag(toks: list[dict], low_conf: float = LOW_CONF, use_dict: bool = True) -> list[dict]:
    """各語に flag を付ける: 'unknown_drug'（薬の文脈にあるのに辞書にない）/ 'low_conf' / None"""
    toks = merge_katakana(toks)
    for i, t in enumerate(toks):
        t["flag"] = None
        w = t["w"]
        if use_dict and KATA.match(w) and w not in NOT_DRUG and not drugdict.is_known(w):
            ctx = "".join(x["w"] for x in toks[max(0, i - 4): i + 6])
            if DRUG_CUE.search(ctx):
                t["flag"] = "unknown_drug"
                continue
        if t["c"] < low_conf and len(w) >= 2:
            t["flag"] = "low_conf"
    return toks


def marked_text(toks: list[dict], sugs: list[dict] | None = None) -> str:
    """印付きの文字起こし。

    ⟦語?⟧              聞き取りに自信がない語、または薬らしいのに薬価リストにない語
    ⟦語?→薬の名前⟧     読みが薬価リストの薬の名前に近い部分（yomi.find の結果）
    発話の切れ目（0.6秒以上の間）で改行。
    """
    sugs = sugs or []
    out, prev_e, done = [], None, set()
    for t in toks:
        if prev_e is not None and t["s"] - prev_e > 0.6:
            out.append("\n")
        prev_e = t["e"]
        mid = (t["s"] + t["e"]) / 2
        hit = next((k for k, g in enumerate(sugs) if g["start"] - 0.01 <= mid <= g["end"] + 0.01), None)
        if hit is not None:
            if hit not in done:
                out.append(f"⟦{sugs[hit]['heard']}?→{sugs[hit]['suggest']}⟧")
                done.add(hit)
            continue
        out.append(f"⟦{t['w']}?⟧" if t["flag"] else t["w"])
    return "".join(out)


MEMO_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "meds": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "status": {"type": "string", "enum": ["新しく開始", "続ける", "量や飲み方が変わる", "やめる", "不明"]},
                    "how": {"type": "string"},
                    "needs_check": {"type": "boolean"},
                    "check_reason": {"type": "string"},
                },
                "required": ["name", "status", "how", "needs_check", "check_reason"],
                "additionalProperties": False,
            },
        },
        "next": {"type": "array", "items": {"type": "string"}},
        "cautions": {"type": "array", "items": {"type": "string"}},
        "ask_next_time": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["summary", "meds", "next", "cautions", "ask_next_time"],
    "additionalProperties": False,
}

MEMO_PROMPT = """これは外来の診察の録音を音声認識で文字にしたものです。患者本人と、付き添えなかった家族が読むメモを作ってください。

文字起こしの中の印の意味:
- ⟦語?⟧ は、聞き取りに自信がない語、または薬の名前のように聞こえるのに国の薬の一覧にない語
- ⟦語?→名前⟧ は、その部分の読みが国の薬の一覧にある「名前」に近いという意味（候補であって確定ではない）

守ること:
- 印の付いた薬は、推測で正しい名前に直さないでください。→ の候補があれば「候補名（「聞こえた語」と聞こえた）」の形で書き、なければ聞こえたとおりに書きます。どちらも needs_check を true にして、check_reason に「お薬手帳か薬局の説明書で名前を確認」のように書いてください
- name に ⟦ ⟧ や ? の記号は残さないでください
- ⟦⟧ の付いていない薬でも、量や飲み方が文字起こしからはっきりしないものは needs_check を true にしてください
- 文字起こしにないことは書かないでください。医学的な助言も足さないでください

summary は2〜3文。今日わかったことを、むずかしい言葉は言いかえて。
meds は今日の話に出た薬すべて。how は「1日1回 朝食後に1錠」のように。
next は次の受診・検査の予定。cautions は生活の注意や、すぐ連絡すべき症状。
ask_next_time は、文字起こしからは分からなかったので次回か薬局で聞いたほうがいいこと（なければ空）。

--- 文字起こし ---
{text}
"""


def make_memo(toks: list[dict], sugs: list[dict] | None = None) -> dict:
    from llm import ask_json

    return ask_json(MEMO_PROMPT.format(text=marked_text(toks, sugs)), MEMO_SCHEMA, effort="medium")


def render_line(m: dict) -> str:
    """家族のLINEにそのまま貼れる文面。"""
    L = ["【今日の通院メモ】", m["summary"], "", "■お薬"]
    for x in m["meds"]:
        mark = "⚠️要確認 " if x["needs_check"] else ""
        L.append(f"・{mark}{x['name']}（{x['status']}）{x['how']}")
        if x["needs_check"] and x["check_reason"]:
            L.append(f"　→ {x['check_reason']}")
    if m["next"]:
        L += ["", "■次の予定"] + [f"・{x}" for x in m["next"]]
    if m["cautions"]:
        L += ["", "■気をつけること"] + [f"・{x}" for x in m["cautions"]]
    if m["ask_next_time"]:
        L += ["", "■次に聞くこと"] + [f"・{x}" for x in m["ask_next_time"]]
    L += ["", "※音声認識と自動要約で作ったメモです。薬の名前と量は、お薬手帳・薬局の説明書で確かめてください。"]
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--json", action="store_true", help="src が認識結果のJSON")
    ap.add_argument("--marked-only", action="store_true")
    a = ap.parse_args()
    res = json.loads(Path(a.src).read_text(encoding="utf-8")) if a.json else amivoice_recognize(Path(a.src), "-a-medical")
    import yomi

    toks = flag(tokens_of(res))
    sugs = yomi.find(yomi.raw_tokens(res))
    print(marked_text(toks, sugs))
    if not a.marked_only:
        m = make_memo(toks, sugs)
        print("\n" + "=" * 40 + "\n" + render_line(m))
