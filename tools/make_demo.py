"""見本ページ用のデータを作る。

場面ごと・エンジンごとに、印付きの文字起こし、「もしかして」の候補、家族向けメモ（Claude）を
docs/data/<id>.json に保存し、音声を docs/audio/<id>.mp3 に書き出す。

  python tools/make_demo.py s11 s03 s15
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import yomi  # noqa: E402
from common import ROOT  # noqa: E402
from memo import flag, make_memo, marked_text, render_line, tokens_of  # noqa: E402

ENGINES = {"-a-general": "会話_汎用", "-a-medical": "会話_医療"}
COND = "room15"  # 診察室を模した版（反響と待合のざわめき、SN比15dB）


def main(ids):
    out_dir = ROOT / "docs/data"
    out_dir.mkdir(parents=True, exist_ok=True)
    (ROOT / "docs/audio").mkdir(parents=True, exist_ok=True)
    for sid in ids:
        sc = json.loads((ROOT / f"data/scripts/{sid}.json").read_text(encoding="utf-8"))
        item = {"id": sid, "department": sc["department"], "topic": sc["topic"], "cond": COND,
                "script": [{"speaker": l["speaker"], "text": l["text"]} for l in sc["lines"]],
                "drugs": sorted({t["surface"] for t in sc["terms"] if t["category"] == "drug"}),
                "engines": {}}
        for eng, label in ENGINES.items():
            res = json.loads((ROOT / f"runs/rec/{COND}/{eng}/{sid}.json").read_text(encoding="utf-8"))
            toks = flag(tokens_of(res))
            sugs = yomi.find(yomi.raw_tokens(res))
            memo = make_memo(toks, sugs)
            item["engines"][eng] = {"label": label, "marked": marked_text(toks, sugs), "suggestions": sugs,
                                    "memo": memo, "line_text": render_line(memo)}
            print(sid, eng, "meds:", len(memo["meds"]), "sugs:", len(sugs), flush=True)
        (out_dir / f"{sid}.json").write_text(json.dumps(item, ensure_ascii=False, indent=1), encoding="utf-8")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(ROOT / f"data/audio/{COND}/{sid}.wav"),
                        "-codec:a", "libmp3lame", "-b:a", "64k", str(ROOT / f"docs/audio/{sid}.mp3")], check=True)
    idx = sorted(p.stem for p in out_dir.glob("s*.json"))
    (out_dir / "index.json").write_text(json.dumps(idx), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:] or ["s11", "s03", "s15"])
