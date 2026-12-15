#!/usr/bin/env swift

import AppKit
import CoreGraphics
import Foundation

guard CommandLine.arguments.count == 2 else {
    fputs("usage: generate_icon.swift <output.png>\n", stderr)
    exit(2)
}

let outputURL = URL(fileURLWithPath: CommandLine.arguments[1])
let size = 1024
let colorSpace = CGColorSpaceCreateDeviceRGB()

guard let context = CGContext(
    data: nil,
    width: size,
    height: size,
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

// Deep green background with a warm light in the upper-right corner.
let backgroundColors = [
    color(0.07, 0.22, 0.18),
    color(0.11, 0.34, 0.28),
    color(0.16, 0.43, 0.35),
] as CFArray
let backgroundGradient = CGGradient(
    colorsSpace: colorSpace,
    colors: backgroundColors,
    locations: [0.0, 0.58, 1.0]
)!
context.drawLinearGradient(
    backgroundGradient,
    start: CGPoint(x: 80, y: 960),
    end: CGPoint(x: 960, y: 70),
    options: [.drawsBeforeStartLocation, .drawsAfterEndLocation]
)

let glow = CGGradient(
    colorsSpace: colorSpace,
    colors: [color(0.98, 0.80, 0.45, 0.52), color(0.98, 0.80, 0.45, 0.0)] as CFArray,
    locations: [0.0, 1.0]
)!
context.drawRadialGradient(
    glow,
    startCenter: CGPoint(x: 860, y: 880),
    startRadius: 0,
    endCenter: CGPoint(x: 860, y: 880),
    endRadius: 440,
    options: []
)

// Soft shadow behind the note card.
context.saveGState()
context.setShadow(
    offset: CGSize(width: 0, height: -26),
    blur: 46,
    color: color(0, 0, 0, 0.25)
)
let cardRect = CGRect(x: 180, y: 152, width: 664, height: 712)
let cardPath = CGPath(
    roundedRect: cardRect,
    cornerWidth: 142,
    cornerHeight: 142,
    transform: nil
)
context.setFillColor(color(0.99, 0.97, 0.92))
context.addPath(cardPath)
context.fillPath()
context.restoreGState()

// Rounded note lines.
func drawLine(x: CGFloat, y: CGFloat, width: CGFloat, height: CGFloat = 42, alpha: CGFloat = 1) {
    let rect = CGRect(x: x, y: y, width: width, height: height)
    let path = CGPath(
        roundedRect: rect,
        cornerWidth: height / 2,
        cornerHeight: height / 2,
        transform: nil
    )
    context.setFillColor(color(0.10, 0.31, 0.25, alpha))
    context.addPath(path)
    context.fillPath()
}

drawLine(x: 310, y: 662, width: 380)
drawLine(x: 310, y: 556, width: 326)
drawLine(x: 310, y: 450, width: 248)

// Amber check mark as the single accent.
context.setStrokeColor(color(0.80, 0.46, 0.14))
context.setLineWidth(46)
context.setLineCap(.round)
context.setLineJoin(.round)
context.move(to: CGPoint(x: 316, y: 296))
context.addLine(to: CGPoint(x: 400, y: 212))
context.addLine(to: CGPoint(x: 560, y: 392))
context.strokePath()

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
