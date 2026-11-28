#!/bin/bash
# App Store の「Appプレビュー」に出す動画を録って、出せる形に整える。
#
#   tools/record-preview.sh [出力] [シミュレータ名]
#   （既定: /tmp/railangyer-preview.mp4 / "iPhone 17 Pro Max"）
#
# **終わりから切り出す。** 録画は `xcodebuild` を始める前から回すため、
# 頭にはビルドと起動を待つあいだのホーム画面が長く入る。
# 真ん中を取ると**そこがまだホーム画面**になってしまう（実際にそうなった）。
# 操作は録画の最後で終わるので、**末尾から欲しい秒数ぶん**を取れば中身だけ残る。
set -euo pipefail

OUT="${1:-/tmp/railangyer-preview.mp4}"
DEVICE="${2:-iPhone 17 Pro Max}"
SECONDS_WANTED="${PREVIEW_SECONDS:-26}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RAW="$(mktemp -d)/preview-raw.mov"
LOG="$(mktemp)"

command -v ffmpeg >/dev/null || { echo "ffmpeg がありません（brew install ffmpeg）"; exit 1; }

echo "録る端末: $DEVICE"
xcrun simctl boot "$DEVICE" 2>/dev/null || true
xcrun simctl bootstatus "$DEVICE" -b >/dev/null 2>&1 || true
xcrun simctl privacy "$DEVICE" grant location com.non-migi.RailAngyerApp 2>/dev/null || true

xcrun simctl io "$DEVICE" recordVideo --codec h264 --force "$RAW" >/dev/null 2>&1 &
RECORDER=$!

set +e
xcodebuild -project "$ROOT/RailAngyerApp/RailAngyerApp.xcodeproj" \
  -scheme RailAngyerApp \
  -destination "platform=iOS Simulator,name=$DEVICE" \
  -only-testing:RailAngyerAppUITests/PreviewVideoTests \
  test > "$LOG" 2>&1
STATUS=$?
set -e

kill -INT "$RECORDER" 2>/dev/null || true
wait "$RECORDER" 2>/dev/null || true
[ "$STATUS" -eq 0 ] || { echo "操作の再生に失敗しました（$STATUS）"; tail -20 "$LOG"; exit 1; }
# **0件でも成功と出る。** `-only-testing` が何にも当たらないと
# xcodebuild は何事もなく 0 を返す（プロジェクトを作り直し忘れたときに起きた）
# XCTest（UIテスト）は `Test Case '-[... testRecordsPreview]' passed` と書く。
# Swift Testing の `Test run with N tests` とは形が違うので、両方を見る
grep -qE "PreviewVideoTests.*passed|Executed 1 test" "$LOG" || {
  echo "テストが走っていません。xcodegen generate をしましたか"; tail -20 "$LOG"; exit 1; }

DURATION=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$RAW" | cut -d. -f1)
echo "録れました: ${DURATION}秒 → 末尾 ${SECONDS_WANTED}秒 を使う"
[ "$DURATION" -gt "$SECONDS_WANTED" ] || {
  echo "録画が短すぎます（${DURATION}秒）"; exit 1; }

# **音は入れない。** 無音のプレビューは許されるが、音の無いトラックがあると
# 弾かれることがあるので、音声そのものを落とす
ffmpeg -y -loglevel error -sseof "-${SECONDS_WANTED}" -i "$RAW" \
  -vf "scale=886:1920:force_original_aspect_ratio=decrease,pad=886:1920:(ow-iw)/2:(oh-ih)/2:color=white" \
  -c:v libx264 -profile:v high -pix_fmt yuv420p -r 30 -b:v 6M -an "$OUT"

SIZE=$(ffprobe -v error -show_entries stream=width,height -of csv=p=0:s=x "$OUT" | head -1)
LENGTH=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT" | cut -d. -f1)
echo "できあがり: $OUT"
echo "  大きさ ${SIZE} / 長さ ${LENGTH}秒 / $(du -h "$OUT" | cut -f1)"
[ "$LENGTH" -ge 15 ] && [ "$LENGTH" -le 30 ] || {
  echo "  ⚠️ 15〜30秒に収まっていません。App Store は受け取りません"; exit 1; }
