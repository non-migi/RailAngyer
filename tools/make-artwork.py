#!/usr/bin/env python3
"""NovelAI で絵を作り、アセットカタログへ入れるところまでを一本にする。

    python3 tools/make-artwork.py --list                 # 何を作るのか並べる
    python3 tools/make-artwork.py --generate launch-day  # 1枚だけ作る
    python3 tools/make-artwork.py --generate all         # 全部作る
    python3 tools/make-artwork.py --install              # カタログへ入れる

**キャラは生成させない。** NovelAI Diffusion V5 は 2026-08-21 に出たばかりで
Vibe Transfer（参照画像で画風とキャラを固定する仕組み）がまだ載っていない。
同じ駱駝を何枚も描き分ける手段が無いので、**生成するのは風景だけ**にして、
マスコットは既存のベクター（`assets/walking-mascot-source.png`）を重ねる。

    キャラと図形はベクター、背景は生成絵。線を跨ぐのはマスコットだけ。

種（seed）とプロンプトは `assets/generated/<名前>.json` に必ず残す。
V5 は Vibe Transfer が無いぶん、**種の管理が画風を保つ唯一の手段**になる。

トークンの置き場所
------------------
NovelAI の User Settings → Account → Get Persistent API Token で取れる文字列を、
`~/private_keys/novelai-token.txt` に1行で置くか、`NOVELAI_TOKEN` に入れる。
（App Store の鍵と同じ `~/private_keys/` に揃えてある）
"""

from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GENERATED_DIR = os.path.join(ROOT, "assets", "generated")
CATALOG = os.path.join(ROOT, "RailAngyerApp", "Resources", "Assets.xcassets")
MASCOT = os.path.join(ROOT, "assets", "walking-mascot-source.png")
KEY_DIR = os.path.expanduser("~/private_keys")

API = "https://image.novelai.net/ai/generate-image"

# **モデル名は公式ドキュメントにまだ載っていない。** V5 は出たばかりで、
# docs は V4.5 までのまま。周辺の実装は慣例から下の名前を使っているが、
# 実 API で確かめられていない。弾かれたら API の返事がそのまま出るので、
# そこを見て直す（`--model` でも上書きできる）
MODEL = "nai-diffusion-5-full"

# 画風を揃えるため、全カットに同じ言葉を足す。
# **人を描かせない**（マスコットを重ねるので、人がいると混み合う）
STYLE = ("anime background art, no humans, soft cel shading, clean lineart, "
         "warm natural light, gentle color palette, railway, detailed scenery")
UNDESIRED = ("people, person, character, text, letters, watermark, signature, "
             "logo, ui, frame, border, 3d render, photo, blurry, lowres")


# --- 何を作るか --------------------------------------------------------------
#
# `size` は生成時の大きさ。NovelAI は 64 の倍数しか受け取らない。
# `install` は取り込み先（後述の install_one が読む）
CUTS = {
    "icon-scene": {
        "size": (1024, 1024),
        "prompt": "railway tracks running across the foreground, distant town "
                  "skyline at golden hour, wide open sky, small station building "
                  "on the left, calm and inviting",
        "note": "アプリアイコンの地。中央下にマスコットを重ねるので、そこは空けておく",
    },
    "launch-day": {
        "size": (832, 1216),
        "prompt": "vertical composition, station platform seen from the end, "
                  "rails leading toward a bright morning sky, green hills and "
                  "low town buildings in the distance, fresh morning air",
        "note": "起動画面（ライト）。上半分を空にして #357F55 に寄せる",
    },
    "launch-night": {
        "size": (832, 1216),
        "prompt": "vertical composition, station platform at night, rails leading "
                  "toward a deep blue starry sky, warm platform lights, quiet town "
                  "lights in the distance",
        "note": "起動画面（ダーク）。launch-day と同じ構図で時間帯だけ変える",
    },
    "howto-hero": {
        "size": (1216, 832),
        "prompt": "wide view of a small local station platform, rails curving away, "
                  "clear sky, trees and low houses beyond the fence, invitingly empty",
        "note": "遊び方の見出し。右下にマスコットを重ねるので空けておく",
    },
    "howto-step1": {"size": (768, 512),
                    "prompt": "elevated view of railway tracks branching into several "
                              "routes, map-like composition, daylight",
                    "note": "1 コースと区間を決める"},
    "howto-step2": {"size": (768, 512),
                    "prompt": "wooden bench on a quiet station platform, open notebook "
                              "and pen resting on it, soft afternoon light",
                    "note": "2 お題を書く"},
    "howto-step3": {"size": (768, 512),
                    "prompt": "open plaza in front of a station ticket gate, paving "
                              "stones, bright and open, no people",
                    "note": "3 サイコロを振る（サイコロは画面側で重ねる）"},
    "howto-step4": {"size": (768, 512),
                    "prompt": "footpath running alongside railway tracks, next station "
                              "visible far ahead, long shadows, breezy afternoon",
                    "note": "4 そこまで歩く"},
    "howto-step5": {"size": (768, 512),
                    "prompt": "small shopping street in front of a station, shutters and "
                              "awnings, warm evening light, lanterns starting to glow",
                    "note": "5 お題をこなす"},
}


def token() -> str:
    found = os.environ.get("NOVELAI_TOKEN")
    if found:
        return found.strip()
    path = os.path.join(KEY_DIR, "novelai-token.txt")
    if os.path.exists(path):
        return open(path, encoding="utf-8").read().strip()
    sys.exit("NovelAI のトークンがありません。次のどちらかで渡してください。\n"
             f"  1) {path} に1行で置く\n"
             "  2) NOVELAI_TOKEN に入れる\n"
             "取り方: NovelAI の User Settings → Account → Get Persistent API Token")


def seed_of(name: str) -> int:
    """**同じカットは毎回同じ種で作る。** 名前から決めれば、
    描き直しても画風が飛ばない。乱数にすると二度と同じ絵に戻れない"""
    total = 0
    for index, char in enumerate(name):
        total = (total * 131 + ord(char)) % 4_294_967_295
    return total


# **ここを超えると Anlas（月ごとの持ち分）を食い始める。**
# Opus は「1枚ずつ・元画像なし・1024×1024 以下・28ステップ以下」なら Anlas を使わない。
# ただし V5 だけは別に使用量の上限があり、そこを超えると条件内でも Anlas 払いになる
FREE_PIXELS = 1024 * 1024
FREE_STEPS = 28
# 実際に使う手数。上の上限と見比べる
STEPS = 28


def check_account(verbose: bool = True) -> dict:
    """いまの契約と、残っている持ち分を見る。**生成の前後で見比べられる**"""
    request = urllib.request.Request(
        "https://image.novelai.net/user/subscription",
        headers={"Authorization": f"Bearer {token()}",
                 "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                               "AppleWebKit/537.36 (KHTML, like Gecko) "
                               "Chrome/140.0.0.0 Safari/537.36"})
    with urllib.request.urlopen(request, timeout=60) as response:
        info = json.loads(response.read())

    if verbose:
        tiers = {0: "無料", 1: "Tablet", 2: "Scroll", 3: "Opus"}
        left = info.get("trainingStepsLeft", {})
        anlas = left.get("fixedTrainingStepsLeft", 0) + left.get("purchasedTrainingSteps", 0)
        usage = info.get("usage", {})
        print(f"契約: {tiers.get(info.get('tier'), info.get('tier'))}"
              f"{'（有効）' if info.get('active') else '（切れています）'}")
        print(f"Anlas: {anlas}（減っていなければ、生成に費用はかかっていません）")
        if "percent" in usage:
            print(f"V5 の使い残し: {usage['percent']}%")
    return info


def generate(name: str, model: str) -> str:
    cut = CUTS[name]
    width, height = cut["size"]
    seed = seed_of(name)

    # **黙って課金の側へ入らないようにする。** 大きさや手数を増やしたくなったとき、
    # 気づかないまま Anlas を食う設定になっていた、という事故を防ぐ
    if width * height > FREE_PIXELS or STEPS > FREE_STEPS:
        sys.exit(f"{name} は無料の範囲を超えます（{width}×{height}）。\n"
                 f"Opus で Anlas を使わずに済むのは {FREE_PIXELS} ピクセル以下・"
                 f"{FREE_STEPS} ステップ以下・1枚ずつのときだけです。")
    prompt = f"{cut['prompt']}, {STYLE}"
    parameters = {
        "params_version": 3,
        "width": width, "height": height,
        "scale": 5.5, "sampler": "k_euler_ancestral", "steps": STEPS,
        "n_samples": 1, "seed": seed,
        "negative_prompt": UNDESIRED,
        "qualityToggle": True,
        "ucPreset": 0,
        "noise_schedule": "karras",
    }

    # **V4 以降はプロンプトを別の形でも渡さないと 500 が返る。**
    # `input` と `negative_prompt` だけだと、モデル名が正しくても
    # `{"statusCode":500,"message":"Internal Server Error"}` としか言われない
    # （V3 は同じ送り方で通るので、モデル名のせいだと勘違いしやすい）。
    # `char_captions` はキャラごとの指定で、風景しか作らないので空でよい
    if model.startswith(("nai-diffusion-4", "nai-diffusion-5")):
        parameters.update({
            "use_coords": False,
            "legacy": False,
            "legacy_v3_extend": False,
            "characterPrompts": [],
            "v4_prompt": {"caption": {"base_caption": prompt, "char_captions": []},
                          "use_coords": False, "use_order": True},
            "v4_negative_prompt": {"caption": {"base_caption": UNDESIRED,
                                               "char_captions": []},
                                   "legacy_uc": False},
        })

    body = {"input": prompt, "model": model, "action": "generate",
            "parameters": parameters}
    # **素の Python の名乗りは Cloudflare が弾く**（403 `error code: 1010`。
    # これは NovelAI ではなく手前の Cloudflare の返事で、本文も1行しか返らない）。
    # ブラウザと同じ頭を付けて通す
    request = urllib.request.Request(
        API, data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token()}",
                 "Content-Type": "application/json",
                 "Accept": "*/*",
                 "Origin": "https://novelai.net",
                 "Referer": "https://novelai.net/",
                 "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                               "AppleWebKit/537.36 (KHTML, like Gecko) "
                               "Chrome/140.0.0.0 Safari/537.36"},
        method="POST")

    print(f"[{name}] {width}×{height} seed={seed} … 生成中")
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            payload = response.read()
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")[:500]
        # **モデル名が違うとここに出る。** V5 の名前は公式に確定していないので、
        # 返事をそのまま見せて直せるようにする
        sys.exit(f"APIが {error.code} を返しました\n{detail}\n"
                 f"（モデル名を疑うなら --model で試せます。いまは {model}）")

    os.makedirs(GENERATED_DIR, exist_ok=True)
    out = os.path.join(GENERATED_DIR, f"{name}.png")
    # 返ってくるのは PNG を1枚入れた ZIP
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        first = archive.namelist()[0]
        open(out, "wb").write(archive.read(first))

    json.dump({"model": model, "prompt": body["input"], "undesired": UNDESIRED,
               "seed": seed, "steps": STEPS, "sampler": "k_euler_ancestral",
               "size": f"{width}x{height}", "note": cut["note"]},
              open(os.path.join(GENERATED_DIR, f"{name}.json"), "w",
                   encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(f"  できました: {out}（{len(payload) // 1024}KB）")
    return out


# --- カタログへ入れる --------------------------------------------------------

def run(*command: str) -> None:
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)


def imageset(name: str, entries: list[dict]) -> str:
    """`<name>.imageset/Contents.json` を書いて、その場所を返す"""
    folder = os.path.join(CATALOG, f"{name}.imageset")
    os.makedirs(folder, exist_ok=True)
    json.dump({"images": entries, "info": {"author": "xcode", "version": 1}},
              open(os.path.join(folder, "Contents.json"), "w"), indent=2)
    return folder


def install_scene(source: str, name: str, dark_source: str | None = None,
                  max_width: int | None = None) -> None:
    """風景を1枚（＋ダーク用）入れる。**不透明なので JPEG で軽くする**

    `max_width` を渡すと横幅をそこまで縮める。**遊ぶ順番の小さな絵は
    28ポイントでしか出ない**ので、生成したままの 768×512 を積むと
    開いた瞬間に展開されるだけ無駄になる"""
    folder = os.path.join(CATALOG, f"{name}.imageset")
    os.makedirs(folder, exist_ok=True)
    entries = []
    for path, appearance in ((source, None), (dark_source, "dark")):
        if not path:
            continue
        suffix = "-dark" if appearance else ""
        out = os.path.join(folder, f"{name}{suffix}.jpg")
        run("sips", "-s", "format", "jpeg", "-s", "formatOptions", "85",
            path, "--out", out)
        if max_width:
            run("sips", "--resampleWidth", str(max_width), out)
        entry = {"filename": os.path.basename(out), "idiom": "universal",
                 "scale": "1x"}
        if appearance:
            entry["appearances"] = [{"appearance": "luminosity", "value": "dark"}]
        entries.append(entry)
    imageset(name, entries)
    print(f"  {name}.imageset ← {len(entries)}枚")


def install_icon(scene: str) -> None:
    """アイコンを3種類そろえる（通常・ダーク・色合い）。

    **通常は不透明でなければならない**（アルファがあると App Store が弾く）。
    ダークと色合いは逆に**透過が要る**。地は iOS が付ける"""
    folder = os.path.join(CATALOG, "AppIcon.appiconset")
    os.makedirs(folder, exist_ok=True)

    # 通常: 風景の上にマスコットを重ねる。
    #
    # **重ねる前に下側を暗く落とす。** そうしないと縮めたとき駱駝が空に沈む。
    # `drawbox` で四角く落とすと**そこに水平の継ぎ目が出る**ので、
    # `geq` で下へ向かうなだらかな階調を作って重ねる（a は 0〜255）
    run("ffmpeg", "-y", "-loglevel", "error", "-i", scene, "-i", MASCOT,
        "-filter_complex",
        "[0:v]scale=1024:1024,format=rgba[bg];"
        "color=c=black:s=1024x1024,format=rgba,"
        "geq=r=0:g=0:b=0:a='clip((Y-380)/644*105,0,105)'[shade];"
        "[bg][shade]overlay[dim];"
        "[1:v]scale=660:660[m];"
        "[dim][m]overlay=x=(W-w)/2+30:y=H-h-120,format=rgb24",
        # **`color` は際限なくフレームを作る。** 1枚で止めないと
        # 「同じ名前で2つ以上書けない」と言われて落ちる
        "-frames:v", "1",
        os.path.join(folder, "AppIcon-1024.png"))

    # ダーク・色合い: マスコットだけを透過のまま。色合いはグレースケールにする
    run("ffmpeg", "-y", "-loglevel", "error", "-i", MASCOT,
        "-vf", "scale=760:760,pad=1024:1024:(ow-iw)/2:(oh-ih)/2:color=black@0.0",
        os.path.join(folder, "AppIcon-1024-dark.png"))
    run("ffmpeg", "-y", "-loglevel", "error", "-i", MASCOT,
        "-vf", "scale=760:760,pad=1024:1024:(ow-iw)/2:(oh-ih)/2:color=black@0.0,"
               "colorchannelmixer=.3:.4:.3:0:.3:.4:.3:0:.3:.4:.3",
        os.path.join(folder, "AppIcon-1024-tinted.png"))

    images = [
        {"filename": "AppIcon-1024.png", "idiom": "universal",
         "platform": "ios", "size": "1024x1024"},
        {"filename": "AppIcon-1024-dark.png", "idiom": "universal",
         "platform": "ios", "size": "1024x1024",
         "appearances": [{"appearance": "luminosity", "value": "dark"}]},
        {"filename": "AppIcon-1024-tinted.png", "idiom": "universal",
         "platform": "ios", "size": "1024x1024",
         "appearances": [{"appearance": "luminosity", "value": "tinted"}]},
    ]
    json.dump({"images": images, "info": {"author": "xcode", "version": 1}},
              open(os.path.join(folder, "Contents.json"), "w"), indent=2)
    print("  AppIcon.appiconset ← 通常・ダーク・色合いの3枚")

    # **`BrandMark` はアイコンから作り直す。** これはネイティブの起動画面
    # （`UILaunchScreen` の `UIImageName`）に中央で出る絵で、設定の
    # アプリ情報にも 56×56 で出る。アイコンだけ変えるとここが取り残され、
    # 「新しいアイコンを押したのに古い絵が一瞬出る」という食い違いになる
    mark = os.path.join(CATALOG, "BrandMark.imageset")
    os.makedirs(mark, exist_ok=True)
    entries = []
    for scale, size in ((1, 160), (2, 320), (3, 480)):
        suffix = "" if scale == 1 else f"@{scale}x"
        out = os.path.join(mark, f"BrandMark{suffix}.png")
        run("sips", "-s", "format", "png", "-Z", str(size),
            os.path.join(folder, "AppIcon-1024.png"), "--out", out)
        entries.append({"filename": os.path.basename(out), "idiom": "universal",
                        "scale": f"{scale}x"})
    json.dump({"images": entries, "info": {"author": "xcode", "version": 1}},
              open(os.path.join(mark, "Contents.json"), "w"), indent=2)
    print("  BrandMark.imageset ← アイコンに合わせて作り直し（3倍まで）")


def install(only: str | None) -> None:
    def have(name: str) -> str | None:
        path = os.path.join(GENERATED_DIR, f"{name}.png")
        return path if os.path.exists(path) else None

    scene = have("icon-scene")
    if scene and only in (None, "icon"):
        install_icon(scene)
    elif only in (None, "icon"):
        print("  icon-scene がありません（--generate icon-scene で作れます）")

    day, night = have("launch-day"), have("launch-night")
    if day and only in (None, "launch"):
        install_scene(day, "LaunchScene", night)
    elif only in (None, "launch"):
        print("  launch-day がありません")

    for name in ("howto-hero", "howto-step1", "howto-step2", "howto-step3",
                 "howto-step4", "howto-step5"):
        path = have(name)
        if path and only in (None, "howto"):
            # howto-hero → HowToHero / howto-step1 → HowToStep1
            install_scene(path, "HowTo" + name.removeprefix("howto-").capitalize(),
                          max_width=1200 if name.endswith("hero") else 300)


def main() -> None:
    parser = argparse.ArgumentParser(description="NovelAI で絵を作って取り込む")
    parser.add_argument("--list", action="store_true", help="何を作るのか並べる")
    parser.add_argument("--generate", metavar="名前",
                        help="生成する（all で全部）")
    parser.add_argument("--install", nargs="?", const="", metavar="種類",
                        help="カタログへ入れる（icon / launch / howto）")
    parser.add_argument("--account", action="store_true",
                        help="契約と残りの持ち分を見る（費用がかかっていないか確かめる）")
    parser.add_argument("--model", default=MODEL, help=f"モデル名（既定 {MODEL}）")
    args = parser.parse_args()

    if args.account:
        check_account()
        return

    if args.list:
        for name, cut in CUTS.items():
            print(f"{name:14s} {cut['size'][0]}×{cut['size'][1]}  {cut['note']}")
            print(f"{'':14s} seed={seed_of(name)}")
        return

    if args.generate:
        names = list(CUTS) if args.generate == "all" else [args.generate]
        for name in names:
            if name not in CUTS:
                sys.exit(f"知らない名前です: {name}（--list で一覧が出ます）")
            generate(name, args.model)
        return

    if args.install is not None:
        install(args.install or None)
        return

    parser.print_help()


if __name__ == "__main__":
    main()
