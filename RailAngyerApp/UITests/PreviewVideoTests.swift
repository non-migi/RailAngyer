import XCTest

/// App Store の「Appプレビュー」に使う動画を録るための操作。
///
/// **ふつうのテストではない。** 何かを確かめるためではなく、
/// `tools/record-preview.sh` から呼ばれて**動きを見せるため**に走る。
///
/// > ⚠️ **静止画の撮影（`StoreScreenshotTests`）とは狙いが違う。**
/// > あちらは仕込んだ記録を開いて回るだけで、サイコロも歩く場面も出てこない。
/// > 動画でそれを撮ると「画面を順に開くだけ」の退屈な絵になる。
/// > こちらは**実際に振って、歩いて、着いて、お題を引く**ところを通す。
/// >
/// > **間を置く。** 人が見て追える速さにしないと、何が起きたのか伝わらない。
/// > テストとしては無駄な待ちだが、ここでは絵作りのために要る。
final class PreviewVideoTests: XCTestCase {

    private var app: XCUIApplication!

    override func setUp() {
        continueAfterFailure = false
        app = XCUIApplication()
        app.launchEnvironment["RAILANGYER_SAMPLE_ROOM"] = "1"
        app.launchEnvironment["RAILANGYER_SAMPLE_MISSIONS"] = "1"
        app.launchEnvironment["RAILANGYER_SAMPLE_JOURNEY"] = "1"
        app.launchEnvironment["RAILANGYER_NO_NOTIF_PROMPT"] = "1"
        app.launchEnvironment["RAILANGYER_IN_MEMORY"] = "1"
        // 本物のサーバーに触らせない（触ると「ルームから外れました」が画面を覆う）
        app.launchEnvironment["RAILANGYER_API_BASE_URL"] = "https://127.0.0.1:9"
        app.launchArguments += ["-appLanguage", "ja"]
    }

    func testRecordsPreview() {
        app.launch()

        XCTAssertTrue(app.buttons["startJourney"].waitForExistence(timeout: 30),
                      "ホームが出ていない")
        pause(1.6)                       // ホームを見せる

        // 盤面へ
        app.tabBars.buttons.element(boundBy: 1).tap()
        XCTAssertTrue(app.buttons["rollDice"].waitForExistence(timeout: 20),
                      "盤面が出ていない")
        pause(2.2)                       // 地図と歩いた跡を見せる

        // **ここが見どころ。** 振って、転がって、止まる
        app.buttons["rollDice"].tap()
        pause(2.6)

        // 転がっているあいだの「止める」も、この画面の主操作
        tapPrimary(); pause(2.2)         // 目が決まる
        tapPrimary(); pause(2.0)         // 次の駅へ歩く
        tapPrimary(); pause(2.0)         // 着いた
        tapPrimary(); pause(2.6)         // お題が出る
        tapPrimary(); pause(1.8)         // 済ませる

        // 盤面へ戻して、伸びた跡を見せる
        let toBoard = app.buttons["minimizeTurn"]
        if toBoard.waitForExistence(timeout: 3) { toBoard.tap() }
        pause(2.4)

        // ふりかえり
        let summary = app.buttons["openSummary"]
        if summary.waitForExistence(timeout: 6) {
            summary.firstMatch.tap()
            if app.navigationBars.firstMatch.waitForExistence(timeout: 8) {
                pause(1.6)
                app.swipeUp(velocity: .slow)   // 数字から地図へ
                pause(2.4)
            }
        }
    }

    /// この画面の主操作を押す。**文字では探さない**（局面ごとに変わるため）
    private func tapPrimary() {
        let primary = app.buttons["primaryAction"]
        if primary.waitForExistence(timeout: 8), primary.isHittable { primary.tap() }
    }

    private func pause(_ seconds: TimeInterval) {
        Thread.sleep(forTimeInterval: seconds)
    }
}
