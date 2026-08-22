#!/usr/bin/env python3
"""応援（App内課金）の商品を App Store Connect に用意する。

    python3 tools/asc-tips.py --show          # いま何が登録されているか
    python3 tools/asc-tips.py --create        # 何を作るか見せるだけ
    python3 tools/asc-tips.py --create --yes  # 実際に作る

**既定は「送らない」。** `--yes` を付けたときだけ書き込む。

> ⚠️ **アプリ側に商品IDを書いただけでは何も出ない。**
> App Store Connect に同じIDの商品が無いと、`Product.products(for:)` は
> 空の配列を返し、応援の画面は「準備中」のまま黙って終わる。
> 実際、`TipJar.productIDs` に3つ書いてあったのに ASC 側は**0件**だった。

作るもの（`TipJar.productIDs` と合わせること）
------------------------------------------------
- `com.nonmigi.railangyer.tip300`  ¥300    コーヒー1杯ぶん
- `com.nonmigi.railangyer.tip2980` ¥2,980  しっかり応援

**製品IDはバンドルIDと揃えられない。** 使えるのは英数字・アンダースコア・
ピリオドだけで、**ハイフンが入らない**（`com.non-migi.…` は 409 で弾かれる）。

どちらも **Consumable（消耗型）**。機能は何も解放しないので復元の導線が要らず、
何度でも応援できる（`TipJar.swift` の先頭に理由を書いてある）。

自動化できないもの
------------------
- **審査用のスクリーンショット**。App内課金は1件ごとに1枚必要で、
  これが無いと審査に出せない。画像そのものは用意する必要がある
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name: str):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"),
                                                  os.path.join(HERE, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


submit = load("asc-submit")
request, get = submit.request, submit.get

# 表に出る名前は30文字まで、説明は45文字まで。**超えると 409 で弾かれる**
TIPS = {
    "tip300": {
        "price": 300,
        "reference": "Tip 300 yen (coffee)",
        "text": {
            "ja":        ("コーヒー1杯ぶん", "開発者にコーヒー1杯ぶんの応援を送ります。"),
            "en-US":     ("A cup of coffee", "Send the developer a coffee-sized thank you."),
            "de-DE":     ("Eine Tasse Kaffee", "Ein kleines Dankeschön an den Entwickler."),
            "es-ES":     ("Un café", "Envía al desarrollador un pequeño agradecimiento."),
            "fr-FR":     ("Un café", "Offrez un petit merci au développeur."),
            "hi":        ("एक कप कॉफ़ी", "डेवलपर को छोटा-सा धन्यवाद भेजें।"),
            "ko":        ("커피 한 잔", "개발자에게 커피 한 잔의 응원을 보냅니다."),
            "ru":        ("Чашка кофе", "Небольшая благодарность разработчику."),
            "zh-Hans":   ("一杯咖啡", "给开发者送上一杯咖啡的支持。"),
        },
    },
    "tip2980": {
        "price": 2980,
        "reference": "Tip 2980 yen (big support)",
        "text": {
            "ja":        ("しっかり応援", "開発者をしっかり応援します。"),
            "en-US":     ("Big support", "Give the developer a generous thank you."),
            "de-DE":     ("Große Unterstützung", "Ein großzügiges Dankeschön an den Entwickler."),
            "es-ES":     ("Gran apoyo", "Envía al desarrollador un agradecimiento generoso."),
            "fr-FR":     ("Grand soutien", "Offrez un généreux merci au développeur."),
            "hi":        ("बड़ा सहयोग", "डेवलपर को बड़ा धन्यवाद भेजें।"),
            "ko":        ("든든한 응원", "개발자를 든든하게 응원합니다."),
            "ru":        ("Большая поддержка", "Щедрая благодарность разработчику."),
            "zh-Hans":   ("鼎力支持", "给开发者送上一份厚厚的支持。"),
        },
    },
}

BASE_TERRITORY = "JPN"


def existing(token: str, app: str) -> dict[str, dict]:
    data = get(f"/v1/apps/{app}/inAppPurchasesV2?limit=50", token).get("data", [])
    return {x["attributes"]["productId"]: x for x in data}


def show(token: str, app: str) -> None:
    found = existing(token, app)
    print(f"App Store Connect の App内課金: {len(found)} 件")
    for product_id, item in sorted(found.items()):
        attributes = item["attributes"]
        print(f"  {product_id}  {attributes.get('inAppPurchaseType')}  "
              f"{attributes.get('state')}")
        locales = get(f"/v2/inAppPurchases/{item['id']}/inAppPurchaseLocalizations"
                      "?limit=50", token).get("data", [])
        print(f"    文面: {' '.join(sorted(l['attributes']['locale'] for l in locales))}"
              or "    文面: なし")
        schedule = get(f"/v2/inAppPurchases/{item['id']}/iapPriceSchedule", token).get("data")
        print(f"    値段: {'設定済み' if schedule else '**未設定**'}")
        shots = get(f"/v2/inAppPurchases/{item['id']}"
                    "/appStoreReviewScreenshot", token).get("data")
        print(f"    審査用の絵: {'あり' if shots else '**なし**（これが無いと審査に出せません）'}")

    missing = [name for name in TIPS
               if f"com.nonmigi.railangyer.{name}" not in found]
    if missing:
        print(f"\n足りない商品: {' '.join(missing)}（--create で作れます）")
    # **アプリ側と食い違っていないか見る。** ここがずれると画面が黙って空になる
    print("\nアプリ側（TipJar.productIDs）と突き合わせ:")
    tip_jar = os.path.join(os.path.dirname(HERE), "RailAngyerApp", "Sources",
                           "Game", "TipJar.swift")
    wanted = [line.split('"')[1] for line in open(tip_jar, encoding="utf-8")
              if '"com.nonmigi.railangyer.tip' in line]
    for product_id in wanted:
        print(f"  {product_id}: {'ある' if product_id in found else '**ASC に無い**'}")


def price_point(token: str, iap_id: str, yen: int) -> str:
    """その金額にあたる値段の札を探す。**無ければ近いものを見せて止まる**

    > ⚠️ **1回では取り切れない。** 値段の札は800近くあり、`limit` の上限は200。
    > 最初の200件だけを見ると「¥2,980 は無い」と誤って判断してしまう
    > （実際、それで近い額として ¥2,180 までしか出てこなかった）。
    > `links.next` を最後まで辿ること"""
    by_price = {}
    path = (f"/v2/inAppPurchases/{iap_id}/pricePoints"
            f"?filter[territory]={BASE_TERRITORY}&limit=200")
    while path:
        page = get(path, token)
        for point in page.get("data", []):
            raw = point["attributes"].get("customerPrice")
            try:
                by_price[int(float(raw))] = point["id"]
            except (TypeError, ValueError):
                continue
        path = page.get("links", {}).get("next")
    if yen in by_price:
        return by_price[yen]
    near = sorted(by_price, key=lambda v: abs(v - yen))[:6]
    raise SystemExit(f"¥{yen} の値段がありません。近いもの: "
                     + " ".join(f"¥{v}" for v in sorted(near)))


def set_price(token: str, iap_id: str, yen: int) -> None:
    """値段を1つだけ入れる。始まりの日を空にすると「いまから」になる"""
    point = price_point(token, iap_id, yen)
    request("POST", "/v1/inAppPurchasePriceSchedules", token, {
        "data": {"type": "inAppPurchasePriceSchedules",
                 "relationships": {
                     "inAppPurchase": {"data": {"type": "inAppPurchases",
                                                "id": iap_id}},
                     "baseTerritory": {"data": {"type": "territories",
                                                "id": BASE_TERRITORY}},
                     "manualPrices": {"data": [{"type": "inAppPurchasePrices",
                                                "id": "${price}"}]}}},
        "included": [{"type": "inAppPurchasePrices", "id": "${price}",
                      "attributes": {"startDate": None},
                      "relationships": {
                          "inAppPurchaseV2": {"data": {"type": "inAppPurchases",
                                                       "id": iap_id}},
                          "inAppPurchasePricePoint": {
                              "data": {"type": "inAppPurchasePricePoints",
                                       "id": point}}}}]})
    print(f"  値段を入れました（¥{yen}）")


def upload_screenshot(token: str, app: str, path: str, apply: bool) -> None:
    """審査用の絵を、全部の商品に入れる。

    **公開されない。** 審査する人が「どこに課金があるか」を探すためだけの絵で、
    App Store には出ない。置き換えるときは古いものを消してから入れる"""
    payload = open(path, "rb").read()
    name = os.path.basename(path)
    print(f"入れる絵: {path}（{len(payload) // 1024}KB）")

    for product_id, item in sorted(existing(token, app).items()):
        iap_id = item["id"]
        old = get(f"/v2/inAppPurchases/{iap_id}/appStoreReviewScreenshot",
                  token).get("data")
        print(f"[{product_id}] {'入れ替える' if old else '入れる'}")
        if not apply:
            continue

        if old:
            request("DELETE",
                    f"/v1/inAppPurchaseAppStoreReviewScreenshots/{old['id']}", token)

        reserved = request("POST", "/v1/inAppPurchaseAppStoreReviewScreenshots", token, {
            "data": {"type": "inAppPurchaseAppStoreReviewScreenshots",
                     "attributes": {"fileName": name, "fileSize": len(payload)},
                     "relationships": {"inAppPurchaseV2": {
                         "data": {"type": "inAppPurchases", "id": iap_id}}}}})
        shot_id = reserved["data"]["id"]
        for operation in reserved["data"]["attributes"]["uploadOperations"]:
            offset = operation["offset"]
            chunk = payload[offset:offset + operation["length"]]
            headers = {h["name"]: h["value"]
                       for h in operation.get("requestHeaders", [])}
            # 置き場は署名付きURL。**Bearer を足すと署名と食い違って 400 になる**
            request(operation["method"], operation["url"], token,
                    raw=chunk, headers=headers, authorize=False)
        request("PATCH", f"/v1/inAppPurchaseAppStoreReviewScreenshots/{shot_id}",
                token, {"data": {"type": "inAppPurchaseAppStoreReviewScreenshots",
                                 "id": shot_id,
                                 "attributes": {"uploaded": True,
                                                "sourceFileChecksum":
                                                    hashlib.md5(payload).hexdigest()}}})
        print("  入れました")

    if not apply:
        print("\n（--yes を付けると実際に入れます）")


def create(token: str, app: str, apply: bool) -> None:
    found = existing(token, app)

    for name, tip in TIPS.items():
        product_id = f"com.nonmigi.railangyer.{name}"

        # **途中で止まった商品を拾い直せるようにする。** 商品と文面まで入って
        # 値段で落ちる、ということが実際に起きた。作り直しはできない
        # （製品IDは一度使うと変えられない）ので、足りないぶんだけ足す
        if product_id in found:
            iap_id = found[product_id]["id"]
            schedule = get(f"/v2/inAppPurchases/{iap_id}/iapPriceSchedule",
                           token).get("data")
            if schedule:
                print(f"[{product_id}] すでにあります")
                continue
            print(f"[{product_id}] 値段だけ入れ直す　¥{tip['price']}")
            if apply:
                set_price(token, iap_id, tip["price"])
            continue

        print(f"[{product_id}] 作る　¥{tip['price']}　消耗型　"
              f"文面{len(tip['text'])}言語")
        if not apply:
            continue

        created = request("POST", "/v2/inAppPurchases", token, {
            "data": {"type": "inAppPurchases",
                     "attributes": {"name": tip["reference"],
                                    "productId": product_id,
                                    "inAppPurchaseType": "CONSUMABLE",
                                    "familySharable": False,
                                    "reviewNote": "機能は解放しません。開発者への応援"
                                                  "（寄付）だけの消耗型アイテムです。"},
                     "relationships": {"app": {"data": {"type": "apps", "id": app}}}}})
        iap_id = created["data"]["id"]
        print(f"  作りました: {iap_id}")

        for locale, (label, detail) in tip["text"].items():
            request("POST", "/v1/inAppPurchaseLocalizations", token, {
                "data": {"type": "inAppPurchaseLocalizations",
                         "attributes": {"locale": locale, "name": label,
                                        "description": detail},
                         "relationships": {"inAppPurchaseV2": {
                             "data": {"type": "inAppPurchases", "id": iap_id}}}}})
        print(f"  文面を入れました（{len(tip['text'])}言語）")

        set_price(token, iap_id, tip["price"])

    if not apply:
        print("\n（--yes を付けると実際に作ります）")
    else:
        print("\n**審査用のスクリーンショットは別途必要です。**"
              "1商品につき1枚、無いと審査に出せません。")


def main() -> None:
    parser = argparse.ArgumentParser(description="応援（App内課金）の商品を用意する")
    parser.add_argument("--show", action="store_true", help="いまの登録を見る")
    parser.add_argument("--create", action="store_true", help="足りない商品を作る")
    parser.add_argument("--screenshot", metavar="PNG",
                        help="審査用の絵を全商品に入れる（公開されない）")
    parser.add_argument("--yes", action="store_true", help="実際に書き込む")
    args = parser.parse_args()

    asc = submit.load_asc()
    token = asc.make_token(*asc.find_key())
    app = submit.app_id(token)

    if args.screenshot:
        upload_screenshot(token, app, args.screenshot, args.yes)
    elif args.create:
        create(token, app, args.yes)
    else:
        show(token, app)


if __name__ == "__main__":
    main()
