// Sources/Runtime/Tools/CoreMLClassify.swift
//
// `coreml.classify` — resolves a provisioned `creds.coreml_model` handle and
// runs prediction.
//
// Two backends:
//   * Real CoreML on Mac (when `canImport(CoreML)` AND a real `.mlpackage` is
//     present at the resolved credential path) — see `CoreMLBridge.swift`.
//   * Deterministic stub on Linux / CI / Mac-without-bundle — labels are
//     selected as a function of (model bundle name, hash of frame id) so
//     identical inputs always classify the same way. This is what the smoke
//     tests rely on.
//
// Output payload:
//   "top_k": [{"label": ..., "confidence": ...}, ...]
//   "entropy": Double
//   "model": resolved model name

import ArcpStub
import Foundation

public struct ClassificationCandidate: Sendable, Equatable {
    public let label: String
    public let confidence: Double
    public init(label: String, confidence: Double) {
        self.label = label; self.confidence = confidence
    }
}

public struct ClassificationResult: Sendable {
    public let topK: [ClassificationCandidate]
    public let entropy: Double
    public let modelName: String
}

public enum CoreMLClassifyTool {
    public static let name = "coreml.classify"

    public static func register(in registry: ToolRegistry) {
        registry.register(name) { args, ctx in
            guard let modelRef = args["model_ref"] as? String else {
                throw ArcpStubError.badArguments("coreml.classify requires `model_ref`")
            }
            guard let frameId = args["frame_id"] as? String else {
                throw ArcpStubError.badArguments("coreml.classify requires `frame_id`")
            }
            let topK = (args["top_k"] as? Int) ?? 3
            let result = try classify(
                modelRef: modelRef,
                frameId: frameId,
                topK: topK,
                modelsRoot: ctx.modelsRoot)
            return ToolResult(id: "pred_\(frameId)", payload: [
                "top_k": result.topK.map { ["label": $0.label, "confidence": $0.confidence] },
                "entropy": result.entropy,
                "model": result.modelName,
            ])
        }
    }

    public static func classify(
        modelRef: String, frameId: String, topK: Int, modelsRoot: URL
    ) throws -> ClassificationResult {
        // 1. Resolve the credential ref → concrete model name. Format is
        //    arcp://credentials/<job>/creds.coreml_model — we don't have
        //    structured access here; just take the trailing path component.
        let modelName = (modelRef.split(separator: "/").last).map(String.init) ?? "default"

        // 2. Try real CoreML (Mac only, gated). On Linux this is a no-op.
        #if canImport(CoreML)
        if let real = try CoreMLBridge.tryClassify(
            modelName: modelName, frameId: frameId, topK: topK, modelsRoot: modelsRoot
        ) {
            return real
        }
        #endif

        // 3. Deterministic stub: hash → label set. Same inputs => same outputs.
        return deterministicStub(modelName: modelName, frameId: frameId, topK: topK)
    }

    /// The PROMPT references three model bundles. The stub uses a different
    /// label palette per bundle so a credential swap visibly changes results.
    static let labelPalettes: [String: [String]] = [
        "BirdNET-v2.4": [
            "Hermit Thrush", "Wood Thrush", "American Robin",
            "Northern Cardinal", "Black-capped Chickadee",
            "Common Yellowthroat",
        ],
        "HumpbackNet-1.1": [
            "Humpback song unit",
            "Humpback social call",
            "Right whale upcall",
            "Fin whale 20Hz pulse",
            "Background hydro noise",
        ],
        "BatID-2.0": [
            "Big brown bat",
            "Little brown bat",
            "Hoary bat",
            "Mexican free-tailed bat",
        ],
    ]

    static func paletteFor(_ name: String) -> [String] {
        if let exact = labelPalettes[name] { return exact }
        // accept ".mlpackage" suffix
        let stripped = name.replacingOccurrences(of: ".mlpackage", with: "")
        if let p = labelPalettes[stripped] { return p }
        return ["unknown_a", "unknown_b", "unknown_c", "background"]
    }

    static func deterministicStub(
        modelName: String, frameId: String, topK: Int
    ) -> ClassificationResult {
        let palette = paletteFor(modelName)
        let seed = stableHash(modelName + "|" + frameId)
        // Reorder palette by stable pseudo-random ranks so each frame gets a
        // different top-1 yet identical (frameId, model) always returns the
        // same result.
        let ranked = palette.enumerated().map { (i, label) -> (String, Double) in
            // confidence ≈ sigmoid of (seed-derived) score, clamped.
            let mix = UInt64(truncatingIfNeeded: seed &* (UInt64(i) &+ 17) &+ 0x9E3779B97F4A7C15)
            let raw = Double(mix % 1_000) / 1_000.0     // 0..1
            return (label, raw)
        }.sorted { $0.1 > $1.1 }

        // Normalise into a proper distribution
        let total = ranked.reduce(0.0) { $0 + $1.1 }
        let normalised: [(String, Double)] = ranked.map { ($0.0, total > 0 ? $0.1 / total : 0) }

        let top = Array(normalised.prefix(max(1, topK))).map {
            ClassificationCandidate(label: $0.0, confidence: $0.1)
        }
        let entropy = -normalised.reduce(0.0) { acc, kv in
            kv.1 > 0 ? acc + kv.1 * log(kv.1) : acc
        }
        return ClassificationResult(topK: top, entropy: entropy, modelName: modelName)
    }

    /// FNV-1a 64. Deterministic and Swift-cross-platform (Swift's `hashValue`
    /// is intentionally randomised per process).
    static func stableHash(_ s: String) -> UInt64 {
        var h: UInt64 = 0xCBF2_9CE4_8422_2325
        for b in s.utf8 {
            h ^= UInt64(b)
            h = h &* 0x100_0000_01B3
        }
        return h
    }
}
