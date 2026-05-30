// Sources/Runtime/Tools/AudioFraming.swift
//
// `audio.framing` — slices a spectrogram into overlapping time windows for
// the classifier. Returns a list of frame refs (id, startS, endS) keyed by
// a per-job in-memory store.

import ArcpStub
import Foundation

public final class FrameStore: @unchecked Sendable {
    public static let shared = FrameStore()
    public struct Entry: Sendable {
        public let spectrogramId: String
        public let startFrame: Int
        public let endFrame: Int
        public let startS: Double
        public let endS: Double
    }
    private var table: [String: Entry] = [:]
    private let lock = NSLock()
    public func put(_ e: Entry) -> String {
        let id = "frame_\(UUID().uuidString.prefix(8).lowercased())"
        lock.lock(); table[id] = e; lock.unlock()
        return id
    }
    public func get(_ id: String) -> Entry? {
        lock.lock(); defer { lock.unlock() }
        return table[id]
    }
}

public enum AudioFramingTool {
    public static let name = "audio.framing"

    public static func register(in registry: ToolRegistry) {
        registry.register(name) { args, _ in
            guard let specId = args["spectrogram"] as? String else {
                throw ArcpStubError.badArguments("audio.framing requires `spectrogram`")
            }
            let windowS = doubleArg(args["window_s"]) ?? 3.0
            let strideS = doubleArg(args["stride_s"]) ?? 1.0
            guard let spec = SpectrogramStore.shared.get(specId) else {
                throw ArcpStubError.badArguments("unknown spectrogram id: \(specId)")
            }
            let frameLenS = Double(spec.hop) / spec.sampleRate
            let windowFrames = max(1, Int((windowS / frameLenS).rounded()))
            let strideFrames = max(1, Int((strideS / frameLenS).rounded()))
            var out: [[String: Any]] = []
            var t = 0
            while t + windowFrames <= spec.frames.count {
                let startS = Double(t) * frameLenS
                let endS   = Double(t + windowFrames) * frameLenS
                let id = FrameStore.shared.put(.init(
                    spectrogramId: specId,
                    startFrame: t,
                    endFrame: t + windowFrames,
                    startS: startS,
                    endS: endS))
                out.append(["id": id, "startS": startS, "endS": endS])
                t += strideFrames
            }
            // If the clip is exactly window-sized, ensure at least one frame.
            if out.isEmpty, !spec.frames.isEmpty {
                let id = FrameStore.shared.put(.init(
                    spectrogramId: specId,
                    startFrame: 0,
                    endFrame: spec.frames.count,
                    startS: 0,
                    endS: spec.duration))
                out.append(["id": id, "startS": 0.0, "endS": spec.duration])
            }
            return ToolResult(id: "frames_\(specId)", payload: [
                "frames": out,
                "count": out.count,
            ])
        }
    }

    private static func doubleArg(_ v: Any?) -> Double? {
        if let d = v as? Double { return d }
        if let i = v as? Int    { return Double(i) }
        return nil
    }
}
