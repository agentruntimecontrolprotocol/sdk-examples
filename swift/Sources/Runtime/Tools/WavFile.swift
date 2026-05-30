// Sources/Runtime/Tools/WavFile.swift
//
// Tiny WAV reader/writer for the example. Handles 16-bit PCM mono / stereo —
// enough for the bundled synthetic clips and any sample the tests synthesise.
// Real-world audio loading should go through AVFoundation on Mac or
// `swift-audio-codec` on Linux; this is the test-friendly substitute.

import Foundation

public struct WavFile {
    public let sampleRate: Double
    public let channels: Int
    public let samples: [Double]   // mono mix-down, range [-1.0, 1.0]

    public init(sampleRate: Double, channels: Int, samples: [Double]) {
        self.sampleRate = sampleRate
        self.channels = channels
        self.samples = samples
    }

    // MARK: - Read

    public static func read(_ url: URL) throws -> WavFile {
        let data = try Data(contentsOf: url)
        return try parse(data)
    }

    public static func parse(_ data: Data) throws -> WavFile {
        guard data.count >= 44,
              data[0..<4] == Data("RIFF".utf8),
              data[8..<12] == Data("WAVE".utf8)
        else { throw WavError.notAWavFile }

        var cursor = 12
        var fmtFound = false
        var sampleRate: UInt32 = 0
        var channels: UInt16 = 0
        var bitsPerSample: UInt16 = 0
        var pcmData = Data()

        while cursor + 8 <= data.count {
            let chunkId = data[cursor..<cursor+4]
            let chunkSize = Int(readU32LE(data, at: cursor + 4))
            cursor += 8
            let chunkEnd = cursor + chunkSize
            guard chunkEnd <= data.count else { break }

            if chunkId == Data("fmt ".utf8) {
                channels      = readU16LE(data, at: cursor + 2)
                sampleRate    = readU32LE(data, at: cursor + 4)
                bitsPerSample = readU16LE(data, at: cursor + 14)
                fmtFound = true
            } else if chunkId == Data("data".utf8) {
                pcmData = data.subdata(in: cursor..<chunkEnd)
            }
            cursor = chunkEnd + (chunkSize & 1) // pad to even
        }

        guard fmtFound, bitsPerSample == 16, channels >= 1 else {
            throw WavError.unsupportedFormat(bits: Int(bitsPerSample), channels: Int(channels))
        }

        let frameSize = Int(channels) * 2
        let frameCount = pcmData.count / frameSize
        var mono = [Double](repeating: 0, count: frameCount)
        pcmData.withUnsafeBytes { raw in
            let s16 = raw.bindMemory(to: Int16.self)
            for f in 0..<frameCount {
                var acc = 0
                for c in 0..<Int(channels) {
                    acc += Int(Int16(littleEndian: s16[f * Int(channels) + c]))
                }
                mono[f] = Double(acc) / Double(channels) / 32768.0
            }
        }
        return WavFile(sampleRate: Double(sampleRate),
                       channels: Int(channels), samples: mono)
    }

    // MARK: - Write (mono 16-bit PCM)

    public static func writeMono16(samples: [Double], sampleRate: Int, to url: URL) throws {
        var pcm = Data(); pcm.reserveCapacity(samples.count * 2)
        for s in samples {
            let clamped = max(-1.0, min(1.0, s))
            let i = Int16(clamped * 32767.0)
            var le = i.littleEndian
            withUnsafeBytes(of: &le) { pcm.append(contentsOf: $0) }
        }
        let byteRate = sampleRate * 2
        var out = Data()
        out.append(contentsOf: "RIFF".utf8)
        appendU32LE(&out, UInt32(36 + pcm.count))
        out.append(contentsOf: "WAVE".utf8)
        out.append(contentsOf: "fmt ".utf8)
        appendU32LE(&out, 16)               // PCM fmt chunk size
        appendU16LE(&out, 1)                // audioFormat = PCM
        appendU16LE(&out, 1)                // channels
        appendU32LE(&out, UInt32(sampleRate))
        appendU32LE(&out, UInt32(byteRate))
        appendU16LE(&out, 2)                // block align
        appendU16LE(&out, 16)               // bits per sample
        out.append(contentsOf: "data".utf8)
        appendU32LE(&out, UInt32(pcm.count))
        out.append(pcm)
        try out.write(to: url)
    }

    // MARK: - Helpers

    static func readU16LE(_ d: Data, at i: Int) -> UInt16 {
        UInt16(d[i]) | (UInt16(d[i+1]) << 8)
    }
    static func readU32LE(_ d: Data, at i: Int) -> UInt32 {
        UInt32(d[i]) | (UInt32(d[i+1]) << 8) | (UInt32(d[i+2]) << 16) | (UInt32(d[i+3]) << 24)
    }
    static func appendU16LE(_ d: inout Data, _ v: UInt16) {
        var le = v.littleEndian
        withUnsafeBytes(of: &le) { d.append(contentsOf: $0) }
    }
    static func appendU32LE(_ d: inout Data, _ v: UInt32) {
        var le = v.littleEndian
        withUnsafeBytes(of: &le) { d.append(contentsOf: $0) }
    }
}

public enum WavError: Error, CustomStringConvertible {
    case notAWavFile
    case unsupportedFormat(bits: Int, channels: Int)
    public var description: String {
        switch self {
        case .notAWavFile: return "not a RIFF/WAVE file"
        case .unsupportedFormat(let b, let c):
            return "unsupported WAV (\(b)-bit, \(c)ch) — example expects 16-bit PCM"
        }
    }
}
