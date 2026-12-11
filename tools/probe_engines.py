"""医療エンジン名の確認: 短い診察説明を合成し、候補のエンジン名で認識してみる。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from common import ROOT, amivoice_recognize, google_tts, save_json  # noqa: E402

TEXT = (
    "血圧が少し高めなので、アムロジピンを五ミリグラム、朝食後に一錠出しておきますね。"
    "それと、胃の調子が悪いとのことなので、ランソプラゾールも追加します。"
    "逆流性食道炎の疑いがあるので、来月、上部消化管内視鏡検査を予約しましょう。"
)
wav = google_tts(TEXT, "ja-JP-Chirp3-HD-Charon", ROOT / "runs/probe/probe.wav")
for eng in sys.argv[1:] or ["-a-general", "-a-medgeneral", "-a-medical", "-a2-ja-general"]:
    try:
        res = amivoice_recognize(wav, eng)
        save_json(res, ROOT / f"runs/probe/{eng}.json")
        print(eng, "| code:", res.get("code"), res.get("message"), "|", res.get("text"))
    except Exception as e:  # noqa: BLE001
        print(eng, "ERR", e)
