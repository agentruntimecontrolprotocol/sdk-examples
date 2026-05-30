// Sources/Client/main.swift
//
// `bioacoustic` — ArgumentParser CLI for the bioacoustic example.
//
//   bioacoustic annotate --in <dir> [--model NAME]
//   bioacoustic list
//   bioacoustic open <job_id>
//
// In stub mode the "submit" path is in-process — the client invokes the
// agent directly so `swift run bioacoustic annotate ...` works without
// docker. When the real SDK lands, swap the body for an ARCPClient that
// connects to the runtime over WebSocket.

import ArcpStub
import ArgumentParser
import BioacousticCore
import Foundation

@main
struct Bioacoustic: AsyncParsableCommand {
    static let configuration = CommandConfiguration(
        commandName: "bioacoustic",
        abstract: "On-device bioacoustic classification client.",
        subcommands: [Annotate.self, List.self, Open.self])
}

struct Annotate: AsyncParsableCommand {
    static let configuration = CommandConfiguration(
        commandName: "annotate",
        abstract: "Submit a per-directory classification job.")

    @Option(name: [.long, .customShort("i")],
            help: "Directory of WAV recordings.")
    var inDir: String

    @Option(name: .long, help: "Model name (logical handle).")
    var model: String = ProcessInfo.processInfo
        .environment["DEFAULT_MODEL"] ?? "BirdNET-v2.4"

    @Option(name: .long, help: "Output root for annotations.")
    var out: String = ProcessInfo.processInfo
        .environment["ANNOTATIONS_DIR"] ?? "./out"

    @Option(name: .long, help: "Models root directory.")
    var modelsDir: String = ProcessInfo.processInfo
        .environment["MODELS_DIR"] ?? "./Samples/models"

    func run() async throws {
        let recordings = URL(fileURLWithPath: inDir)
        let modelsRoot = URL(fileURLWithPath: modelsDir)
        let annotationsRoot = URL(fileURLWithPath: out)
        try? FileManager.default.createDirectory(
            at: annotationsRoot, withIntermediateDirectories: true)

        let registry = ToolRegistry()
        AudioSpectrogramTool.register(in: registry)
        AudioFramingTool.register(in: registry)
        CoreMLClassifyTool.register(in: registry)
        SpectrogramRenderPngTool.register(in: registry)

        let ctx = JobContext(
            recordingsRoot: recordings,
            modelsRoot: modelsRoot,
            annotationsRoot: annotationsRoot,
            tools: registry,
            credentialMap: [
                "creds.coreml_model": (.coreml, "\(model).mlpackage"),
            ])

        print("[client] submit job -> bioacoustic.annotate")
        print("[client] in:    \(recordings.path)")
        print("[client] model: \(model)")

        let agent = BioacousticAnnotate()
        let report = try await agent.run(ctx, input: .init(
            recordingsRoot: recordings, modelName: model))

        for ev in ctx.snapshotEvents() { Self.render(ev) }

        print("")
        print("[client] selection table: \(report.selectionTableUri)")
        print("[client] summary:         \(report.summaryUri)")
        print("[client] species counts:  \(report.speciesCounts)")
    }

    private static func render(_ ev: AgentEvent) {
        switch ev {
        case .status(let s):                     print("  status   - \(s)")
        case .metric(let n, let v, let u):       print("  metric   - \(n) = \(v) \(u)")
        case .progress(let cur, let tot, let u): print("  progress - \(cur)/\(tot) \(u)")
        case .thought(let t):                    print("  thought  - \(t)")
        case .log(_, let m):                     print("  log      - \(m)")
        case .artifact(let a):                   print("  artifact - \(a.id) [\(a.mediaType)] \(a.uri)")
        }
    }
}

struct List: ParsableCommand {
    static let configuration = CommandConfiguration(
        commandName: "list",
        abstract: "List active jobs in the output directory.")

    @Option(name: .long, help: "Annotations root to scan.")
    var out: String = ProcessInfo.processInfo
        .environment["ANNOTATIONS_DIR"] ?? "./out"

    mutating func run() throws {
        let outRoot = URL(fileURLWithPath: out)
        guard let entries = try? FileManager.default.contentsOfDirectory(
            at: outRoot, includingPropertiesForKeys: nil) else
        {
            print("(no jobs found at \(outRoot.path))")
            return
        }
        let jobs = entries.filter { (try? $0.resourceValues(
            forKeys: [.isDirectoryKey]).isDirectory) == true }
        if jobs.isEmpty { print("(no jobs)"); return }
        for j in jobs.sorted(by: { $0.lastPathComponent < $1.lastPathComponent }) {
            print(j.lastPathComponent)
        }
    }
}

struct Open: ParsableCommand {
    static let configuration = CommandConfiguration(
        commandName: "open",
        abstract: "Print artifact paths for a job_id.")

    @Argument(help: "Job ID (directory name under --out).")
    var jobId: String

    @Option(name: .long, help: "Annotations root.")
    var out: String = ProcessInfo.processInfo
        .environment["ANNOTATIONS_DIR"] ?? "./out"

    mutating func run() throws {
        let dir = URL(fileURLWithPath: out).appendingPathComponent(jobId)
        guard FileManager.default.fileExists(atPath: dir.path) else {
            throw ValidationError("no such job: \(jobId)")
        }
        let sel = dir.appendingPathComponent("selections.txt")
        let sum = dir.appendingPathComponent("summary.md")
        print("selection table: \(sel.path)")
        print("summary:         \(sum.path)")
        let pngs = dir.appendingPathComponent("spectrograms")
        if let pngList = try? FileManager.default.contentsOfDirectory(
            at: pngs, includingPropertiesForKeys: nil), !pngList.isEmpty
        {
            print("spectrograms:")
            for p in pngList.sorted(by: { $0.path < $1.path }) {
                print("  \(p.path)")
            }
        }
    }
}
