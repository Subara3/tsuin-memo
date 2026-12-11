"""台本を行ごとに合成してつなぎ、行ごとの正解時刻を記録する。さらに診察室を模した雑音版を作る。

出力:
  data/audio/clean/<id>.wav        16kHz mono
  data/audio/room15/<id>.wav       反響 + 待合のざわめき SN比15dB
  data/audio/room5/<id>.wav        同 SN比5dB
  data/timing/<id>.json            行ごとの [start, end] 秒

  python tools/synthesize.py [s01 ...]
"""
import hashlib
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from common import ROOT, google_tts  # noqa: E402

SR = 16000
CACHE = ROOT / "data/audio/_lines"
VOICES_M = ["Achird", "Algenib", "Algieba", "Alnilam", "Charon", "Enceladus", "Fenrir", "Iapetus",
            "Orus", "Puck", "Rasalgethi", "Sadachbia", "Sadaltager", "Schedar", "Umbriel", "Zubenelgenubi"]
VOICES_F = ["Achernar", "Aoede", "Autonoe", "Callirrhoe", "Despina", "Erinome", "Gacrux", "Kore",
            "Laomedeia", "Leda", "Pulcherrima", "Sulafat", "Vindemiatrix", "Zephyr"]

# 待合のざわめき用の短い発話（台本とは別に用意。内容は医療と無関係にしておく）
BABBLE = [
    "番号札の三十二番でお待ちの方、どうぞ。", "今日は混んでるねえ。", "お会計はあちらの窓口になります。",
    "駐車券はお持ちですか。", "ちょっとお手洗い行ってくるね。", "雨が降ってきたみたいですよ。",
    "保険証をお預かりしますね。", "次のバスは何時だったかな。", "ママ、まだ？", "こちらの用紙にご記入ください。",
    "お大事になさってください。", "自動販売機どこにあるんだろう。", "あと十五分くらいかかるそうです。",
    "すみません、こちら空いてますか。", "お薬手帳はお持ちですか。", "えっと、二階ってどっちだっけ。",
]


def voices_for(sid: str) -> dict:
    rnd = random.Random(sid)
    doc_m = rnd.random() < 0.6
    doctor = rnd.choice(VOICES_M if doc_m else VOICES_F)
    patient = rnd.choice([v for v in VOICES_M + VOICES_F if v != doctor])
    pool = [v for v in VOICES_M + VOICES_F if v not in (doctor, patient)]
    family = rnd.choice(pool)
    rate = {"doctor": rnd.choice([1.0, 1.1, 1.2]), "patient": rnd.choice([0.85, 0.9, 1.0]), "family": 1.0}
    return {"doctor": doctor, "patient": patient, "family": family, "rate": rate}


def tts_cached(text: str, voice: str, rate: float) -> np.ndarray:
    h = hashlib.sha1(f"{voice}|{rate}|{text}".encode()).hexdigest()[:16]
    p = CACHE / f"{h}.wav"
    if not p.exists():
        google_tts(text, f"ja-JP-Chirp3-HD-{voice}", p, rate=rate, sample_rate=SR)
    x, sr = sf.read(p, dtype="float32")
    assert sr == SR
    # 先頭・末尾の無音を詰める（正解時刻を発話に合わせるため）
    nz = np.where(np.abs(x) > 0.01)[0]
    return x[max(nz[0] - 800, 0): nz[-1] + 800] if len(nz) else x


def build(sid: str) -> None:
    sc = json.loads((ROOT / f"data/scripts/{sid}.json").read_text(encoding="utf-8"))
    vs = voices_for(sid)
    rnd = random.Random(sid + "gap")
    parts, timing, t = [np.zeros(int(0.5 * SR), "float32")], [], 0.5
    for i, ln in enumerate(sc["lines"]):
        sp = ln["speaker"]
        x = tts_cached(ln["tts_text"], vs[sp], vs["rate"][sp])
        timing.append({"line": i, "start": round(t, 3), "end": round(t + len(x) / SR, 3)})
        gap = rnd.uniform(0.25, 0.8)
        parts += [x, np.zeros(int(gap * SR), "float32")]
        t += len(x) / SR + gap
    y = np.concatenate(parts)
    y = y / max(1e-6, np.abs(y).max()) * 0.8
    out = ROOT / "data/audio/clean" / f"{sid}.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out, y, SR, subtype="PCM_16")
    for snr in (15, 5):
        z = room(y, snr, sid)
        o = ROOT / f"data/audio/room{snr}" / f"{sid}.wav"
        o.parent.mkdir(parents=True, exist_ok=True)
        sf.write(o, z, SR, subtype="PCM_16")
    tp = ROOT / "data/timing" / f"{sid}.json"
    tp.parent.mkdir(parents=True, exist_ok=True)
    tp.write_text(json.dumps({"voices": vs, "duration": round(len(y) / SR, 3), "lines": timing},
                             ensure_ascii=False, indent=1), encoding="utf-8")
    print(sid, f"{len(y)/SR:.1f}s", vs["doctor"], vs["patient"], vs["family"], flush=True)


# ---------------------------------------------------------------- 雑音
_babble = None


def babble_track() -> np.ndarray:
    """ざわめき: 短い発話を別々の声で重ねた 60 秒のループ。"""
    global _babble
    if _babble is not None:
        return _babble
    rnd = random.Random("babble")
    n = 60 * SR
    acc = np.zeros(n, "float32")
    for layer in range(5):
        pos = rnd.randint(0, SR)
        while pos < n:
            x = tts_cached(rnd.choice(BABBLE), rnd.choice(VOICES_M + VOICES_F), 1.0)
            x = x * rnd.uniform(0.3, 1.0)
            end = min(n, pos + len(x))
            acc[pos:end] += x[: end - pos]
            pos = end + rnd.randint(int(0.3 * SR), int(2.5 * SR))
    # 遠くで鳴っている感じにするため強めの残響
    acc = reverb(acc, 0.6, random.Random("babrev"))
    _babble = acc
    return acc


def reverb(x: np.ndarray, t60: float, rnd: random.Random) -> np.ndarray:
    n = int(t60 * SR)
    rng = np.random.default_rng(rnd.randint(0, 2**31))
    ir = rng.standard_normal(n).astype("float32") * np.exp(-6.9 * np.arange(n) / n).astype("float32")
    ir[0] = 1.0 / 0.15  # 直接音を強めに残す
    ir *= 0.15
    y = np.convolve(x, ir)[: len(x)]
    return y.astype("float32")


def room(y: np.ndarray, snr_db: float, sid: str) -> np.ndarray:
    """診察室: 弱い残響 + 待合のざわめき + 空調っぽいピンクノイズ。"""
    rnd = random.Random(sid + str(snr_db))
    s = reverb(y, 0.35, rnd)
    b = babble_track()
    off = rnd.randint(0, len(b) - 1)
    reps = int(np.ceil((len(s) + off) / len(b))) + 1
    noise = np.tile(b, reps)[off: off + len(s)]
    pink = np.cumsum(np.random.default_rng(1).standard_normal(len(s))).astype("float32")
    pink -= np.convolve(pink, np.ones(SR // 10) / (SR // 10), mode="same")
    pink /= max(1e-6, pink.std())
    noise = noise / max(1e-6, noise.std()) + 0.3 * pink
    ps = np.mean(s[np.abs(s) > 0.02] ** 2)  # 発話のある部分の電力
    pn = np.mean(noise**2)
    z = s + noise * np.sqrt(ps / (pn * 10 ** (snr_db / 10)))
    return (z / max(1e-6, np.abs(z).max()) * 0.8).astype("float32")


if __name__ == "__main__":
    ids = sys.argv[1:] or sorted(p.stem for p in (ROOT / "data/scripts").glob("s*.json"))
    babble_track()
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(build, ids))
