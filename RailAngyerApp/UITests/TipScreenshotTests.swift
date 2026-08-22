import XCTest
import StoreKitTest

/// App内課金の「審査用スクリーンショット」を撮る。
///
/// **ふつうのテストではない。** 何かを確かめるためではなく、
/// App Store Connect に入れる**絵を作るため**に走る。
/// App内課金は1商品につき1枚この絵が要り、無いと審査に出せない。
///
/// > ⚠️ **App Store Connect の商品は、審査を通るまで手元に降りてこない。**
/// > `Product.products(for:)` は知らないIDを黙って捨てて空を返すので、
/// > そのまま撮ると「いまは応援を受け取れません」の画面になってしまう。
/// > `RailAngyer.storekit` を `SKTestSession` で読ませて、金額を出してから撮る。
/// >
/// > スキームの指定（`storeKitConfiguration`）は Run にしか入らず、
/// > `xcodebuild test` から走る UIテストには効かない。だからここで自前で開く。
final class TipScreenshotTests: XCTestCase {

    private var app: XCUIApplication!
    private var session: SKTestSession!

    override func setUpWithError() throws {
        continueAfterFailure = false

        session = try SKTestSession(configurationFileNamed: "RailAngyer")
        // **国と言語は `resetToDefaultState()` より先に決める。** あとから
        // 変えると既定に戻され、「¥300」ではなく「$1.99」の絵になる
        // （$1.99 は Apple の価格表で ¥300 にあたる額。設定自体は読まれている）
        session.storefront = "JPN"
        session.locale = Locale(identifier: "ja_JP")
        session.resetToDefaultState()
        session.disableDialogs = true
        session.clearTransactions()
        session.storefront = "JPN"

        app = XCUIApplication()
        // 記録を残さず、初回の案内も出さずに始める
        app.launchEnvironment["RAILANGYER_IN_MEMORY"] = "1"
        app.launchEnvironment["RAILANGYER_NO_NOTIF_PROMPT"] = "1"
        app.launchArguments += ["-didReadHowToPlay", "YES"]
    }

    func testShootsTipScreenshot() {
        app.launch()

        let settings = app.buttons["openSettings"]
        XCTAssertTrue(settings.waitForExistence(timeout: 30), "ホームが出ていない")
        settings.tap()

        let support = app.buttons["supportDeveloper"]
        XCTAssertTrue(support.waitForExistence(timeout: 10), "設定に応援の行が無い")
        support.tap()

        // **金額が出るまで待つ。** `Product.products(for:)` は非同期で、
        // 待たずに撮ると「読み込み中」の絵になる
        let price = app.staticTexts.containing(
            NSPredicate(format: "label CONTAINS %@", "300")).firstMatch
        XCTAssertTrue(price.waitForExistence(timeout: 20),
                      "応援の金額が出ていない（storekit の商品IDが TipJar と違う可能性）")

        let shot = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        shot.name = "iap-review"
        shot.lifetime = .keepAlways
        add(shot)
    }
}
