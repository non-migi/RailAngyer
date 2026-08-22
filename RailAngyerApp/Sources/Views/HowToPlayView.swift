import SwiftUI

/// 遊び方（SC-25）。
///
/// **このアプリは初見で分かる作りではない。** サイコロで駅を進み、
/// 着いた駅で誰かの書いたお題をやる、という筋を知らないと何もできない。
/// 説明は「まず何をするか」の順に置き、ルールの網羅はしない。
struct HowToPlayView: View {

    @Environment(\.dismiss) private var dismiss
    /// 初めて開いたときだけ出す。読んだら二度目からは出さない
    @AppStorage("didReadHowToPlay") private var didRead = false

    var body: some View {
        NavigationStack {
            List {
                Section {
                    VStack(alignment: .leading, spacing: 8) {
                        hero
                        Text("鉄道の駅を、実際に歩いて巡ります。")
                            .font(.headline)
                        Text("サイコロを振った目の数だけ駅を進み、着いた駅で誰かの書いた「お題」をこなします。ゴールの駅に着いたら終わりです。")
                            .font(.subheadline).foregroundStyle(.secondary)
                    }
                    .padding(.vertical, 4)
                }

                // **導線の名前は画面の実物に合わせる。** ここが古いと、
                // 初めて開いた人が存在しないメニューを探すことになる。
                // ルール（コース・区間・サイコロ・お題の見え方）は端末の設定ではなく
                // 「その日どう歩くか」なので、設定画面から予定を立てる画面へ移してある
                Section("遊ぶ順番") {
                    step(1, "予定を立てる", "ホームの「予定」から。国 → 都道府県 → 路線 の順にコースを選び、スタートとゴールを決めます。",
                         "slider.horizontal.3", "HowToStep1")
                    step(2, "お題を書く", "ホームの「お題」から、区間の駅に、その駅でやることを書きます。1つの駅に書けるのは1人1個までです。",
                         "square.and.pencil", "HowToStep2")
                    step(3, "サイコロを振る", "出た目の数だけ先の駅が行き先になります。",
                         "dice", "HowToStep3")
                    step(4, "そこまで歩く", "通り道の駅も1駅ずつ通過します。駅に近づくと自動で到着になります。",
                         "figure.walk", "HowToStep4")
                    step(5, "お題をこなす", "着いた駅のお題が1つ引かれます。終わったら次のサイコロへ。",
                         "checkmark.circle", "HowToStep5")
                }

                Section {
                    bullet("駅に着いたのに反応しないとき",
                           "画面下の「ここに着いた」で手動でも進めます。GPSがずれる場所や、地下では届かないことがあります。")
                    bullet("圏外でも遊べます",
                           "記録は端末に残り、電波が戻ったときにまとめて共有されます。")
                    bullet("みんなで遊ぶには",
                           "ホームの「みんなで遊ぶ」からルームを作り、招待コードか共有リンクを仲間に渡します。すでに誰かが作っているなら、招待コードを入れて参加します。")
                    bullet("お題を先に見せるかどうか",
                           "予定を立てるときの「詳細設定」で、全員に見えるようにするか、着いた人だけにするかを選べます。サイコロや到着の判定もここです。")
                } header: {
                    Text("困ったとき")
                }

                Section {
                    bullet("車内では遊ばない",
                           "歩いて巡る遊びです。移動中の車両内での操作は想定していません。")
                    bullet("歩きスマホをしない",
                           "画面を見るときは立ち止まってください。到着は自動で判定されるので、歩きながら見る必要はありません。")
                    bullet("私有地に入らない",
                           "お題は駅の外でも構いませんが、入れる場所だけにしてください。")
                } header: {
                    Text("安全のために")
                } footer: {
                    Text("実際の道を歩く遊びです。周りの人と交通に気をつけてください。")
                }
            }
            .navigationTitle("遊び方")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("閉じる") {
                        didRead = true
                        dismiss()
                    }
                }
            }
        }
    }

    /// 見出しの絵。**無ければ何も出さない。**
    ///
    /// 絵は `tools/make-artwork.py` が後から入れる。まだ無いあいだも
    /// 画面が壊れないよう、あるかどうかを見てから置く
    @ViewBuilder private var hero: some View {
        if let scene = Artwork.image("HowToHero") {
            ZStack(alignment: .bottomTrailing) {
                scene
                    .resizable().scaledToFill()
                    .frame(height: 132)
                    .clipped()
                Image("WalkingMascot")
                    .resizable().scaledToFit()
                    .frame(width: 78, height: 78)
                    .padding(.trailing, 14)
                    .shadow(color: .black.opacity(0.25), radius: 8, y: 4)
            }
            .frame(maxWidth: .infinity)
            .clipShape(RoundedRectangle(cornerRadius: 12))
            .accessibilityHidden(true)
        }
    }

    // **`String` ではなく `LocalizedStringKey` で受ける。**
    // `String` のまま渡すと、呼び出し側に書いた日本語が訳の対象にならない
    private func step(_ number: Int, _ title: LocalizedStringKey,
                      _ detail: LocalizedStringKey, _ symbol: String,
                      _ artwork: String) -> some View {
        HStack(alignment: .top, spacing: 12) {
            // 絵があれば絵の上に番号を、無ければ従来どおり丸に番号を置く
            ZStack {
                if let scene = Artwork.image(artwork) {
                    scene.resizable().scaledToFill()
                    Color.black.opacity(0.35)
                } else {
                    Circle().fill(Theme.line.opacity(0.15))
                }
                Text("\(number)")
                    .font(.subheadline.bold())
                    .foregroundStyle(Artwork.exists(artwork) ? .white : Theme.line)
            }
            // **絵があるときは大きめに取る。** 28ポイントだと何の絵か分からず、
            // ただの色の塊にしかならない
            .frame(width: Artwork.exists(artwork) ? 44 : 28,
                   height: Artwork.exists(artwork) ? 44 : 28)
            .clipShape(Artwork.exists(artwork)
                       ? AnyShape(RoundedRectangle(cornerRadius: 9))
                       : AnyShape(Circle()))

            VStack(alignment: .leading, spacing: 3) {
                Label(title, systemImage: symbol)
                    .font(.subheadline.bold())
                Text(detail).font(.caption).foregroundStyle(.secondary)
            }
        }
        .padding(.vertical, 3)
    }

    private func bullet(_ title: LocalizedStringKey, _ detail: LocalizedStringKey) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(title).font(.subheadline.bold())
            Text(detail).font(.caption).foregroundStyle(.secondary)
        }
        .padding(.vertical, 3)
    }
}
