#!/usr/bin/env python3
"""App Store の審査提出まわりを、ブラウザを開かずに進める。

    python3 tools/asc-submit.py --show                 # 申請に足りないものを並べる
    python3 tools/asc-submit.py --screenshots <dir>    # スクリーンショットを入れ替える
    python3 tools/asc-submit.py --submit               # 審査へ出す
    ... --yes                                          # 付けるまでは何も送らない（下記）

**既定は「送らない」。** `--yes` を付けたときだけ実際に書き込む。
App Store の申請は取り消しに手間がかかるので、まず何が送られるかを見せる。

文面（説明・キーワード・URL・リリースノート）とビルドの紐づけは
`asc-release.py` の担当。こちらは**その後**、スクリーンショットと提出を受け持つ。

自動化できないもの（人がブラウザで入れるしかない）
--------------------------------------------------
- **「Appのプライバシー」の申告**。API に口が無い
  （`/v1/apps/{id}/appPrivacyDetails` は 404 `The relationship does not exist`）
- **契約・銀行口座・税務情報**（有料App契約。無料アプリなら不要）
- スクリーンショットの**中身**（アップロードは自動化できる。絵は作る必要がある）

鍵の置き場所は `asc-crashes.py` と同じ（`~/private_keys/AuthKey_<KEYID>.p8`）。
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys
import urllib.error
import urllib.request

API = "https://api.appstoreconnect.apple.com"
BUNDLE_ID = "com.non-migi.RailAngyerApp"
PLATFORM = "IOS"

# 6.7インチ（1290×2796）を1組入れれば、App Store Connect が小さい端末ぶんへ縮めて使う。
#
# **`APP_IPHONE_69` は API が受け取らない**（2026-08 時点。POST すると 409 で
# 「有効な値は…」と一覧を返してくる。iPhone では 67 がいちばん大きい）。
# 撮るのは 6.9インチのシミュレータでよく、`shoot-screenshots.sh` が
# 1290×2796 に直してから渡す
DISPLAY_TYPE = "APP_IPHONE_67"
# Appプレビュー（動画）の枠。スクリーンショットとは別の名前を使う
PREVIEW_TYPE = "IPHONE_67"
SCREENSHOT_SIZE = (1290, 2796)


def load_asc():
    """JWT の作り方と鍵の探し方は asc-crashes.py に一本化してある"""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "asc-crashes.py")
    spec = importlib.util.spec_from_file_location("asc", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def request(method: str, path: str, token: str, body: dict | None = None,
            raw: bytes | None = None, headers: dict | None = None,
            authorize: bool = True) -> dict:
    url = path if path.startswith("http") else API + path
    data = raw if raw is not None else (json.dumps(body).encode() if body else None)
    # **絵の実体を置きに行く先には Bearer を付けない。** 置き場は Apple の
    # 署名付きURL（AWS 形式）で、余計な Authorization を足すと署名と食い違って 400 になる
    head = {"Authorization": f"Bearer {token}"} if authorize else {}
    if body is not None:
        head["Content-Type"] = "application/json"
    head.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=head, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            text = response.read().decode()
            return json.loads(text) if text else {}
    except urllib.error.HTTPError as error:
        detail = error.read().decode()
        try:
            first = json.loads(detail)["errors"][0]
            detail = f'{first.get("title", "")} — {first.get("detail", "")}'
        except Exception:
            detail = detail[:400]
        raise SystemExit(f"APIが {error.code} を返しました（{method} {path}）\n{detail}")


def get(path: str, token: str) -> dict:
    """**無いものは 404 で返る。** 価格や配信する国は「まだ決めていない」を
    404 で表すので、例外にせず空として扱う"""
    try:
        return request("GET", path, token)
    except SystemExit as error:
        if "が 404 を返しました" in str(error):
            return {}
        raise


def app_id(token: str) -> str:
    data = get(f"/v1/apps?filter[bundleId]={BUNDLE_ID}", token).get("data", [])
    if not data:
        raise SystemExit(f"アプリが見つかりません: {BUNDLE_ID}")
    return data[0]["id"]


def editable_version(token: str, app: str) -> dict:
    """いま編集できる（＝まだ出していない）バージョン"""
    versions = get(f"/v1/apps/{app}/appStoreVersions?limit=10", token).get("data", [])
    for version in versions:
        state = version["attributes"].get("appVersionState")
        if state in ("PREPARE_FOR_SUBMISSION", "DEVELOPER_REJECTED",
                     "REJECTED", "METADATA_REJECTED", "INVALID_BINARY"):
            return version
    if versions:
        return versions[0]
    raise SystemExit("バージョンがありません。App Store Connect で作ってください")


def localizations(token: str, version_id: str) -> list[dict]:
    return get(f"/v1/appStoreVersions/{version_id}/appStoreVersionLocalizations",
               token).get("data", [])


def screenshot_sets(token: str, localization_id: str) -> list[dict]:
    return get(f"/v1/appStoreVersionLocalizations/{localization_id}/appScreenshotSets",
               token).get("data", [])


def screenshots(token: str, set_id: str) -> list[dict]:
    return get(f"/v1/appScreenshotSets/{set_id}/appScreenshots", token).get("data", [])


# --- 見る ------------------------------------------------------------------

def show(token: str, app: str) -> None:
    version = editable_version(token, app)
    attributes = version["attributes"]
    print(f"アプリ: {BUNDLE_ID}（{app}）")
    print(f"バージョン: {attributes.get('versionString')} / "
          f"状態: {attributes.get('appVersionState')} / "
          f"公開の仕方: {attributes.get('releaseType')}")

    blockers: list[str] = []

    build = get(f"/v1/appStoreVersions/{version['id']}/build", token).get("data")
    latest = get(f"/v1/builds?filter[app]={app}&sort=-version&limit=1",
                 token).get("data", [])
    newest = latest[0]["attributes"].get("version") if latest else None
    if build:
        attached = build["attributes"].get("version")
        print(f"ビルド: {attached}（{build['attributes'].get('uploadedDate')}）"
              f"{'' if attached == newest else f' ← 最新は {newest}'}")
        # **古いビルドのまま出すのがいちばん怖い。** 出したあとで気づいても、
        # 審査を取り下げて出し直すことになる
        if newest and attached != newest:
            blockers.append(f"ビルドを {newest} に付け替える"
                            f"（asc-release.py --push --build {newest}）")
    else:
        print(f"ビルド: **未紐づけ**（最新は {newest}）")
        blockers.append(f"ビルドを紐づける（asc-release.py --push --build {newest}）")

    for localization in localizations(token, version["id"]):
        locale = localization["attributes"]["locale"]
        has_description = bool(localization["attributes"].get("description"))
        print(f"文面[{locale}]: 説明{'あり' if has_description else '**なし**'}")
        if not has_description:
            blockers.append(f"{locale} の説明を入れる（asc-release.py --push）")

        found = False
        for shot_set in screenshot_sets(token, localization["id"]):
            kind = shot_set["attributes"]["screenshotDisplayType"]
            count = len(screenshots(token, shot_set["id"]))
            print(f"  スクリーンショット[{kind}]: {count}枚")
            if kind == DISPLAY_TYPE and count > 0:
                found = True
        if not found:
            print(f"  スクリーンショット[{DISPLAY_TYPE}]: **なし**")
            blockers.append(f"{locale} に {DISPLAY_TYPE}"
                            f"（{SCREENSHOT_SIZE[0]}×{SCREENSHOT_SIZE[1]}）を1枚以上入れる"
                            "（--screenshots <dir>）")

    # **「コンテンツ配信権」が空だと提出できない。** App Store Connect は
    # 何が足りないかを言わず「バージョンが有効な状態でない」としか返さないので、
    # 見落とすと原因探しに時間を取られる
    rights = get(f"/v1/apps/{app}", token).get("data", {}) \
        .get("attributes", {}).get("contentRightsDeclaration")
    print(f"コンテンツ配信権: {rights or '**未回答**'}")
    if not rights:
        blockers.append("コンテンツ配信権に答える（App情報 → コンテンツ配信権）")

    info = get(f"/v1/apps/{app}/appInfos", token).get("data", [])
    if info:
        rating = get(f"/v1/appInfos/{info[0]['id']}/ageRatingDeclaration",
                     token).get("data")
        answered = sum(1 for value in (rating or {}).get("attributes", {}).values()
                       if value not in (None, ""))
        print(f"年齢レーティング: {answered}項目に回答済み")
        if answered == 0:
            blockers.append("年齢レーティングに回答する（asc-release.py が扱える）")

        # **カテゴリが空のままだと提出そのものが弾かれる**（バージョンが
        # 「有効な状態でない」と言われるだけで、何が足りないかは教えてくれない）
        category = get(f"/v1/appInfos/{info[0]['id']}/primaryCategory",
                       token).get("data")
        print(f"カテゴリ: {category['id'] if category else '**未設定**'}")
        if not category:
            blockers.append("カテゴリを決める（ゲームなら副カテゴリも2つ要る）")

    review = get(f"/v1/appStoreVersions/{version['id']}/appStoreReviewDetail",
                 token).get("data")
    print(f"審査への連絡先: {'あり' if review else '**未設定**'}")
    if not review:
        blockers.append("審査への連絡先（氏名・電話・メール）を入れる")

    for path, label, what in (
            (f"/v1/apps/{app}/appPriceSchedule", "価格", "価格を決める（無料でも設定が要る）"),
            (f"/v1/apps/{app}/appAvailabilityV2", "配信する国", "配信する国を決める")):
        found = get(path, token) if True else None
        ok = bool(found.get("data")) if isinstance(found, dict) else False
        print(f"{label}: {'あり' if ok else '**未設定**'}")
        if not ok:
            blockers.append(what)

    submissions = get(f"/v1/reviewSubmissions?filter[app]={app}&limit=5",
                      token).get("data", [])
    if submissions:
        for submission in submissions:
            print(f"審査提出: {submission['attributes'].get('state')}"
                  f"（{submission['id']}）")
    else:
        print("審査提出: まだ無し")

    print("\n--- 人がブラウザで入れるもの（APIに口が無い）---")
    print("・「Appのプライバシー」の申告")
    print("・契約／銀行口座／税務情報（無料アプリなら不要）")

    if blockers:
        print("\n--- 出す前に足りないもの ---")
        for line in blockers:
            print(f"・{line}")
    else:
        print("\n足りないものは見つかりませんでした。--submit で出せます")


# --- スクリーンショット ------------------------------------------------------

def ensure_set(token: str, localization_id: str, apply: bool) -> str | None:
    for shot_set in screenshot_sets(token, localization_id):
        if shot_set["attributes"]["screenshotDisplayType"] == DISPLAY_TYPE:
            return shot_set["id"]
    if not apply:
        print(f"  （作る）スクリーンショットの枠 {DISPLAY_TYPE}")
        return None
    body = {"data": {"type": "appScreenshotSets",
                     "attributes": {"screenshotDisplayType": DISPLAY_TYPE},
                     "relationships": {"appStoreVersionLocalization": {
                         "data": {"type": "appStoreVersionLocalizations",
                                  "id": localization_id}}}}}
    return request("POST", "/v1/appScreenshotSets", token, body)["data"]["id"]


# --- 言語ごとの文面 ----------------------------------------------------------

STORE_TEXT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              "RailAngyerApp", "AppStore")

# **App Store Connect の言語コードは、アプリの中の呼び名と少し違う。**
# 地域まで書かないと 409 で「The language specified is not listed for localization」と返る
# （`de` ではなく `de-DE`。`ja` `ko` `ru` `hi` `zh-Hans` はそのままで通る）。
# リポジトリのフォルダ名はアプリ側（`AppLanguage`）に合わせてあるので、送るときに直す
ASC_LOCALE = {
    "de": "de-DE", "en": "en-US", "es": "es-ES", "fr": "fr-FR",
    "nl": "nl-NL", "pt": "pt-BR", "it": "it", "zh-Hant": "zh-Hant",
}


def asc_locale(name: str) -> str:
    return ASC_LOCALE.get(name, name)


def repo_locale(name: str) -> str:
    """App Store 側のコードから、リポジトリのフォルダ名へ戻す"""
    for short, full in ASC_LOCALE.items():
        if full == name:
            return short
    return name


# App Store Connect の欄と、リポジトリのファイル名の対応
TEXT_FIELDS = {
    "description": "description.txt",
    "keywords": "keywords.txt",
    "promotionalText": "promotional.txt",
    "supportUrl": "support-url.txt",
    "marketingUrl": "support-url.txt",
    "whatsNew": "whats-new.txt",
}


def store_text(locale: str) -> dict[str, str]:
    """`AppStore/<locale>/*.txt` を読む。**文面の正はリポジトリ側**"""
    folder = os.path.join(STORE_TEXT_DIR, locale)
    if not os.path.isdir(folder):
        return {}
    found = {}
    for field, name in TEXT_FIELDS.items():
        path = os.path.join(folder, name)
        if os.path.exists(path):
            found[field] = open(path, encoding="utf-8").read().strip()
    return found


def push_localizations(token: str, app: str, apply: bool) -> None:
    """`AppStore/` にある言語ぶんのロケールを作り、文面を入れる。
    **すでにある言語は文面だけ入れ直す**（消して作り直さない）"""
    version = editable_version(token, app)
    existing = {loc["attributes"]["locale"]: loc["id"]
                for loc in localizations(token, version["id"])}
    wanted = sorted(name for name in os.listdir(STORE_TEXT_DIR)
                    if os.path.isdir(os.path.join(STORE_TEXT_DIR, name))
                    and store_text(name).get("description"))

    print(f"リポジトリにある言語: {' '.join(wanted)}")
    print(f"App Store にある言語: {' '.join(sorted(existing)) or 'なし'}")

    failed: list[str] = []
    for folder in wanted:
        locale = asc_locale(folder)
        texts = store_text(folder)
        # **初回リリースではリリースノートを送れない**（欄そのものが編集できない）
        if attributes_reject_whats_new(token, version):
            texts.pop("whatsNew", None)

        label = locale if locale == folder else f"{folder}→{locale}"
        # **1言語が転んでも残りは進める。** 対応していない言語が混じっていても、
        # そこで止まると入った言語と入らない言語が混ざって分かりづらくなる
        try:
            if locale in existing:
                print(f"[{label}] 文面を入れ直す（{len(texts)}項目）")
                if apply:
                    request("PATCH", f"/v1/appStoreVersionLocalizations/{existing[locale]}",
                            token, {"data": {"type": "appStoreVersionLocalizations",
                                             "id": existing[locale], "attributes": texts}})
            else:
                print(f"[{label}] **新しく作る**（{len(texts)}項目）")
                if apply:
                    body = {"data": {"type": "appStoreVersionLocalizations",
                                     "attributes": {**texts, "locale": locale},
                                     "relationships": {"appStoreVersion": {
                                         "data": {"type": "appStoreVersions",
                                                  "id": version["id"]}}}}}
                    request("POST", "/v1/appStoreVersionLocalizations", token, body)
        except SystemExit as error:
            print(f"  ⚠️ {locale} は入りませんでした: {str(error).splitlines()[-1]}")
            failed.append(locale)

    if not apply:
        print("\n（--yes を付けると実際に作って入れます）")
    elif failed:
        raise SystemExit(f"\n入らなかった言語: {' '.join(failed)}")


def upload_preview(token: str, app: str, path: str, locale: str, apply: bool) -> None:
    """Appプレビュー（動画）を1つの言語に入れる。

    **必須ではない。** 無くても審査は通る。入れるなら 15〜30秒・886×1920。
    置き換えるときは古いものを消してから入れる（1つの枠に3つまで入るが、
    黙って増えると意図しない並びになる）。

    > ⚠️ **Apple は実機で撮ることを求めている。** シミュレータの録画でも
    > 通ることは多いが、指摘される余地がある。
    """
    payload = open(path, "rb").read()
    name = os.path.basename(path)
    version = editable_version(token, app)
    target = None
    for item in localizations(token, version["id"]):
        if item["attributes"]["locale"] == locale:
            target = item
            break
    if not target:
        raise SystemExit(f"{locale} の文面がありません（--localizations で作れます）")

    sets = get(f"/v1/appStoreVersionLocalizations/{target['id']}/appPreviewSets",
               token).get("data", [])
    existing = next((s for s in sets
                     if s["attributes"]["previewType"] == PREVIEW_TYPE), None)

    print(f"[{locale}] {name}（{len(payload) // 1024 // 1024}MB）を "
          f"{PREVIEW_TYPE} に入れる")
    if not apply:
        print("\n（--yes を付けると実際に入れます）")
        return

    if existing:
        for old in get(f"/v1/appPreviewSets/{existing['id']}/appPreviews",
                       token).get("data", []):
            request("DELETE", f"/v1/appPreviews/{old['id']}", token)
            print(f"  消す: {old['attributes'].get('fileName')}")
        set_id = existing["id"]
    else:
        set_id = request("POST", "/v1/appPreviewSets", token, {
            "data": {"type": "appPreviewSets",
                     "attributes": {"previewType": PREVIEW_TYPE},
                     "relationships": {"appStoreVersionLocalization": {
                         "data": {"type": "appStoreVersionLocalizations",
                                  "id": target["id"]}}}}})["data"]["id"]
        print("  枠を作りました")

    reserved = request("POST", "/v1/appPreviews", token, {
        "data": {"type": "appPreviews",
                 "attributes": {"fileName": name, "fileSize": len(payload)},
                 "relationships": {"appPreviewSet": {
                     "data": {"type": "appPreviewSets", "id": set_id}}}}})
    preview_id = reserved["data"]["id"]
    for operation in reserved["data"]["attributes"]["uploadOperations"]:
        offset = operation["offset"]
        chunk = payload[offset:offset + operation["length"]]
        headers = {h["name"]: h["value"] for h in operation.get("requestHeaders", [])}
        request(operation["method"], operation["url"], token,
                raw=chunk, headers=headers, authorize=False)
    request("PATCH", f"/v1/appPreviews/{preview_id}", token, {
        "data": {"type": "appPreviews", "id": preview_id,
                 "attributes": {"uploaded": True,
                                "sourceFileChecksum":
                                    hashlib.md5(payload).hexdigest()}}})
    print("  入れました（Apple 側の変換に数分かかります）")


def push_app_info(token: str, app: str, apply: bool) -> None:
    """アプリの名前とサブタイトルを、言語ごとに入れる。

    > ⚠️ **説明文とは置き場が違う。** 説明・キーワードはバージョンにぶら下がる
    > （`appStoreVersionLocalizations`）が、**名前とサブタイトルはアプリ本体**に
    > ぶら下がる（`appInfoLocalizations`）。前者だけ入れていたため、
    > **どの言語で開いても名前が日本語のまま**で、サブタイトルは日本語にしか無かった。

    名前もサブタイトルも30文字まで。超えると 409 で弾かれる。
    """
    info = get(f"/v1/apps/{app}/appInfos", token).get("data", [])
    if not info:
        raise SystemExit("appInfo が取れません")
    info_id = info[0]["id"]
    existing = {x["attributes"]["locale"]: x for x in
                get(f"/v1/appInfos/{info_id}/appInfoLocalizations?limit=50",
                    token).get("data", [])}

    for folder in sorted(os.listdir(STORE_TEXT_DIR)):
        directory = os.path.join(STORE_TEXT_DIR, folder)
        if not os.path.isdir(directory):
            continue
        texts = {}
        for field, name in (("name", "name.txt"), ("subtitle", "subtitle.txt")):
            path = os.path.join(directory, name)
            if os.path.exists(path):
                texts[field] = open(path, encoding="utf-8").read().strip()
        if not texts:
            continue

        locale = asc_locale(folder)
        label = locale if locale == folder else f"{folder}→{locale}"
        print(f"[{label}] {texts.get('name', '')} / {texts.get('subtitle', '')}")
        if not apply:
            continue

        if locale in existing:
            item_id = existing[locale]["id"]
            request("PATCH", f"/v1/appInfoLocalizations/{item_id}", token,
                    {"data": {"type": "appInfoLocalizations", "id": item_id,
                              "attributes": texts}})
        else:
            request("POST", "/v1/appInfoLocalizations", token,
                    {"data": {"type": "appInfoLocalizations",
                              "attributes": {**texts, "locale": locale},
                              "relationships": {"appInfo": {
                                  "data": {"type": "appInfos", "id": info_id}}}}})

    if not apply:
        print("\n（--yes を付けると実際に入れます）")


def set_primary_locale(token: str, app: str, locale: str, apply: bool) -> None:
    """ストアの主要言語。**その言語が用意されていない国では、ここの文面が出る**"""
    now = get(f"/v1/apps/{app}", token).get("data", {}) \
        .get("attributes", {}).get("primaryLocale")
    print(f"主要言語: {now} → {locale}")
    if apply:
        request("PATCH", f"/v1/apps/{app}", token,
                {"data": {"type": "apps", "id": app,
                          "attributes": {"primaryLocale": locale}}})
        print("入れました")
    else:
        print("\n（--yes を付けると実際に入れます）")


def attributes_reject_whats_new(token: str, version: dict) -> bool:
    """初回リリースかどうか。まだ公開されたことが無ければリリースノートは送れない"""
    return version["attributes"].get("appVersionState") == "PREPARE_FOR_SUBMISSION" \
        and version["attributes"].get("versionString", "").startswith("1.0")


def images_in(directory: str) -> list[str]:
    return sorted(f for f in os.listdir(directory)
                  if f.lower().endswith((".png", ".jpg", ".jpeg")))


def upload_screenshots(token: str, app: str, directory: str, apply: bool) -> None:
    """**言語ごとの入れ子があればそれを使う。**
    `<dir>/ja/*.png` `<dir>/en/*.png` … の形なら、それぞれの言語へ入れる。
    直下に画像が置いてあるだけなら、全部の言語に同じものを入れる（従来どおり）"""
    by_locale = {name: os.path.join(directory, name)
                 for name in sorted(os.listdir(directory))
                 if os.path.isdir(os.path.join(directory, name))
                 and images_in(os.path.join(directory, name))}
    shared = images_in(directory)
    if not by_locale and not shared:
        raise SystemExit(f"画像がありません: {directory}")

    version = editable_version(token, app)
    for localization in localizations(token, version["id"]):
        locale = localization["attributes"]["locale"]
        # フォルダ名はアプリ側の呼び名（`de`）、App Store 側は `de-DE`。どちらでも拾う
        source = (by_locale.get(locale) or by_locale.get(repo_locale(locale))
                  or (directory if shared else None))
        if source is None:
            print(f"[{locale}] この言語の絵がありません"
                  f"（{directory}/{repo_locale(locale)} を探しました）")
            continue
        files = images_in(source)
        if len(files) > 10:
            raise SystemExit(f"1つの枠に入れられるのは10枚までです（{locale} に{len(files)}枚）")
        print(f"[{locale}] {len(files)}枚　←　{source}")
        set_id = ensure_set(token, localization["id"], apply)

        if set_id:
            for existing in screenshots(token, set_id):
                name = existing["attributes"].get("fileName")
                if apply:
                    request("DELETE", f"/v1/appScreenshots/{existing['id']}", token)
                print(f"  消す: {name}")

        for name in files:
            path = os.path.join(source, name)
            payload = open(path, "rb").read()
            print(f"  入れる: {name}（{len(payload) // 1024}KB）")
            if not apply or not set_id:
                continue

            reserved = request("POST", "/v1/appScreenshots", token, {
                "data": {"type": "appScreenshots",
                         "attributes": {"fileName": name, "fileSize": len(payload)},
                         "relationships": {"appScreenshotSet": {
                             "data": {"type": "appScreenshotSets", "id": set_id}}}}})
            shot_id = reserved["data"]["id"]
            for operation in reserved["data"]["attributes"]["uploadOperations"]:
                offset = operation["offset"]
                chunk = payload[offset:offset + operation["length"]]
                headers = {h["name"]: h["value"] for h in operation.get("requestHeaders", [])}
                request(operation["method"], operation["url"], token,
                        raw=chunk, headers=headers, authorize=False)
            request("PATCH", f"/v1/appScreenshots/{shot_id}", token, {
                "data": {"type": "appScreenshots", "id": shot_id,
                         "attributes": {"uploaded": True,
                                        "sourceFileChecksum":
                                            hashlib.md5(payload).hexdigest()}}})

    if not apply:
        print("\n（--yes を付けると実際に入れ替えます）")


# --- 審査へ出す --------------------------------------------------------------

def submit(token: str, app: str, apply: bool) -> None:
    version = editable_version(token, app)
    attributes = version["attributes"]
    print(f"出すもの: バージョン {attributes.get('versionString')}"
          f"（{attributes.get('appVersionState')}）")

    # **中身の空の入れ物は使い回す。** 一度作ると API からは消せず
    # （DELETE も取り消しも通らない）、作り直すと空の入れ物が溜まっていく
    reuse = None
    for candidate in get(f"/v1/reviewSubmissions?filter[app]={app}"
                         "&filter[state]=READY_FOR_REVIEW,WAITING_FOR_REVIEW,IN_REVIEW"
                         "&include=items", token).get("data", []):
        items = (candidate.get("relationships", {}).get("items", {}).get("data")) or []
        if items:
            state = candidate["attributes"].get("state")
            raise SystemExit(f"すでに審査に出ています（{state}）。二重に出せません")
        reuse = candidate["id"]

    if not apply:
        print("1. 提出の入れ物を作る（POST /v1/reviewSubmissions）")
        print("2. このバージョンを中身として足す（POST /v1/reviewSubmissionItems）")
        print("3. 提出する（PATCH submitted=true）")
        print("\n（--yes を付けると実際に出します）")
        return

    if reuse:
        submission_id = reuse
        print(f"1. 空いている入れ物を使います: {submission_id}")
    else:
        submission = request("POST", "/v1/reviewSubmissions", token, {
            "data": {"type": "reviewSubmissions",
                     "attributes": {"platform": PLATFORM},
                     "relationships": {"app": {"data": {"type": "apps", "id": app}}}}})
        submission_id = submission["data"]["id"]
        print(f"1. 入れ物を作りました: {submission_id}")

    request("POST", "/v1/reviewSubmissionItems", token, {
        "data": {"type": "reviewSubmissionItems",
                 "relationships": {
                     "reviewSubmission": {"data": {"type": "reviewSubmissions",
                                                   "id": submission_id}},
                     "appStoreVersion": {"data": {"type": "appStoreVersions",
                                                  "id": version["id"]}}}}})
    print("2. バージョンを足しました")

    done = request("PATCH", f"/v1/reviewSubmissions/{submission_id}", token, {
        "data": {"type": "reviewSubmissions", "id": submission_id,
                 "attributes": {"submitted": True}}})
    print(f"3. 出しました: {done['data']['attributes'].get('state')}")


# --- カテゴリと配信する国 ----------------------------------------------------

def set_categories(token: str, app: str, names: list[str], apply: bool) -> None:
    """主カテゴリと副カテゴリを決める。
    **`GAMES` を選ぶと副カテゴリは2つ要る**（`GAMES_BOARD` のような子カテゴリ）。
    それ以外は主だけでよく、副は付けても付けなくてもよい"""
    info = get(f"/v1/apps/{app}/appInfos", token).get("data", [])
    if not info:
        raise SystemExit("appInfo が取れません")
    info_id = info[0]["id"]

    relationships = {"primaryCategory": {
        "data": {"type": "appCategories", "id": names[0]}}}
    if len(names) > 1:
        relationships["secondaryCategory"] = {
            "data": {"type": "appCategories", "id": names[1]}}

    print(f"主カテゴリ: {names[0]}")
    print(f"副カテゴリ: {names[1] if len(names) > 1 else '（付けない）'}")
    if apply:
        request("PATCH", f"/v1/appInfos/{info_id}", token,
                {"data": {"type": "appInfos", "id": info_id,
                          "relationships": relationships}})
        print("入れました")
    else:
        print("\n（--yes を付けると実際に入れます）")


def set_availability(token: str, app: str, wanted: list[str], apply: bool) -> None:
    """配信する国。`world` で全世界。
    **これは v2 の口**（`/v2/appAvailabilities`）で、国ぶんの本体を
    `included` に並べて一度に送る。1国だけ足す口は無い"""
    territories = [t["id"] for t in
                   get("/v1/territories?limit=200", token).get("data", [])]
    chosen = territories if wanted == ["world"] else wanted
    unknown = [t for t in chosen if t not in territories]
    if unknown:
        raise SystemExit(f"知らない国コードです: {' '.join(unknown)}")

    print(f"配信する国: {len(chosen)}か国"
          f"{'（全世界）' if chosen == territories else '（' + ' '.join(chosen) + '）'}")
    # **これから増える国にも出すか。** 全世界を選んだなら、後から
    # App Store に加わった国にも自動で並ぶほうが自然
    open_to_new = chosen == territories
    print(f"これから増える国: {'出す' if open_to_new else '出さない'}")

    if not apply:
        print("\n（--yes を付けると実際に入れます）")
        return

    # **仮のIDは `${…}` の形でなければならない**（`$AFG` だと 409 で
    # 「invalid format」と返る）。中括弧を忘れやすいので f-string にしない
    included = [{"type": "territoryAvailabilities", "id": "${" + code + "}",
                 "attributes": {"available": True},
                 "relationships": {"territory": {
                     "data": {"type": "territories", "id": code}}}}
                for code in chosen]
    request("POST", "/v2/appAvailabilities", token, {
        "data": {"type": "appAvailabilities",
                 "attributes": {"availableInNewTerritories": open_to_new},
                 "relationships": {
                     "app": {"data": {"type": "apps", "id": app}},
                     "territoryAvailabilities": {
                         "data": [{"type": "territoryAvailabilities", "id": item["id"]}
                                  for item in included]}}},
        "included": included})
    print("入れました")


def set_content_rights(token: str, app: str, uses: bool, apply: bool) -> None:
    """コンテンツ配信権。**空のままだと提出できない。**

    聞かれているのは「第三者のコンテンツを含むか、含むなら権利があるか」。
    このアプリは駅の座標（国土数値情報）と地図（OpenStreetMap 由来の表示）を
    載せていて、出典も画面に出している（`AttributionView`）ので
    「含む・権利あり」が素直"""
    value = "USES_THIRD_PARTY_CONTENT" if uses else "DOES_NOT_USE_THIRD_PARTY_CONTENT"
    print(f"コンテンツ配信権: {value}")
    if apply:
        request("PATCH", f"/v1/apps/{app}", token,
                {"data": {"type": "apps", "id": app,
                          "attributes": {"contentRightsDeclaration": value}}})
        print("入れました")
    else:
        print("\n（--yes を付けると実際に入れます）")


def main() -> None:
    parser = argparse.ArgumentParser(description="App Store の審査提出まわり")
    parser.add_argument("--show", action="store_true", help="足りないものを並べる")
    parser.add_argument("--localizations", action="store_true",
                        help="AppStore/<言語>/ の文面でロケールを作る・入れ直す")
    parser.add_argument("--screenshots", metavar="DIR", help="スクリーンショットを入れ替える")
    parser.add_argument("--category", nargs="+", metavar="ID",
                        help="主カテゴリ（と副カテゴリ）を決める 例: NAVIGATION HEALTH_AND_FITNESS")
    parser.add_argument("--territories", nargs="+", metavar="国",
                        help="配信する国。world で全世界 例: --territories world")
    parser.add_argument("--preview", metavar="MP4",
                        help="Appプレビュー（動画）を入れる")
    parser.add_argument("--preview-locale", default="ja", metavar="言語",
                        help="どの言語に入れるか（既定 ja）")
    parser.add_argument("--app-info", action="store_true",
                        help="名前とサブタイトルを言語ごとに入れる")
    parser.add_argument("--primary-locale", metavar="言語",
                        help="ストアの主要言語を決める 例: en-US")
    parser.add_argument("--content-rights", choices=["uses", "none"],
                        help="コンテンツ配信権に答える（uses=第三者のものを含む）")
    parser.add_argument("--submit", action="store_true", help="審査へ出す")
    parser.add_argument("--yes", action="store_true",
                        help="実際に送る（付けないあいだは何も書き込まない）")
    args = parser.parse_args()

    asc = load_asc()
    token = asc.make_token(*asc.find_key())
    app = app_id(token)

    if args.localizations:
        push_localizations(token, app, args.yes)
    elif args.screenshots:
        upload_screenshots(token, app, args.screenshots, args.yes)
    elif args.category:
        set_categories(token, app, args.category, args.yes)
    elif args.territories:
        set_availability(token, app, args.territories, args.yes)
    elif args.preview:
        upload_preview(token, app, args.preview, args.preview_locale, args.yes)
    elif args.app_info:
        push_app_info(token, app, args.yes)
    elif args.primary_locale:
        set_primary_locale(token, app, args.primary_locale, args.yes)
    elif args.content_rights:
        set_content_rights(token, app, args.content_rights == "uses", args.yes)
    elif args.submit:
        submit(token, app, args.yes)
    else:
        show(token, app)


if __name__ == "__main__":
    main()
