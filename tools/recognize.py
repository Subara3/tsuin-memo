"""合成した診察音声を、条件×エンジンでAmiVoiceに通す。結果は runs/rec/<条件>/<エンジン>/<id>.json。

  python tools/recognize.py --engines -a-general -a-medgeneral --conds clean room15 room5
"""
import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from common import ROOT, amivoice_recognize, save_json  # noqa: E402


def one(cond: str, eng: str, wav: Path) -> None:
    out = ROOT / "runs/rec" / cond / eng / f"{wav.stem}.json"
    if out.exists():
        return
    for attempt in range(3):
        try:
            t0 = time.time()
            res = amivoice_recognize(wav, eng)
            res["_elapsed"] = round(time.time() - t0, 2)
            if res.get("code") not in ("", None):
                print("NG", cond, eng, wav.stem, res.get("code"), res.get("message"), flush=True)
                return
            save_json(res, out)
            print("ok", cond, eng, wav.stem, res["_elapsed"], flush=True)
            return
        except Exception as e:  # noqa: BLE001
            print("retry", cond, eng, wav.stem, e, flush=True)
            time.sleep(3 * (attempt + 1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--engines", default="-a-general,-a-medical,-a2-ja-general")
    ap.add_argument("--conds", nargs="+", default=["clean", "room15", "room5"])
    ap.add_argument("--ids", nargs="*")
    a = ap.parse_args()
    jobs = []
    for cond in a.conds:
        for wav in sorted((ROOT / "data/audio" / cond).glob("*.wav")):
            if a.ids and wav.stem not in a.ids:
                continue
            for eng in a.engines.split(","):
                jobs.append((cond, eng, wav))
    with ThreadPoolExecutor(12) as ex:
        list(ex.map(lambda j: one(*j), jobs))
