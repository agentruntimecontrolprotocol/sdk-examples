// Sources/Runtime/Tools/AudioSpectrogram.swift
//
// `audio.spectrogram` — reads a WAV file and produces a magnitude spectrogram
// keyed by an in-memory ID. On Mac we could route through Accelerate's vDSP
// for speed; on Linux we use a small pure-Swift DFT (slow but dependency-
// free and deterministic for the tiny sample clips this example ships).
//
// Returned `ToolResult.payload`:
//   "id":        spectrogram store ID (String)
//   "sampleRate": sample rate (Double)
//   "fftN":      window size (Int)
//   "hop":       hop size (Int)
//   "frames":    Int — number of time frames
//   "bins":      Int — number of frequency bins (fftN/2)
//   "duration":  Double — clip duration in seconds

import ArcpStub
import Foundation

public struct Spectrogram: Sendable {
    public let sampleRate: Double
    public let fftN: Int
    public let hop: Int
    public let bins: Int
    /// frames[t][bin] = magnitude
    public let frames: [[Double]]
    public init(sampleRate: Double, fftN: Int, hop: Int, frames: [[Double]]) {
        self.sampleRate = sampleRate
        self.fftN = fftN; self.hop = hop
        self.bins = fftN / 2
        self.frames = frames
    }
    public var duration: Double {
        Double(frames.count) * Double(hop) / sampleRate
    }
    /// Returns the frequency (Hz) of the strongest bin in the loudest frame.
    public func dominantFrequencyHz() -> Double {
        guard let loudestFrame = frames.max(by: {
            ($0.max() ?? 0) < ($1.max() ?? 0)
        }) else { return 0 }
        guard let peakBin = loudestFrame.indices.max(by: {
            loudestFrame[$0] < loudestFrame[$1]
        }) else { return 0 }
        return Double(peakBin) * sampleRate / Double(fftN)
    }
}

/// Process-wide tensor store. Keyed lookups across tool calls.
public final class SpectrogramStore: @unchecked Sendable {
    public static let shared = SpectrogramStore()
    private var table: [String: Spectrogram] = [:]
    private let lock = NSLock()
    public func put(_ s: Spectrogram) -> String {
        let id = "spec_\(UUID().uuidString.prefix(8).lowercased())"
        lock.lock(); table[id] = s; lock.unlock()
        return id
    }
    public func get(_ id: String) -> Spectrogram? {
        lock.lock(); defer { lock.unlock() }
        return table[id]
    }
}

public enum AudioSpectrogramTool {
    public static let name = "audio.spectrogram"

    public static func register(in registry: ToolRegistry) {
        registry.register(name) { args, _ in
            guard let path = args["path"] as? String else {
                throw ArcpStubError.badArguments("audio.spectrogram requires `path`")
            }
            let fftN = (args["fft_n"] as? Int) ?? 1024
            let hop  = (args["hop"]   as? Int) ?? 256
            let url  = URL(fileURLWithPath: path)
            let wav  = try WavFile.read(url)
            let spec = compute(samples: wav.samples, sampleRate: wav.sampleRate,
                               fftN: fftN, hop: hop)
            let id = SpectrogramStore.shared.put(spec)
            return ToolResult(id: id, payload: [
                "id": id,
                "sampleRate": spec.sampleRate,
                "fftN": spec.fftN,
                "hop": spec.hop,
                "frames": spec.frames.count,
                "bins": spec.bins,
                "duration": spec.duration,
            ])
        }
    }

    /// Pure-Swift magnitude spectrogram. Hann window + naive DFT. Slow for
    /// large `fftN`, but the example uses ≤1024 over short clips so this is
    /// fine. Tests assert peak-bin accuracy, not speed.
    public static func compute(
        samples: [Double], sampleRate: Double, fftN: Int, hop: Int
    ) -> Spectrogram {
        guard fftN > 1, hop > 0, samples.count >= fftN else {
            return Spectrogram(sampleRate: sampleRate, fftN: fftN, hop: hop, frames: [])
        }
        let window = hannWindow(fftN)
        let bins = fftN / 2
        var frames: [[Double]] = []
        var start = 0
        while start + fftN <= samples.count {
            var re = [Double](repeating: 0, count: fftN)
            var im = [Double](repeating: 0, count: fftN)
            for i in 0..<fftN { re[i] = samples[start + i] * window[i] }
            dftInPlace(re: &re, im: &im)
            var mags = [Double](repeating: 0, count: bins)
            for k in 0..<bins {
                mags[k] = (re[k] * re[k] + im[k] * im[k]).squareRoot()
            }
            frames.append(mags)
            start += hop
        }
        return Spectrogram(sampleRate: sampleRate, fftN: fftN, hop: hop, frames: frames)
    }

    static func hannWindow(_ n: Int) -> [Double] {
        guard n > 1 else { return [Double](repeating: 1, count: n) }
        var w = [Double](repeating: 0, count: n)
        let twoPi = 2 * Double.pi
        let denom = Double(n - 1)
        for i in 0..<n {
            w[i] = 0.5 * (1 - cos(twoPi * Double(i) / denom))
        }
        return w
    }

    /// Naive O(N^2) DFT. Good enough for fftN ≤ 1024 used by the demo / tests.
    /// (A radix-2 FFT would be 50× faster, but adds code mass we don't need
    /// for a demo. The spectrogram interface is stable, so swapping in
    /// Accelerate's vDSP behind `#if canImport(Accelerate)` is a one-file
    /// edit.)
    static func dftInPlace(re: inout [Double], im: inout [Double]) {
        let n = re.count
        var outRe = [Double](repeating: 0, count: n)
        var outIm = [Double](repeating: 0, count: n)
        let twoPi = 2 * Double.pi
        for k in 0..<n {
            var sr = 0.0, si = 0.0
            let coeff = -twoPi * Double(k) / Double(n)
            for t in 0..<n {
                let angle = coeff * Double(t)
                let c = cos(angle), s = sin(angle)
                sr += re[t] * c - im[t] * s
                si += re[t] * s + im[t] * c
            }
            outRe[k] = sr; outIm[k] = si
        }
        re = outRe; im = outIm
    }
}
