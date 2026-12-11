"""架空の診察台本を生成する。

医師が高齢の患者と付き添いの家族に、病状・薬・検査・次回受診を説明する場面。
評価用に、台本の中の医療用語（薬・病名・検査）と、数字（用量・日付）に正解ラベルを付ける。
世間話の行も混ぜ、医療エンジンが日常会話で悪くならないかも測れるようにする。

  python tools/gen_scripts.py            # 全場面
  python tools/gen_scripts.py s01 s02    # 指定場面だけ作り直す
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from common import ROOT  # noqa: E402
from llm import ask_json  # noqa: E402

OUT = ROOT / "data/scripts"

SCENES = [
    ("s01", "一般内科", "高血圧と脂質異常症。降圧薬の追加"),
    ("s02", "糖尿病内科", "2型糖尿病。HbA1cが上がったので薬を変える"),
    ("s03", "循環器内科", "心房細動。抗凝固薬の飲み方と出血の注意"),
    ("s04", "消化器内科", "逆流性食道炎の疑い。胃カメラの予約"),
    ("s05", "整形外科", "腰部脊柱管狭窄症。痛み止めとリハビリ"),
    ("s06", "眼科", "白内障の手術の説明と目薬"),
    ("s07", "泌尿器科", "前立腺肥大症。夜間頻尿の薬"),
    ("s08", "脳神経内科", "アルツハイマー型認知症の初期。貼り薬の開始"),
    ("s09", "呼吸器内科", "COPD。吸入薬の使い方"),
    ("s10", "腎臓内科", "慢性腎臓病。薬の量を減らす、食事の注意"),
    ("s11", "皮膚科", "帯状疱疹。抗ウイルス薬と痛み"),
    ("s12", "一般内科", "骨粗しょう症。週1回の薬の飲み方"),
    ("s13", "循環器内科", "心不全。利尿薬と体重の記録"),
    ("s14", "消化器内科", "大腸ポリープ。内視鏡で切除した結果の説明"),
    ("s15", "一般内科", "不眠とめまい。睡眠薬の見直しと転倒の注意"),
    ("s16", "耳鼻咽喉科", "良性発作性頭位めまい症と難聴の検査"),
    ("s17", "整形外科", "変形性膝関節症。ヒアルロン酸注射"),
    ("s18", "糖尿病内科", "インスリン注射の開始と低血糖の対処"),
    ("s19", "一般内科", "甲状腺機能低下症。採血の結果と薬の調整"),
    ("s20", "脳神経内科", "パーキンソン病。薬の時間と副作用"),
]

SCHEMA = {
    "type": "object",
    "properties": {
        "lines": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "speaker": {"type": "string", "enum": ["doctor", "patient", "family"]},
                    "kind": {"type": "string", "enum": ["medical", "smalltalk"]},
                    "text": {"type": "string"},
                    "tts_text": {"type": "string"},
                },
                "required": ["speaker", "kind", "text", "tts_text"],
                "additionalProperties": False,
            },
        },
        "terms": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "surface": {"type": "string"},
                    "category": {"type": "string", "enum": ["drug", "disease", "test", "dose", "date"]},
                    "line": {"type": "integer"},
                },
                "required": ["surface", "category", "line"],
                "additionalProperties": False,
            },
        },
        "key_facts": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["lines", "terms", "key_facts"],
    "additionalProperties": False,
}

PROMPT = """音声認識の評価用に、架空の外来診察の台本を1本書いてください。

場面: {dept}。{topic}。
登場人物: 医師（doctor）、70〜80代の患者（patient）、付き添いの家族（family、患者の娘か息子）。

条件:
- 全体で18〜26行、読み上げて90〜150秒くらい。医師の説明が中心
- 日本の外来で実際に処方・実施されている薬・病名・検査を使う。薬は一般名を基本に、1〜2個は商品名でも言う（例: 「アムロジピン、商品名でいうとノルバスクですね」は不要、自然に）
- 薬は2〜4種類。それぞれ用量と飲むタイミング（朝食後、寝る前など）を医師が言う
- 次回の受診日か検査日を、具体的な日付か「4週間後」のような形で言う
- 生活上の注意を1〜2個
- 冒頭や合間に世間話・あいさつの行を3〜5行入れる（天気、孫、来院の道のり、など）。kind は smalltalk
- 家族が1〜2回、薬や次回について聞き返す
- 患者・医師の名前、病院名、住所、電話番号は出さない
- 話し言葉で書く。数字は読み上げやすい形（「5ミリグラム」「1日2回」）

text は表示用の普通の表記。tts_text は音声合成に渡す文で、text と同じ内容だが、読み間違えやすい漢字（病名・検査名・送り仮名の特殊なもの）だけひらがなに開く。カタカナの薬名や数字はそのまま。

terms には、text に出てくる次の語を全部、text に書いたとおりの表記で入れる（line は lines の0始まりの番号）:
- drug: 薬の名前（一般名・商品名）
- disease: 病名・症状名（「高血圧」「逆流性食道炎」など。「痛み」のような一般語は入れない）
- test: 検査・処置の名前（「HbA1c」「胃カメラ」「上部消化管内視鏡検査」など）
- dose: 用量（「5ミリグラム」「1日2回」「2錠」など）
- date: 次回の日付・期間（「4週間後」「12月20日」など）

key_facts には、家族に伝えるべき要点を5〜8個、短い文で（例:「アムロジピン5mgを朝食後に1錠追加」「4週間後に再診」）。
"""


def gen(sid: str, dept: str, topic: str) -> None:
    data = ask_json(PROMPT.format(dept=dept, topic=topic), SCHEMA, effort="medium")
    # 正解ラベルの検査: 表記が本当にその行にあるか
    bad = []
    for t in data["terms"]:
        ln = t["line"]
        if not (0 <= ln < len(data["lines"])) or t["surface"] not in data["lines"][ln]["text"]:
            hit = [i for i, l in enumerate(data["lines"]) if t["surface"] in l["text"]]
            if hit:
                t["line"] = hit[0]
            else:
                bad.append(t["surface"])
    data["terms"] = [t for t in data["terms"] if t["surface"] not in bad]
    data.update(id=sid, department=dept, topic=topic)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{sid}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    cats = {}
    for t in data["terms"]:
        cats[t["category"]] = cats.get(t["category"], 0) + 1
    print(sid, len(data["lines"]), "lines", cats, "dropped:", bad, flush=True)


if __name__ == "__main__":
    want = set(sys.argv[1:])
    todo = [s for s in SCENES if not want or s[0] in want]
    with ThreadPoolExecutor(5) as ex:
        list(ex.map(lambda s: gen(*s), todo))
