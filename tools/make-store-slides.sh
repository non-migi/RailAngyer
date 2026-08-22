#!/bin/bash
# 撮った画面に、生成した風景と言葉を添えて、ストアに出す1枚に組む。
#
#   tools/make-store-slides.sh [撮った絵の置き場] [出来上がりの置き場]
#   （既定: /tmp/railangyer-shots / /tmp/railangyer-slides）
#
# 入り口は `tools/shoot-screenshots.sh` の出力（`<置き場>/<言語>/01-home.png …`）。
# 出来上がりも同じ形なので、そのまま
#   python3 tools/asc-submit.py --screenshots /tmp/railangyer-slides --yes
# へ渡せる。
#
# **言葉は絵に焼き込まない。** 9言語あるので、`store-captions.json` から引いて
# 合成のときに本物の文字として描く（`make-slides.swift`）。
#
# フォルダ名はアプリ側の呼び名（`ja` `en` …）、`store-captions.json` の鍵は
# App Store 側の呼び名（`ja` `en-US` …）。ここで読み替える。
set -euo pipefail

SRC="${1:-/tmp/railangyer-shots}"
OUT="${2:-/tmp/railangyer-slides}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BACKGROUND="$ROOT/assets/generated/store-bg.png"

[ -f "$BACKGROUND" ] || {
  echo "地の絵がありません: $BACKGROUND"
  echo "  python3 tools/make-artwork.py --generate store-bg  で作れます"; exit 1; }
[ -d "$SRC" ] || { echo "撮った絵がありません: $SRC"; exit 1; }

rm -rf "$OUT"
TMP="$(mktemp)"
trap 'rm -f "$TMP"' EXIT

for dir in "$SRC"/*/; do
  LOCALE="$(basename "$dir")"
  mkdir -p "$OUT/$LOCALE"
  COUNT=0

  for shot in "$dir"/*.png; do
    [ -e "$shot" ] || continue
    NAME="$(basename "$shot" .png)"

    # 言葉を引く。無ければ言葉なしで組む（絵は出る）。
    # **区切りはタブにして `IFS` もタブだけにする。** 既定のままだと
    # 英語の見出しが最初の空白で切れて、残りが補足に流れ込む
    python3 "$ROOT/tools/store-caption.py" "$NAME" "$LOCALE" > "$TMP"
    IFS=$'\t' read -r HEAD SUB < "$TMP"

    swift "$ROOT/tools/make-slides.swift" "$BACKGROUND" "$shot" \
      "$OUT/$LOCALE/$NAME.png" "${HEAD:-}" "${SUB:-}" >/dev/null
    COUNT=$((COUNT + 1))
  done

  echo "$LOCALE: $COUNT 枚"
done

echo "--- できあがり: $OUT ---"
