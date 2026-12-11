"""共通: .env 読み込み、Google TTS、AmiVoice 同期HTTP。"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent


def load_env() -> None:
    p = ROOT / ".env"
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"'))


load_env()

# ---------------------------------------------------------------- TTS
def google_tts(text: str, voice: str, out: Path, rate: float = 1.0, sample_rate: int = 16000) -> Path:
    """Google Cloud TTS で LINEAR16 の WAV を作る。"""
    key = os.environ["GOOGLE_TTS_API_KEY"]
    body = {
        "input": {"text": text},
        "voice": {"languageCode": "ja-JP", "name": voice},
        "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": sample_rate, "speakingRate": rate},
    }
    r = requests.post(
        f"https://texttospeech.googleapis.com/v1/text:synthesize?key={key}", json=body, timeout=60
    )
    r.raise_for_status()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(base64.b64decode(r.json()["audioContent"]))
    return out


# ---------------------------------------------------------------- AmiVoice
AMIVOICE_URL = "https://acp-api.amivoice.com/v1/nolog/recognize"  # ログ保存なし


def amivoice_recognize(wav: Path, engine: str, profile_words: str | None = None, extra: str = "") -> dict:
    """同期HTTPで認識。d パラメータにエンジン等を入れる。"""
    d = f"grammarFileNames={engine}"
    if profile_words:
        d += " profileWords=" + requests.utils.quote(profile_words, safe="")
    if extra:
        d += " " + extra
    with open(wav, "rb") as f:
        r = requests.post(
            AMIVOICE_URL,
            data={"u": os.environ["AMIVOICE_API_KEY"], "d": d},
            files={"a": (wav.name, f, "audio/wav")},
            timeout=300,
        )
    r.raise_for_status()
    return r.json()


def save_json(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
