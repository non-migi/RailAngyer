# App Store Connect でやること

更新日: 2026-09-03 ／ 状態の確認は `python3 tools/asc-submit.py --show`

**まず `--show` を叩くこと。** この文書は書いた時点の話で、実際に足りないものは
いつでもそこに出る。以下は「ブラウザでしかできないこと」と「私が代われること」を
分けて、やる順に並べたもの。

---

## 2026-09-02 の審査結果（ビルド34・却下）と対応

| 指摘 | 中身 | 対応 | 残り |
|---|---|---|---|
| 4 Design | iPad Air 11インチで**ボタンが画面から切れる** | ターンの画面（`TurnFlowView`）が縦に収まらないと中央寄せで上下がはみ出していた。本文をスクロールにし、頭と足を固定（ビルド35） | 無し |
| 2.1(b) | 応援の App内課金が**審査に出ていない** | 2商品とも「配信可能な国」が空で MISSING_METADATA だった。全175国を入れ、版と同じ枠で提出した（下記の手順） | 無し |
| 1.5 Safety | サポートURL `https://non-migi.github.io/railangyer-legal/` が 404 | リポジトリはあったが GitHub Pages が有効になっていなかった。有効化し、連絡先（メール）も置いた。いまは 200 | 無し |

### App内課金を版に紐づける（ブラウザと API の合わせ技。2026-09-03 に通った手順）

> ⚠️ **アプリの最初の版が承認されるまで、App内課金は単独で審査に出せない。**
> API の `POST /v1/inAppPurchaseSubmissions` は 409（"not in a valid state"）で弾かれ、
> `reviewSubmissionItems` にも App内課金を足す口が無い。初回だけは版と束ねて出す。

> ⚠️ **版のページの「App Reviewに追加」は押さない。** IAP を入れる前に提出まで進んでしまい、
> 2回それで出し直しになった。「チェックを入れるダイアログ」は存在しない。

1. 提出済みの枠があれば、ブラウザの「App Review」→「提出をキャンセル」
2. ブラウザで「配信 → 収益化 → App内課金 → 商品」→「保存」の隣の「**審査用に追加**」。
   これでブラウザ側が**未提出の下書き枠**を作る（「アプリバージョンを追加してください」と赤く出るが構わない）
3. その下書き枠に API から版を入れる（`POST /v1/reviewSubmissionItems` に appStoreVersion）。
   別の枠に版が入っていたら先に `DELETE /v1/reviewSubmissionItems/{id}` で外す（未提出なら消せる）
4. もう1商品も「審査用に追加」。枠の items が [iap, version, iap] になるのを API で確かめる
5. `PATCH /v1/reviewSubmissions/{id}` に `submitted: true` → 版も IAP も WAITING_FOR_REVIEW になる

2026-09-03 13:41（UTC）に、この手順で 1.0（ビルド35）と tip300 / tip2980 を提出した（枠 `905ca9a5…`）。
空の枠 `06c57995…` が残っているが、API からは消せない。害はない。

### 審査への返信（任意）

却下メッセージへの返信欄に、何を直したかを一言書いておくと再審査が速い。
文面の例はこの文書の末尾。

---

## いまの状態（2026-08-22 時点）

済んでいるもの:

- 文面 9言語（説明・キーワード・宣伝用テキスト・URL）
- スクリーンショット 9言語 × 4枚
- 年齢レーティング（3項目）
- 審査への連絡先／価格（無料）
- ビルド 33 がアップロード済み（TestFlight で配布中）

足りないもの:

| 何が | ブラウザ必須か | 誰が |
|---|---|---|
| ①「Appのプライバシー」の申告 | **必須** | あなた |
| ② コンテンツ配信権 | いいえ | どちらでも |
| ③ カテゴリ | いいえ | 私（コマンド） |
| ④ 配信する国 | いいえ | 私（コマンド） |
| ⑤ App内課金（¥300 / ¥2,980） | いいえ | 私（コマンド） |
| ⑥ App内課金の審査用スクリーンショット | **必須** | あなた |
| ⑦ ビルドを 33 に付け替える | いいえ | 私（コマンド） |
| ⑧ スクリーンショットの撮り直し | いいえ | 私 |

---

## ① Appのプライバシー（ブラウザ必須）

**API に口が無い。**`/v1/apps/{id}/appPrivacyDetails` は 404 で
`The relationship does not exist` と返る。ここだけは必ずブラウザで入れる。

**行き方**: App Store Connect → マイApp → RailAngyer → 左メニュー
「App のプライバシー」→「編集」

Apple の言う「収集」は、**端末の外へ出すこと**を指す。端末の中だけで使って
出さないものは収集にあたらない。この区別がこのアプリでは効いてくる。

| データ | 集めるか | 用途 | 個人と結びつくか | 追跡に使うか |
|---|---|---|---|---|
| **おおよその場所** | はい | Appの機能 | はい | いいえ |
| **詳細な位置情報** | **いいえ** | — | — | — |
| **写真またはビデオ** | はい | Appの機能 | はい | いいえ |
| **ユーザーID** | はい | Appの機能 | はい | いいえ |
| **その他のユーザーコンテンツ**（お題・予定） | はい | Appの機能 | はい | いいえ |
| **製品のインタラクション** | はい | 分析 | **いいえ** | いいえ |
| 連絡先・購入履歴・検索履歴・広告・健康 | **いいえ** | — | — | — |

### なぜ「詳細な位置情報」が「いいえ」なのか

**生のGPS座標は端末から出ない。** `TrackPoint`（歩いた跡）と `RestPeriod` は
SwiftData に閉じていて、モデルの定義にも「サーバーへは送らない」と明記してある。
`ApiClient` に載っている緯度経度は `StationResponse`、つまり**サーバーから降りてくる
駅マスタ**だけで、利用者の位置が上がる口は無い。訪問として送るのは
`stationId` と `arrivedAt` だけ。

端末の中では精度を上げて使っている（`kCLLocationAccuracyNearestTenMeters`）が、
**使うことと集めることは別**。フォームが聞いているのは集めるかどうか。

### なぜ「おおよその場所」は「はい」なのか

「どのメンバーが、どの駅に、何時に着いたか」をサーバーへ送っている。
座標ではないが、**駅の粒度で利用者の居場所を示す情報**であることに変わりはない。
Apple の言う「小数点以下3桁より低い解像度」に相当するので、ここは申告しておく。

> 申告し忘れは削除の理由になるが、多めに申告して困ることはない。
> 迷ったら申告する側に倒す。

### 「製品のインタラクション」を忘れないこと

**TelemetryDeck を入れている**（`RailAngyerApp/Sources/Game/Telemetry.swift`）。
どの画面が開かれたか、サイコロを振ったか、といった操作の種類を送っている。
識別子は端末上でハッシュ化してから送るので **個人には紐づかない**。

送っていないもの: 氏名・座標・駅名・写真・お題の内容・表示名・招待コード
（`files/16_プライバシーポリシー.md` §3 で約束している内容と一致させること）。

> **「トラッキングに使用します」は全部いいえ。** 広告は無く、TelemetryDeck も
> 他社のデータと突き合わせない。ここで「はい」にすると ATT（トラッキングの
> 許可を求めるダイアログ）が必須になり、実装していないぶん審査で弾かれる。

---

## ② コンテンツ配信権

**行き方**: 左メニュー「App情報」→ 下のほう「コンテンツ配信権」

聞かれているのは「第三者のコンテンツを含むか、含むなら権利を持っているか」。

このアプリが載せているもの:

- 駅の座標（国土数値情報 — 国土交通省の公開データ）
- 地図（Apple マップ / OpenStreetMap 由来の表示。`AttributionView` に出典を出している）
- 絵（NovelAI で生成したもの。生成物の権利は利用者に渡る）

**「はい、権利を持っているか使用許諾を得ています」を選ぶのが素直**だと考える。
出典表示も実装済み（設定 → 使い方とお約束 → データの出典）。

私のコマンドでも入れられる。ご希望なら言ってほしい。

---

## ③④⑦ カテゴリ・配信する国・ビルド

ブラウザでもできるが、コマンドのほうが早い。**私が用意して待っている状態**。

```
! python3 tools/asc-submit.py --category HEALTH_AND_FITNESS NAVIGATION --yes
! python3 tools/asc-submit.py --territories world --yes
! python3 tools/asc-release.py --push --build 33
```

ブラウザでやる場合の行き方:

- カテゴリ … 「App情報」→「カテゴリ」。主・副を選ぶ
- 配信する国 … 左メニュー「価格および配信状況」→「Appの提供状況」
- ビルド … バージョン「1.0 提出準備中」のページ →「ビルド」の＋

---

## ⑤⑥ App内課金（応援）

> ⚠️ **いま App内課金は1件も登録されていない。** アプリ側に商品IDが
> 書いてあっても、ASC 側に無ければ StoreKit は黙って空を返し、
> 応援の画面は何も出ないまま終わる。エラーも出ないので気づきにくい。

**商品を作る**（コマンドで済む）:

```
! python3 tools/asc-tips.py --create --yes
```

作られるもの:

| 商品ID | 金額 | 種類 | 表に出る名前 |
|---|---|---|---|
| `…tip300` | ¥300 | 消耗型 | コーヒー1杯ぶん |
| `…tip2980` | ¥2,980 | 消耗型 | しっかり応援 |

文面は9言語ぶん入る。**消耗型**にしてあるのは、機能を何も解放しないので
「復元」の導線が要らず、何度でも応援できるため（`TipJar.swift` 先頭に理由）。

**審査用のスクリーンショット（ブラウザ必須の作業）**:

App内課金は**1商品につき1枚**、審査用の画像が要る。無いと審査に出せない。

**行き方**: 左メニュー「App内課金」→ 商品を選ぶ → 「App Store プロモーション」の
下「審査に関する情報」→「スクリーンショット」

撮るのはアプリの応援画面（設定 → 募金 → 開発者を応援する）。
**商品を作ったあとでないと金額が出ない**ので、順番は
「商品を作る → アプリで応援画面を開く → 撮る → 入れる」。
撮影は私が代われるので、商品ができたら言ってほしい。

### 有料App契約について

App内課金を出すには **有料Appの契約（Paid Applications Agreement）と
銀行口座・税務情報**が要る。アプリ自体は無料でも、課金を置くなら必要。

**行き方**: App Store Connect → 「ビジネス」（または「契約/税金/口座情報」）

ここも API に口が無い。未締結なら、商品を作っても「準備中」のままになる。

---

## ⑧ スクリーンショットの撮り直し

アイコンと起動画面を変えたので、いま ASC に入っている36枚は古い。私がやる。

```
tools/shoot-screenshots.sh                                  # 9言語ぶん撮る
python3 tools/asc-submit.py --screenshots /tmp/railangyer-shots       # 下見
python3 tools/asc-submit.py --screenshots /tmp/railangyer-shots --yes # 入れる
```

---

## 最後に

全部そろったら:

```
python3 tools/asc-submit.py --show     # 「足りないもの」が空になるのを確かめる
python3 tools/asc-submit.py --submit --yes
```

> **審査提出は取り消しに手間がかかる。** 出したあとで気づいても、
> 取り下げて出し直すことになる。`--show` が空になってから出すこと。

---

## 審査への返信の例（2026-09-03）

```
Thank you for the review. We have addressed all three issues:

- Guideline 4 (Design): The turn screen (shown after rolling the dice) did not fit
  the shorter iPad compatibility window, so its bottom button was clipped. The body
  of that screen now scrolls while the header and the action button stay on screen.
  Fixed in build 35.
- Guideline 2.1(b): The two in-app purchases (com.nonmigi.railangyer.tip300 and
  com.nonmigi.railangyer.tip2980) are now attached to version 1.0 and submitted
  together with this build. Both have review screenshots.
- Guideline 1.5: The Support URL https://non-migi.github.io/railangyer-legal/ is now
  live and includes a contact e-mail address.
```
