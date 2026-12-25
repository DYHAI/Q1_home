#!/usr/bin/env swift

import AppKit
import CoreGraphics
import Foundation

guard CommandLine.arguments.count == 2 else {
    fputs("usage: generate_icon.swift <output.png>\n", stderr)
    exit(2)
}

let outputURL = URL(fileURLWithPath: CommandLine.arguments[1])
let canvas: CGFloat = 1024
let colorSpace = CGColorSpaceCreateDeviceRGB()

guard let context = CGContext(
    data: nil,
    width: Int(canvas),
    height: Int(canvas),
    bitsPerComponent: 8,
    bytesPerRow: 0,
    space: colorSpace,
    bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue
) else {
    fputs("unable to create graphics context\n", stderr)
    exit(1)
}

func color(_ red: CGFloat, _ green: CGFloat, _ blue: CGFloat, _ alpha: CGFloat = 1) -> CGColor {
    CGColor(red: red, green: green, blue: blue, alpha: alpha)
}

func roundedRect(_ rect: CGRect, radius: CGFloat) -> CGPath {
    CGPath(roundedRect: rect, cornerWidth: radius, cornerHeight: radius, transform: nil)
}

func fillPath(
    _ path: CGPath,
    color fillColor: CGColor,
    shadow: (offset: CGSize, blur: CGFloat, color: CGColor)? = nil
) {
    context.saveGState()
    if let shadow {
        context.setShadow(offset: shadow.offset, blur: shadow.blur, color: shadow.color)
    }
    context.setFillColor(fillColor)
    context.addPath(path)
    context.fillPath()
    context.restoreGState()
}

func fillGradient(
    _ path: CGPath,
    colors: [CGColor],
    locations: [CGFloat],
    start: CGPoint,
    end: CGPoint,
    shadow: (offset: CGSize, blur: CGFloat, color: CGColor)? = nil
) {
    let gradient = CGGradient(colorsSpace: colorSpace, colors: colors as CFArray, locations: locations)!
    context.saveGState()
    if let shadow {
        context.setShadow(offset: shadow.offset, blur: shadow.blur, color: shadow.color)
    }
    context.addPath(path)
    context.fillPath()
    context.restoreGState()

    context.saveGState()
    context.addPath(path)
    context.clip()
    context.drawLinearGradient(
        gradient,
        start: start,
        end: end,
        options: [.drawsBeforeStartLocation, .drawsAfterEndLocation]
    )
    context.restoreGState()
}

func ellipse(_ rect: CGRect) -> CGPath {
    CGPath(ellipseIn: rect, transform: nil)
}

func sparkle(center: CGPoint, radius: CGFloat, fill: CGColor) {
    let inner = radius * 0.27
    let path = CGMutablePath()
    path.move(to: CGPoint(x: center.x, y: center.y + radius))
    path.addLine(to: CGPoint(x: center.x + inner, y: center.y + inner))
    path.addLine(to: CGPoint(x: center.x + radius, y: center.y))
    path.addLine(to: CGPoint(x: center.x + inner, y: center.y - inner))
    path.addLine(to: CGPoint(x: center.x, y: center.y - radius))
    path.addLine(to: CGPoint(x: center.x - inner, y: center.y - inner))
    path.addLine(to: CGPoint(x: center.x - radius, y: center.y))
    path.addLine(to: CGPoint(x: center.x - inner, y: center.y + inner))
    path.closeSubpath()
    fillPath(path, color: fill)
}

// Warm coral-to-honey background. All corners stay opaque for App Store review.
let backgroundGradient = CGGradient(
    colorsSpace: colorSpace,
    colors: [
        color(0.95, 0.36, 0.29),
        color(1.00, 0.54, 0.37),
        color(1.00, 0.76, 0.42),
    ] as CFArray,
    locations: [0.0, 0.52, 1.0]
)!
context.drawLinearGradient(
    backgroundGradient,
    start: CGPoint(x: 90, y: 970),
    end: CGPoint(x: 930, y: 55),
    options: [.drawsBeforeStartLocation, .drawsAfterEndLocation]
)

let haloGlow = CGGradient(
    colorsSpace: colorSpace,
    colors: [color(1.0, 0.94, 0.72, 0.42), color(1.0, 0.94, 0.72, 0.0)] as CFArray,
    locations: [0.0, 1.0]
)!
context.drawRadialGradient(
    haloGlow,
    startCenter: CGPoint(x: 512, y: 520),
    startRadius: 120,
    endCenter: CGPoint(x: 512, y: 520),
    endRadius: 510,
    options: []
)

// Soft sun disc gives the bear a clean silhouette at every icon size.
fillPath(
    ellipse(CGRect(x: 132, y: 128, width: 760, height: 760)),
    color: color(1.0, 0.965, 0.82, 0.88),
    shadow: (CGSize(width: 0, height: -18), 34, color(0.47, 0.20, 0.12, 0.18))
)

sparkle(center: CGPoint(x: 178, y: 748), radius: 30, fill: color(1, 0.98, 0.88, 0.92))
sparkle(center: CGPoint(x: 850, y: 770), radius: 24, fill: color(1, 0.88, 0.42, 0.96))
sparkle(center: CGPoint(x: 860, y: 640), radius: 11, fill: color(1, 1, 1, 0.82))
fillPath(ellipse(CGRect(x: 160, y: 612, width: 22, height: 22)), color: color(0.43, 0.78, 0.88, 0.88))
fillPath(ellipse(CGRect(x: 790, y: 790, width: 18, height: 18)), color: color(1, 1, 1, 0.78))

let warmShadow = (CGSize(width: 0, height: -22), CGFloat(40), color(0.43, 0.18, 0.11, 0.20))

// Arms sit behind the note card and head.
fillGradient(
    ellipse(CGRect(x: 214, y: 170, width: 160, height: 154)),
    colors: [color(1.0, 0.83, 0.67), color(0.94, 0.68, 0.49)],
    locations: [0, 1],
    start: CGPoint(x: 260, y: 320),
    end: CGPoint(x: 314, y: 170),
    shadow: warmShadow
)
fillGradient(
    ellipse(CGRect(x: 650, y: 170, width: 160, height: 154)),
    colors: [color(1.0, 0.83, 0.67), color(0.94, 0.68, 0.49)],
    locations: [0, 1],
    start: CGPoint(x: 696, y: 320),
    end: CGPoint(x: 750, y: 170),
    shadow: warmShadow
)

// Mint body with a cream belly.
let bodyPath = roundedRect(CGRect(x: 294, y: 76, width: 436, height: 318), radius: 145)
fillGradient(
    bodyPath,
    colors: [color(0.55, 0.86, 0.74), color(0.34, 0.71, 0.61)],
    locations: [0, 1],
    start: CGPoint(x: 512, y: 390),
    end: CGPoint(x: 512, y: 76),
    shadow: warmShadow
)
fillGradient(
    ellipse(CGRect(x: 378, y: 116, width: 268, height: 196)),
    colors: [color(1.0, 0.98, 0.91), color(1.0, 0.91, 0.78)],
    locations: [0, 1],
    start: CGPoint(x: 512, y: 312),
    end: CGPoint(x: 512, y: 116)
)

// Bear ears, inner ears, and the large peach face.
for centerX in [320.0, 704.0] {
    let outer = CGRect(x: centerX - 105, y: 618, width: 210, height: 210)
    fillGradient(
        ellipse(outer),
        colors: [color(0.94, 0.67, 0.46), color(0.84, 0.54, 0.35)],
        locations: [0, 1],
        start: CGPoint(x: centerX, y: 828),
        end: CGPoint(x: centerX, y: 618),
        shadow: warmShadow
    )
    fillPath(
        ellipse(CGRect(x: centerX - 52, y: 682, width: 104, height: 104)),
        color: color(1.0, 0.77, 0.67, 0.92)
    )
}

let headRect = CGRect(x: 258, y: 300, width: 508, height: 508)
fillGradient(
    ellipse(headRect),
    colors: [color(1.0, 0.88, 0.75), color(0.95, 0.71, 0.53)],
    locations: [0, 1],
    start: CGPoint(x: 512, y: 808),
    end: CGPoint(x: 512, y: 300),
    shadow: (CGSize(width: 0, height: -24), 44, color(0.43, 0.18, 0.11, 0.23))
)

// Muzzle, rosy cheeks, eyes, nose, and a small smile.
fillPath(
    ellipse(CGRect(x: 380, y: 414, width: 264, height: 188)),
    color: color(1.0, 0.975, 0.90)
)
fillPath(ellipse(CGRect(x: 321, y: 456, width: 76, height: 76)), color: color(1.0, 0.48, 0.52, 0.36))
fillPath(ellipse(CGRect(x: 627, y: 456, width: 76, height: 76)), color: color(1.0, 0.48, 0.52, 0.36))

for centerX in [418.0, 606.0] {
    fillPath(ellipse(CGRect(x: centerX - 25, y: 535, width: 50, height: 50)), color: color(0.27, 0.17, 0.13))
    fillPath(ellipse(CGRect(x: centerX - 17, y: 550, width: 14, height: 14)), color: color(1, 1, 1))
    fillPath(ellipse(CGRect(x: centerX + 4, y: 544, width: 6, height: 6)), color: color(1, 1, 1, 0.78))
}

fillPath(ellipse(CGRect(x: 482, y: 480, width: 60, height: 43)), color: color(0.30, 0.19, 0.15))
fillPath(ellipse(CGRect(x: 491, y: 505, width: 18, height: 8)), color: color(1, 1, 1, 0.32))

context.saveGState()
context.setStrokeColor(color(0.30, 0.19, 0.15))
context.setLineWidth(11)
context.setLineCap(.round)
context.setLineJoin(.round)
context.move(to: CGPoint(x: 512, y: 480))
context.addLine(to: CGPoint(x: 512, y: 454))
context.addCurve(
    to: CGPoint(x: 456, y: 446),
    control1: CGPoint(x: 492, y: 432),
    control2: CGPoint(x: 468, y: 434)
)
context.move(to: CGPoint(x: 512, y: 454))
context.addCurve(
    to: CGPoint(x: 568, y: 446),
    control1: CGPoint(x: 532, y: 432),
    control2: CGPoint(x: 556, y: 434)
)
context.strokePath()
context.restoreGState()

// A tilted note card held by the right paw ties the mascot to Yuan_Note.
context.saveGState()
context.translateBy(x: 730, y: 238)
context.rotate(by: -0.105)
let noteRect = CGRect(x: -88, y: -102, width: 176, height: 204)
let notePath = roundedRect(noteRect, radius: 30)
fillPath(
    notePath,
    color: color(1.0, 0.985, 0.93),
    shadow: (CGSize(width: 0, height: -12), 24, color(0.35, 0.14, 0.08, 0.22))
)
context.setStrokeColor(color(0.94, 0.49, 0.34))
context.setLineWidth(13)
context.setLineCap(.round)
for (lineY, lineWidth) in [(44.0, 104.0), (6.0, 88.0), (-32.0, 68.0)] {
    context.move(to: CGPoint(x: -54, y: lineY))
    context.addLine(to: CGPoint(x: -54 + lineWidth, y: lineY))
    context.strokePath()
}
context.restoreGState()

// Right paw rests over the edge of the note.
fillGradient(
    ellipse(CGRect(x: 674, y: 190, width: 132, height: 126)),
    colors: [color(1.0, 0.84, 0.69), color(0.94, 0.67, 0.48)],
    locations: [0, 1],
    start: CGPoint(x: 720, y: 316),
    end: CGPoint(x: 760, y: 190),
    shadow: (CGSize(width: 0, height: -10), 18, color(0.42, 0.17, 0.10, 0.20))
)

guard let image = context.makeImage() else {
    fputs("unable to create icon image\n", stderr)
    exit(1)
}
let bitmap = NSBitmapImageRep(cgImage: image)
guard let png = bitmap.representation(using: .png, properties: [:]) else {
    fputs("unable to encode PNG\n", stderr)
    exit(1)
}
try FileManager.default.createDirectory(
    at: outputURL.deletingLastPathComponent(),
    withIntermediateDirectories: true
)
try png.write(to: outputURL)
print("Wrote \(outputURL.path)")
