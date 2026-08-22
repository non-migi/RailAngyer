#!/usr/bin/env swift
// App Store のスクリーンショットを、絵と言葉を添えた1枚に組む。
//
//   swift tools/make-slides.swift <地の絵> <画面の絵> <出力> <見出し> <補足>
//
// **アプリ画面を主役に保つ。** App Store の規定はスクリーンショットに
// 「アプリが使われている様子」を求めている。帯を付けた作りは一般的だが、
// 絵が大きく画面が小さいと指摘される余地がある。画面は高さの7割弱を占めさせる。
//
// **文字は本物の文字として描く。** 9言語あるうえ、画像生成は綴りを間違える。
// `NSAttributedString` はフォントを自動で切り替えるので、日本語・韓国語・
// ヒンディー語・キリル文字が1つの指定で出る。
//
// 出来上がりは 1290×2796（App Store が受け取る 6.7インチの大きさ）。

import AppKit

let canvas = NSSize(width: 1290, height: 2796)

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(1)
}

let arguments = CommandLine.arguments
guard arguments.count >= 6 else {
    die("使い方: make-slides.swift <地の絵> <画面の絵> <出力> <見出し> <補足>")
}
let (backgroundPath, shotPath, outputPath) = (arguments[1], arguments[2], arguments[3])
let headline = arguments[4]
let subline = arguments[5]

guard let background = NSImage(contentsOfFile: backgroundPath) else {
    die("地の絵が読めません: \(backgroundPath)")
}
guard let shot = NSImage(contentsOfFile: shotPath) else {
    die("画面の絵が読めません: \(shotPath)")
}

// **ピクセル数を自分で決める。** `NSImage.lockFocus()` は画面の拡大率に
// 引きずられ、Retina では2倍（2580×5592）で出てしまう。
//
// **透過も持たせない** — App Store は透過のある絵を受け取らない。
// `NSBitmapImageRep` は「4面あって透過なし」を受け取ってくれない
// （「値の組み合わせがおかしい」と言って nil を返す）ので、
// CoreGraphics で直に場所を作り、そこに AppKit で描く
guard let context = CGContext(
    data: nil, width: Int(canvas.width), height: Int(canvas.height),
    bitsPerComponent: 8, bytesPerRow: 0,
    space: CGColorSpaceCreateDeviceRGB(),
    bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else {
    die("描く場所を作れません")
}
NSGraphicsContext.saveGraphicsState()
NSGraphicsContext.current = NSGraphicsContext(cgContext: context, flipped: false)

// --- 地 ---------------------------------------------------------------
// 縦横比を保ったまま画面いっぱいに広げ、はみ出しは切る
let scale = max(canvas.width / background.size.width,
                canvas.height / background.size.height)
let filled = NSSize(width: background.size.width * scale,
                    height: background.size.height * scale)
background.draw(in: NSRect(x: (canvas.width - filled.width) / 2,
                           y: (canvas.height - filled.height) / 2,
                           width: filled.width, height: filled.height))

// **文字を絵に負けさせない。** 上側を落として白文字を読ませる
let shade = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(),
                       colors: [NSColor.black.withAlphaComponent(0.62).cgColor,
                                NSColor.black.withAlphaComponent(0.10).cgColor] as CFArray,
                       locations: [0, 1])!
context.drawLinearGradient(shade,
                           start: CGPoint(x: 0, y: canvas.height),
                           end: CGPoint(x: 0, y: canvas.height * 0.62),
                           options: [])

// --- 言葉 -------------------------------------------------------------
func draw(_ text: String, size: CGFloat, weight: NSFont.Weight,
          color: NSColor, top: CGFloat) -> CGFloat {
    let style = NSMutableParagraphStyle()
    style.alignment = .center
    style.lineSpacing = size * 0.18
    let attributes: [NSAttributedString.Key: Any] = [
        .font: NSFont.systemFont(ofSize: size, weight: weight),
        .foregroundColor: color,
        .paragraphStyle: style,
        // 地の絵の明るいところでも輪郭が残るように影を敷く
        .shadow: {
            let shadow = NSShadow()
            shadow.shadowColor = NSColor.black.withAlphaComponent(0.55)
            shadow.shadowBlurRadius = 14
            shadow.shadowOffset = NSSize(width: 0, height: -3)
            return shadow
        }(),
    ]
    let inset: CGFloat = 88
    let width = canvas.width - inset * 2
    let attributed = NSAttributedString(string: text, attributes: attributes)
    let height = attributed.boundingRect(
        with: NSSize(width: width, height: .greatestFiniteMagnitude),
        options: [.usesLineFragmentOrigin, .usesFontLeading]).height
    attributed.draw(with: NSRect(x: inset, y: canvas.height - top - height,
                                 width: width, height: height),
                    options: [.usesLineFragmentOrigin, .usesFontLeading])
    return height
}

var cursor: CGFloat = 150
cursor += draw(headline, size: 78, weight: .bold, color: .white, top: cursor) + 26
if !subline.isEmpty {
    cursor += draw(subline, size: 42, weight: .medium,
                   color: NSColor.white.withAlphaComponent(0.88), top: cursor)
}

// --- 画面 -------------------------------------------------------------
// **ここが主役。** 残りの高さいっぱいに、角を丸めて置く
let topOfShot = cursor + 70
let bottomMargin: CGFloat = 84
let side: CGFloat = 96
let ratio = shot.size.height / shot.size.width

// **横幅だけで決めると下にはみ出す。** 画面の絵は縦に長いので、
// 残りの高さに収まるかを見て、収まらなければ高さのほうで決める
var shotWidth = canvas.width - side * 2
var shotHeight = shotWidth * ratio
let available = canvas.height - topOfShot - bottomMargin
if shotHeight > available {
    shotHeight = available
    shotWidth = shotHeight / ratio
}
let shotRect = NSRect(x: (canvas.width - shotWidth) / 2,
                      y: canvas.height - topOfShot - shotHeight,
                      width: shotWidth, height: shotHeight)

context.saveGState()
context.setShadow(offset: CGSize(width: 0, height: -18), blur: 44,
                  color: NSColor.black.withAlphaComponent(0.45).cgColor)
let frame = NSBezierPath(roundedRect: shotRect, xRadius: 52, yRadius: 52)
NSColor.white.setFill()
frame.fill()
context.restoreGState()

frame.setClip()
shot.draw(in: shotRect)

NSGraphicsContext.restoreGraphicsState()

guard let finished = context.makeImage() else { die("書き出せません") }
let rep = NSBitmapImageRep(cgImage: finished)
rep.size = canvas
guard let png = rep.representation(using: .png, properties: [:]) else {
    die("書き出せません")
}
try! png.write(to: URL(fileURLWithPath: outputPath))
print("できあがり: \(outputPath)")
