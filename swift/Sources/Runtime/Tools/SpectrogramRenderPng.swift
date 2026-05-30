// Sources/Runtime/Tools/SpectrogramRenderPng.swift
//
// `spectrogram.render_png` — produces a hand-rolled PNG of a spectrogram for
// "unusual" clip review. No external image libraries; just a deflate-stored
// PNG so it remains a few hundred bytes per output and runs identically on
// Mac and Linux.
//
// Visualisation: log-magnitude → grayscale, low frequencies at the bottom,
// time advancing left → right.

import ArcpStub
import Foundation

public enum SpectrogramRenderPngTool {
    public static let name = "spectrogram.render_png"

    public static func register(in registry: ToolRegistry) {
        registry.register(name) { args, _ in
            guard let specId = args["spectrogram"] as? String else {
                throw ArcpStubError.badArguments("spectrogram.render_png requires `spectrogram`")
            }
            guard let spec = SpectrogramStore.shared.get(specId) else {
                throw ArcpStubError.badArguments("unknown spectrogram id: \(specId)")
            }
            let png = renderPng(spec)
            return ToolResult(id: "png_\(specId)", payload: [
                "bytes": png,
                "width": spec.frames.count,
                "height": spec.bins,
                "media_type": "image/png",
            ])
        }
    }

    public static func renderPng(_ spec: Spectrogram) -> Data {
        let w = max(1, spec.frames.count)
        let h = max(1, spec.bins)

        // Map magnitudes → 0…255 with log compression.
        var pixels = [UInt8](repeating: 0, count: w * h)
        // Use the global max for normalisation.
        var maxMag = 1e-9
        for col in spec.frames { for v in col { if v > maxMag { maxMag = v } } }
        for x in 0..<w {
            let col = spec.frames[x]
            for y in 0..<h {
                let mag = y < col.count ? col[y] : 0
                let logMag = log10(1 + 9 * (mag / maxMag))   // 0…1
                // Low-freq at bottom → invert y.
                let row = (h - 1 - y)
                pixels[row * w + x] = UInt8(max(0, min(255, Int(logMag * 255))))
            }
        }

        return PNGWriter.write8BitGrayscale(width: w, height: h, pixels: pixels)
    }
}

/// Minimal RFC-2083 PNG writer for 8-bit grayscale images. Uses zlib's
/// "stored" (uncompressed) blocks so we don't need to pull in a deflate impl.
/// The result is a valid PNG that any viewer (Preview, GIMP, browsers) opens.
enum PNGWriter {
    static func write8BitGrayscale(width w: Int, height h: Int, pixels: [UInt8]) -> Data {
        precondition(pixels.count == w * h)

        // Each scanline: 1 filter byte (0 = None) + w sample bytes.
        var raw = Data(); raw.reserveCapacity(h * (w + 1))
        for row in 0..<h {
            raw.append(0)                                   // filter type = None
            raw.append(contentsOf: pixels[(row * w)..<((row + 1) * w)])
        }
        let idat = zlibStore(raw)

        var png = Data()
        png.append(contentsOf: [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])   // magic

        // IHDR
        var ihdr = Data()
        ihdr.append(uint32BE(UInt32(w)))
        ihdr.append(uint32BE(UInt32(h)))
        ihdr.append(8)                  // bit depth
        ihdr.append(0)                  // color type: grayscale
        ihdr.append(0)                  // compression
        ihdr.append(0)                  // filter
        ihdr.append(0)                  // interlace
        appendChunk(&png, type: "IHDR", payload: ihdr)

        appendChunk(&png, type: "IDAT", payload: idat)
        appendChunk(&png, type: "IEND", payload: Data())
        return png
    }

    static func appendChunk(_ png: inout Data, type: String, payload: Data) {
        png.append(uint32BE(UInt32(payload.count)))
        let typeBytes = Data(type.utf8)
        png.append(typeBytes)
        png.append(payload)
        var typeAndPayload = typeBytes; typeAndPayload.append(payload)
        png.append(uint32BE(crc32(typeAndPayload)))
    }

    static func uint32BE(_ v: UInt32) -> Data {
        var be = v.bigEndian
        return Data(bytes: &be, count: 4)
    }

    // zlib "stored" (BTYPE=00) encoding with adler32 trailer.
    static func zlibStore(_ raw: Data) -> Data {
        var out = Data()
        out.append(0x78); out.append(0x01)              // zlib header (deflate, no preset dict)

        var offset = 0
        let chunkMax = 65_535
        while offset < raw.count {
            let n = min(chunkMax, raw.count - offset)
            let last: UInt8 = (offset + n == raw.count) ? 0x01 : 0x00
            out.append(last)                            // BFINAL + BTYPE=00
            let len = UInt16(n)
            var leLen = len.littleEndian
            var leNlen = (~len).littleEndian
            withUnsafeBytes(of: &leLen)  { out.append(contentsOf: $0) }
            withUnsafeBytes(of: &leNlen) { out.append(contentsOf: $0) }
            out.append(contentsOf: raw[offset..<offset+n])
            offset += n
        }
        out.append(uint32BE(adler32(raw)))
        return out
    }

    static func adler32(_ data: Data) -> UInt32 {
        var a: UInt32 = 1, b: UInt32 = 0
        for byte in data {
            a = (a + UInt32(byte)) % 65521
            b = (b + a) % 65521
        }
        return (b << 16) | a
    }

    static let crcTable: [UInt32] = {
        var t = [UInt32](repeating: 0, count: 256)
        for n in 0..<256 {
            var c = UInt32(n)
            for _ in 0..<8 {
                c = ((c & 1) != 0) ? (0xEDB8_8320 ^ (c >> 1)) : (c >> 1)
            }
            t[n] = c
        }
        return t
    }()

    static func crc32(_ data: Data) -> UInt32 {
        var c: UInt32 = 0xFFFF_FFFF
        for byte in data {
            c = crcTable[Int((c ^ UInt32(byte)) & 0xff)] ^ (c >> 8)
        }
        return c ^ 0xFFFF_FFFF
    }
}
