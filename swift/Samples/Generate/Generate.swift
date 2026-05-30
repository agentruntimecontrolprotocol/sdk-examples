// Samples/Generate/Generate.swift
//
// Tiny helper used by `make seed` to produce the bundled synthetic corpus.
// Not part of the build graph — run via:
//
//   swift -e '<paste this file's contents>'
//
// or compile ad-hoc:
//
//   swiftc -parse-as-library Samples/Generate/Generate.swift \
//          Sources/Runtime/Tools/WavFile.swift -o /tmp/gen && /tmp/gen
//
// The Makefile's `seed` target wires that up so the .wav files appear under
// Samples/whales/ on demand without checking in binary blobs.

import Foundation

@main
struct Generate {
    static func main() throws {
        let outDir = URL(fileURLWithPath: "Samples/whales")
        try FileManager.default.createDirectory(
            at: outDir, withIntermediateDirectories: true)

        // clip001: 3s, 440Hz tone (stand-in for a humpback song unit)
        try writeSine(durationS: 3.0, freq: 440,
                      to: outDir.appendingPathComponent("clip001.wav"))
        // clip002: 3s, 220Hz tone + harmonic
        try writeMix(durationS: 3.0, freqs: [220, 660],
                     to: outDir.appendingPathComponent("clip002.wav"))
        // clip003: 3s, 880Hz tone with brief overlap (the "tricky" clip)
        try writeMix(durationS: 3.0, freqs: [880, 440, 1320],
                     to: outDir.appendingPathComponent("clip003.wav"))
        print("wrote 3 sample WAVs to \(outDir.path)")
    }

    static func writeSine(durationS: Double, freq: Double, to url: URL) throws {
        let sr = 16_000
        var samples = [Double](repeating: 0, count: Int(Double(sr) * durationS))
        for i in 0..<samples.count {
            samples[i] = sin(2 * .pi * freq * Double(i) / Double(sr)) * 0.6
        }
        try WavFile.writeMono16(samples: samples, sampleRate: sr, to: url)
    }

    static func writeMix(durationS: Double, freqs: [Double], to url: URL) throws {
        let sr = 16_000
        var samples = [Double](repeating: 0, count: Int(Double(sr) * durationS))
        for i in 0..<samples.count {
            var s = 0.0
            for f in freqs {
                s += sin(2 * .pi * f * Double(i) / Double(sr))
            }
            samples[i] = (s / Double(freqs.count)) * 0.6
        }
        try WavFile.writeMono16(samples: samples, sampleRate: sr, to: url)
    }
}
