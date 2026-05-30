// Sources/Runtime/Agents/RuntimeMain.swift
//
// `swift run BioacousticRuntime` entrypoint. Reads env, registers the agent
// + tools, optionally wires an Ollama-backed inference handler, and runs a
// single in-process job for the configured `RECORDINGS_DIR`.
//
// This is intentionally NOT a long-running server in the stub mode — the
// PROMPT's spec is for an SDK runtime, but until the ARCP Swift SDK exposes
// the full @ArcpAgent / server surface, we run a single job to demonstrate
// the end-to-end pipeline on real data.

import ArcpStub
import BioacousticCore
import Foundation

@main
struct RuntimeMain {
    static func main() async {
        do {
            try await run()
        } catch {
            FileHandle.standardError.write(Data("runtime error: \(error)\n".utf8))
            exit(1)
        }
    }

    static func run() async throws {
        let env = ProcessInfo.processInfo.environment
        let recordingsRoot = URL(fileURLWithPath:
            env["RECORDINGS_DIR"] ?? "./Samples/whales")
        let modelsRoot = URL(fileURLWithPath:
            env["MODELS_DIR"] ?? "./Samples/models")
        let annotationsRoot = URL(fileURLWithPath:
            env["ANNOTATIONS_DIR"] ?? "./out")
        let modelName = env["DEFAULT_MODEL"] ?? "BirdNET-v2.4"
        let confidenceFloor = Double(env["CONFIDENCE_FLOOR"] ?? "0.85") ?? 0.85
        let entropyTrigger = Double(env["ENTROPY_TRIGGER"] ?? "1.2") ?? 1.2

        try? FileManager.default.createDirectory(
            at: annotationsRoot, withIntermediateDirectories: true)

        // Register all tools.
        let registry = ToolRegistry()
        AudioSpectrogramTool.register(in: registry)
        AudioFramingTool.register(in: registry)
        CoreMLClassifyTool.register(in: registry)
        SpectrogramRenderPngTool.register(in: registry)

        // Hard-coded credential map for the demo. In a real deployment this
        // table is populated by the runtime's lease/credential provisioner.
        let credentialMap: [String: (kind: CredentialKind, fileName: String)] = [
            "creds.coreml_model": (.coreml, "\(modelName).mlpackage"),
        ]

        // If OLLAMA_URL is set, route ctx.inference through a minimal HTTP
        // client (commented out — proves the shape, not wired in stub mode).
        if let ollamaUrl = env["OLLAMA_URL"], !ollamaUrl.isEmpty {
            InferenceInjector.shared.handler = { prompt, opts in
                // Stub Ollama path: a real implementation would POST to
                // \(ollamaUrl)/api/generate. For now, return a canned
                // "looks like option 1" reply so the agent loop completes.
                let canned = #"{"reasoning":"insufficient evidence; defaulting to top candidate","unusual":false,"candidates":[{"label":"unknown","confidence":0.4}]}"#
                _ = prompt; _ = opts
                return InferenceReply(
                    text: canned,
                    usage: .init(promptTokens: 50, completionTokens: 30, usd: 0.0005),
                    parsed: .init(
                        reasoning: "insufficient evidence; defaulting to top candidate",
                        bestGuess: nil,
                        unusual: false))
            }
        }

        let ctx = JobContext(
            recordingsRoot: recordingsRoot,
            modelsRoot: modelsRoot,
            annotationsRoot: annotationsRoot,
            tools: registry,
            credentialMap: credentialMap)

        print("[runtime] starting bioacoustic.annotate")
        print("[runtime] recordings = \(recordingsRoot.path)")
        print("[runtime] model      = \(modelName)")

        let agent = BioacousticAnnotate()
        let report = try await agent.run(ctx, input: .init(
            recordingsRoot: recordingsRoot,
            modelName: modelName,
            confidenceFloor: confidenceFloor,
            entropyTrigger: entropyTrigger))

        print("[runtime] done — \(report.clipCount) clips, "
              + "\(report.speciesCounts.values.reduce(0, +)) selections")
        print("[runtime] selection table: \(report.selectionTableUri)")
        print("[runtime] summary:         \(report.summaryUri)")
    }
}
