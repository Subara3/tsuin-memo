# 通院メモ（tsuin-memo）

診察の説明を録音して、AmiVoice API（会話_医療）で文字にし、薬・次の予定・気をつけることを家族向けのメモにします。

- 見本ページ: https://subara3.github.io/tsuin-memo/
- 解説記事: Zenn（Zennfes Autumn 2026 AmiVoice つくってみた選手権 応募作）

誤認識された薬の名前に気づくため、2つの仕組みを入れています。

1. **要確認の印**: 薬の話の近くにあるのに厚労省の薬価リストにないカタカナ語と、confidence の低い語に印を付ける
2. **もしかして**: AmiVoice（ハイブリッドエンジン）が返す読み `spoken` を薬価リストの薬の名前の読みとあいまい照合し、「ばらし黒ビール → バラシクロビル」のように候補を出す

> 録音は、先生にひとこと断ってから。録音とメモは家族の中だけで扱ってください。
> メモは音声認識と自動要約で作ったもので、医療の判断には使えません。薬の名前と量はお薬手帳と薬局の説明書で確かめてください。

## 使い方

```sh
pip install requests numpy soundfile anthropic openpyxl matplotlib
cp .env.example .env    # AMIVOICE_API_KEY, ANTHROPIC_API_KEY（評価をやり直すなら GOOGLE_TTS_API_KEY）

python src/memo.py 録音.wav                 # AmiVoice(会話_医療, ログ保存なし) → 印付きの文字起こし → メモ
python src/memo.py --json 認識結果.json      # 認識済みの結果から
```

## 評価をやり直す

`runs/rec/` に AmiVoice の認識結果を入れてあるので、APIキーなしで採点できます。

```sh
python tools/score.py        # 用語の正解率、行ごとの文字誤り率
python tools/eval_flags.py   # 要確認の印・もしかしての効き目
python tools/figures.py      # 図
```

最初から作り直す場合:

```sh
python tools/synthesize.py                     # 台本20本を合成し、雑音版も作る（Google Cloud TTS）
python tools/get_harari.py                     # 外部の評価セットを取得
python tools/recognize.py --conds clean room15 room5 harari
```

| パス | 中身 |
|---|---|
| `src/memo.py` | 録音 → AmiVoice → 印 → Claude → メモ |
| `src/yomi.py` | 読みで薬の名前を探す |
| `src/drugdict.py` | 薬価リストから薬の名前の一覧を作る |
| `data/scripts/` | 架空の診察の台本20本（薬・病名・検査・用量・日付の正解ラベル付き） |
| `data/timing/` | 合成音声の行ごとの正解時刻 |
| `data/yakka/drug_names.json` | 薬の名前の一覧（加工済み） |
| `runs/rec/` | AmiVoice の認識結果（clean / room15 / room5 × 3エンジン） |
| `runs/score/` | 採点結果 |
| `docs/` | 見本ページ |

## データの出典

- 薬の名前の一覧: 厚生労働省「薬価基準収載品目リスト及び後発医薬品に関する情報について」（令和8年12月適用版）を加工して作成。出典: [厚生労働省ホームページ](https://www.mhlw.go.jp/topics/2026/04/tp20260401-01.html)
- 外部の評価セット: [harari/ja-medical-synthetic-speech](https://huggingface.co/datasets/harari/ja-medical-synthetic-speech)（Built with Fish Audio）。利用条件に従い、このリポジトリには含めていません
- 台本はすべて架空です。医師の確認は受けていません。音声は Google Cloud Text-to-Speech（Chirp 3 HD）で合成しました

## ライセンス

MIT
