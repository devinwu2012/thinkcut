import AppKit
import Foundation

func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8)); exit(1)
}
guard CommandLine.arguments.count == 2 else { fail("需要 render-spec.json") }
let data = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1]))
let spec = try JSONSerialization.jsonObject(with: data) as! [String: Any]
let width = spec["width"] as! Int, height = spec["height"] as! Int
let style = spec["style"] as! [String: Any]
func value(_ key: String) -> CGFloat { CGFloat((style[key] as! NSNumber).doubleValue) * CGFloat(width) }
func color(_ key: String, alpha: CGFloat = 1) -> NSColor {
    let hex = String((style[key] as! String).dropFirst())
    let n = UInt32(hex, radix: 16)!
    return NSColor(srgbRed: CGFloat((n >> 16) & 255)/255, green: CGFloat((n >> 8) & 255)/255, blue: CGFloat(n & 255)/255, alpha: alpha)
}
for row in spec["rows"] as! [[String: Any]] {
    let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: width, pixelsHigh: height, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    let context = NSGraphicsContext(bitmapImageRep: bitmap)!
    NSGraphicsContext.saveGraphicsState(); NSGraphicsContext.current = context
    color("background", alpha: CGFloat((style["background_alpha"] as? NSNumber)?.doubleValue ?? 1)).setFill(); NSRect(x: 0, y: 0, width: width, height: height).fill()
    var previousBottom: CGFloat = 0
    let bar = row["bar"] as? [String: Any]
    if let bar = bar {      // 短标签样式：每段上面左对齐一个短标签（播完和正在讲的白，正在讲的加粗，没播的灰），下面一条分段进度条
        let by = CGFloat(bar["y"] as! Int), bh = CGFloat(bar["h"] as! Int)
        for seg in bar["segments"] as! [[String: Any]] {      // 2026-11-30 新样式：圆头细条；播完的章整段蓝，正在播的章左头一个红圆头（进度由 ffmpeg 接着画）
            let sx = CGFloat(seg["x"] as! Int), sw = CGFloat(seg["w"] as! Int), state = seg["state"] as! String
            if sw <= 0 { continue }
            color(state == "past" ? "progress" : "track").setFill()
            NSBezierPath(roundedRect: NSRect(x: sx, y: CGFloat(height) - by - bh, width: sw, height: bh), xRadius: bh / 2, yRadius: bh / 2).fill()
            if state == "current" {
                color("caret").setFill()
                NSBezierPath(ovalIn: NSRect(x: sx, y: CGFloat(height) - by - bh, width: bh, height: bh)).fill()
            }
        }
        for item in row["labels"] as! [[String: Any]] {
            let text = item["text"] as! String, state = item["state"] as! String, on = state == "current"
            let clip = item["clip"] as? Bool ?? false      // 聚焦放大：没轮到的章太窄时压到下限后裁掉超出这一段的部分
            if text.isEmpty || (clip && (item["w"] as! Int) <= 0) { continue }
            guard let font = NSFont(name: style[on ? "font_title" : "font_question"] as! String, size: CGFloat(item["font"] as? Int ?? bar["font"] as! Int)) else { fail("找不到字体") }
            var attrs: [NSAttributedString.Key: Any] = [.font: font, .foregroundColor: color(state == "future" ? "label_dim" : "foreground")]
            let sh = bar["shadow"] as! [String: Any], shadowAlpha = (sh["alpha"] as! NSNumber).doubleValue
            if shadowAlpha > 0 {      // 半透明／透明底：字下面垫一层暗影，亮画面上也看得清
                let shadow = NSShadow()
                shadow.shadowColor = NSColor(white: 0, alpha: CGFloat(shadowAlpha))
                shadow.shadowBlurRadius = CGFloat((sh["blur"] as! NSNumber).doubleValue) * 2
                shadow.shadowOffset = NSSize(width: 0, height: -CGFloat((sh["dy"] as! NSNumber).doubleValue))
                attrs[.shadow] = shadow
            }
            let str = NSAttributedString(string: text, attributes: attrs)
            let size = str.size(), top = CGFloat(item["top"] as? Int ?? bar["label_top"] as! Int), line = CGFloat(item["line"] as? Int ?? bar["line"] as! Int)      // line 由 Python 按 validate 同一个系数算好；聚焦放大时每个标签各给各的
            let boxW = CGFloat(item["w"] as! Int), lx = CGFloat(item["x"] as! Int)      // 标签左对齐在这一段的起点
            var squeeze: CGFloat = 1      // 放不下就横向压窄（字高不变）；压到下限还放不下才报错
            if size.width > boxW { squeeze = (boxW - CGFloat(bar["pad"] as! Int)) / size.width }
            let smin = CGFloat((bar["squeeze_min"] as! NSNumber).doubleValue)
            if clip && squeeze < smin { squeeze = smin }
            if squeeze < smin - 0.000001 { fail("短标签超宽（压窄到下限也放不下），请换短一点的词：\(text)") }
            if size.height > line || top + line > CGFloat(height) { fail("导航高度不足，短标签放不下") }
            NSGraphicsContext.saveGraphicsState()
            if clip { NSBezierPath(rect: NSRect(x: lx, y: 0, width: boxW, height: CGFloat(height))).addClip() }
            if squeeze < 1 {
                let t = NSAffineTransform(); t.translateX(by: lx, yBy: 0); t.scaleX(by: squeeze, yBy: 1); t.translateX(by: -lx, yBy: 0); t.concat()
            }
            str.draw(at: NSPoint(x: lx, y: CGFloat(height) - top - size.height))
            NSGraphicsContext.restoreGraphicsState()
        }
    }
    for (field, fontKey, sizeKey, topKey) in bar != nil ? [] : [("title", "font_title", "title_ratio", "title_top_ratio"), ("question", "font_question", "question_ratio", "question_top_ratio")] {
        if (row[field] as? String ?? "").isEmpty { continue }
        guard let font = NSFont(name: style[fontKey] as! String, size: value(sizeKey)) else { fail("找不到字体：\(style[fontKey]!)") }
        let str = NSAttributedString(string: row[field] as! String, attributes: [.font: font, .foregroundColor: color("foreground")])
        let size = str.size(), top = value(topKey), margin = value("margin_ratio")
        if size.width > CGFloat(width) - margin * 2 { fail("标题超宽，请精简或调整布局：\(row[field]!)") }
        if top < previousBottom || top + size.height > CGFloat(height) - value("track_bottom_ratio") - value("track_height_ratio") - 8 { fail("文字碰撞或导航高度不足") }
        str.draw(at: NSPoint(x: margin, y: CGFloat(height) - top - size.height))
        previousBottom = top + size.height
    }
    context.flushGraphics(); NSGraphicsContext.restoreGraphicsState()
    try bitmap.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: row["png"] as! String), options: .withoutOverwriting)
}
