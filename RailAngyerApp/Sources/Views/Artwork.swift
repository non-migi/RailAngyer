import SwiftUI

/// 生成した絵を、**あるときだけ**使うための入口。
///
/// 絵は `tools/make-artwork.py` がアセットカタログへ後から入れる。
/// 画面のコードと絵の到着は別々に進むので、**まだ無い状態でも壊れない**ようにしておく。
/// `Image("名前")` は見つからないと何も描かず、コンソールに警告だけ残す。
/// それだと「入れたつもりで入っていない」に気づけないので、明示的に有無を見る。
///
/// > **画風の約束**: ここに入るのは風景だけ。キャラ（`WalkingMascot`）と
/// > 図形はベクターのまま、画面側で重ねる。NovelAI Diffusion V5 は
/// > Vibe Transfer が未実装で、同じ駱駝を何枚も描き分ける手段が無い。
enum Artwork {

    /// 一度調べた結果は覚えておく。`List` の行は何度も作り直される
    nonisolated(unsafe) private static var known: [String: Bool] = [:]

    static func exists(_ name: String) -> Bool {
        if let found = known[name] { return found }
        let found = UIImage(named: name) != nil
        known[name] = found
        return found
    }

    /// 絵。無ければ nil。呼び出し側で `if let` して置き場ごと省く
    static func image(_ name: String) -> Image? {
        exists(name) ? Image(name) : nil
    }
}
