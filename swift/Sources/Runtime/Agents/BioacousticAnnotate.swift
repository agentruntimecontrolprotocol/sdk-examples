// Sources/Runtime/Agents/BioacousticAnnotate.swift
//
// The bioacoustic-annotation agent. Drives the per-clip classification loop,
// produces a Raven selection table, a markdown summary, and (for unusual
// clips) PNG spectrograms.
//
// PROMPT §5 uses the macro form `@ArcpAgent(name: "bioacoustic.annotate")`.
// The published SDK does not yet expose that macro, so we register manually
// via `ArcpStub.AgentRegistry` (see `RuntimeMain.swift`). When the macro
// lands, decorate `BioacousticAnnotate` and delete the registration call.
//
// TODO: replace AgentRegistry registration with `@ArcpAgent(...)` when the
//       Swift SDK ships the macro.

import ArcpStub
import Foundation

public struct BioacousticAnnotate: Sendable {
    public static let agentName = "bioacoustic.annotate"
    public init() {}

    public func run(_ ctx: JobContext, input: AnnotateInput) async throws -> AnnotateReport {
        await ctx.emit(.status("enumerating"))
        let clips = try await ctx.listFiles(under: input.recordingsRoot, matching: "*.wav")
        await ctx.emit(.metric(name: "clips.found",
                               value: Double(clips.count), unit: "clips"))

        // §9.8 — provisioned credential, lease-bound + auto-rotated.
        let modelHandle = try await ctx.openProvisionedCredential(
            name: "creds.coreml_model", kind: .coreml)

        var species: [String: Int] = [:]
        var unusualCount = 0
        var selectionRows: [SelectionRow] = []

        await ctx.emit(.status("classifying"))
        for (i, clip) in clips.enumerated() {
            let spec = try await ctx.toolCall(AudioSpectrogramTool.name, [
                "path": clip.path, "fft_n": 1024, "hop": 256,
            ])
            let frames = try await ctx.toolCall(AudioFramingTool.name, [
                "spectrogram": spec.payload["id"] as Any,
                "window_s": 3, "stride_s": 1,
            ])

            for frame in frames.frames {
                let pred = try await ctx.toolCall(CoreMLClassifyTool.name, [
                    "model_ref": modelHandle.ref,
                    "frame_id": frame.id,
                    "top_k": 3,
                ])

                let topK = (pred.payload["top_k"] as? [[String: Any]]) ?? []
                let entropy = (pred.payload["entropy"] as? Double) ?? 0
                guard let top = topK.first,
                      let topLabel = top["label"] as? String,
                      let topConfidence = top["confidence"] as? Double
                else { continue }

                if topConfidence >= input.confidenceFloor {
                    species[topLabel, default: 0] += 1
                    selectionRows.append(SelectionRow(
                        clip: clip.name,
                        start: frame.startS, end: frame.endS,
                        label: topLabel, confidence: topConfidence))
                } else if entropy > input.entropyTrigger
                          || topK.allSatisfy({ ($0["confidence"] as? Double ?? 0) < 0.5 })
                {
                    // Ambiguous — disambiguate via LLM.
                    let candidates: [(String, Double)] = topK.compactMap {
                        guard let l = $0["label"] as? String,
                              let c = $0["confidence"] as? Double else { return nil }
                        return (l, c)
                    }
                    let prompt = DisambiguationPrompt.build(
                        clipName: clip.name,
                        startS: frame.startS, endS: frame.endS,
                        candidates: candidates)
                    let dx = try await ctx.inference(
                        prompt: prompt,
                        options: .init(model: "tier-fast/qwen2.5-1.5b", maxTokens: 200))
                    await ctx.emit(.metric(name: "cost.inference",
                                           value: dx.usage.usd, unit: "USD"))
                    if !dx.parsed.reasoning.isEmpty {
                        await ctx.emit(.thought(dx.parsed.reasoning))
                    }
                    if let pick = dx.parsed.bestGuess {
                        species[pick.label, default: 0] += 1
                        selectionRows.append(SelectionRow(
                            clip: clip.name,
                            start: frame.startS, end: frame.endS,
                            label: pick.label, confidence: pick.confidence))
                    }
                    if dx.parsed.unusual {
                        unusualCount += 1
                        try await emitSpectrogramPng(
                            ctx: ctx,
                            spectrogramId: (spec.payload["id"] as? String) ?? "",
                            clipName: clip.name,
                            startS: frame.startS)
                    }
                }
            }
            await ctx.emit(.progress(
                current: i + 1, total: clips.count, units: "clips"))
        }

        // -------- outputs --------
        await ctx.emit(.status("summarizing"))
        let outRoot = ctx.annotationsRoot.appendingPathComponent(ctx.jobId.raw)
        try FileManager.default.createDirectory(
            at: outRoot, withIntermediateDirectories: true)

        let selectionUrl = outRoot.appendingPathComponent("selections.txt")
        try SelectionTable.write(rows: selectionRows, to: selectionUrl)

        let summaryUrl = outRoot.appendingPathComponent("summary.md")
        try SummaryWriter.write(
            recordingsRoot: input.recordingsRoot,
            speciesCounts: species,
            unusualCount: unusualCount,
            totalSelections: selectionRows.count,
            to: summaryUrl)

        await ctx.emit(.artifact(.init(
            id: "selection", uri: selectionUrl.absoluteString,
            mediaType: "text/tab-separated-values")))
        await ctx.emit(.artifact(.init(
            id: "summary", uri: summaryUrl.absoluteString,
            mediaType: "text/markdown")))

        await ctx.emit(.status("complete"))
        return AnnotateReport(
            recordingsRoot: input.recordingsRoot,
            clipCount: clips.count,
            speciesCounts: species,
            unusualCount: unusualCount,
            selectionTableUri: selectionUrl.absoluteString,
            summaryUri: summaryUrl.absoluteString)
    }

    private func emitSpectrogramPng(
        ctx: JobContext, spectrogramId: String, clipName: String, startS: Double
    ) async throws {
        guard !spectrogramId.isEmpty else { return }
        let res = try await ctx.toolCall(SpectrogramRenderPngTool.name, [
            "spectrogram": spectrogramId,
        ])
        guard let bytes = res.payload["bytes"] as? Data else { return }
        let pngDir = ctx.annotationsRoot
            .appendingPathComponent(ctx.jobId.raw)
            .appendingPathComponent("spectrograms")
        try FileManager.default.createDirectory(
            at: pngDir, withIntermediateDirectories: true)
        let url = pngDir.appendingPathComponent(
            "\(clipName)_t\(Int(startS)).png")
        try bytes.write(to: url)
        await ctx.emit(.artifact(.init(
            id: "spectrogram_png_\(clipName)_\(Int(startS))",
            uri: url.absoluteString,
            mediaType: "image/png")))
    }
}
