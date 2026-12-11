"""外部の評価セット harari/ja-medical-synthetic-speech から「患者説明」を1台本1音源ずつ取ってくる。

https://huggingface.co/datasets/harari/ja-medical-synthetic-speech
利用条件（Fish Audio Community License の出力条項）: 音声認識の評価に使える。TTSや生成AIの学習には使えない。
このリポジトリにはデータを入れていない。

  python tools/get_harari.py
"""
import csv
import os
import random
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from common import ROOT  # noqa: E402

BASE = "https://huggingface.co/datasets/harari/ja-medical-synthetic-speech/resolve/main/data/test/"
d = ROOT / "data/harari"
(d / "flac").mkdir(parents=True, exist_ok=True)
(ROOT / "data/audio/harari").mkdir(parents=True, exist_ok=True)
urllib.request.urlretrieve(BASE + "metadata.csv", d / "metadata.csv")
rows = list(csv.DictReader(open(d / "metadata.csv", encoding="utf-8")))
by = {}
for x in rows:
    if x["style"] == "患者説明":
        by.setdefault(x["case_id"], []).append(x)
rnd = random.Random(0)
pick = [rnd.choice(sorted(v, key=lambda y: y["audio_id"])) for k, v in sorted(by.items())]
with open(d / "picked.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(pick[0].keys()))
    w.writeheader(); w.writerows(pick)
for x in pick:
    src = d / "flac" / f"{x['audio_id']}.flac"
    if not src.exists():
        urllib.request.urlretrieve(BASE + x["file_name"].split("/")[-1], src)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", "16000",
                    str(ROOT / "data/audio/harari" / f"{x['audio_id']}.wav")], check=True)
print(len(pick), "clips")
