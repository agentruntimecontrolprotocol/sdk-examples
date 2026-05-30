// Sources/Runtime/Stubs/ArcpStub.swift
//
// Minimal ARCP SDK surface used by the bioacoustic example. The published
// `agentruntimecontrolprotocol/swift-sdk` exposes a lower-level
// `ARCPRuntime` actor + `ToolHandler` protocol; the PROMPT uses an idiomatic
// agent-flavoured wrapper that has not yet landed upstream. Each public type
// here is annotated with the TODO that points at the real SDK API it should
// be replaced by once it exists.
//
// Everything in this file is deterministic and side-effect free — it is the
// reason the smoke tests can run without docker, network, or a real
// runtime/server.
//
// TODO: replace with real SDK API when published
//       (target: import ARCP; import ARCPServer)

import Foundation

// MARK: - Identifiers & references

public struct JobId: Hashable, Sendable, CustomStringConvertible {
    public let raw: String
    public init(_ raw: String) { self.raw = raw }
    public var description: String { raw }
    public static func random() -> JobId {
        JobId("job_\(UUID().uuidString.prefix(8).lowercased())")
    }
}

public struct ArtifactRef: Hashable, Sendable {
    public let id: String
    public let uri: String
    public let mediaType: String
    public init(id: String, uri: String, mediaType: String) {
        self.id = id; self.uri = uri; self.mediaType = mediaType
    }
}

// MARK: - Provisioned credentials (RFC §9.8)

public enum CredentialKind: String, Sendable {
    case coreml, onnx, generic
}

public struct CredentialHandle: Sendable {
    public let id: String
    public let ref: String          // opaque; the tool resolves into a real path
    public let kind: CredentialKind
    public let path: URL            // resolved local path under /data/models/
    public init(id: String, ref: String, kind: CredentialKind, path: URL) {
        self.id = id; self.ref = ref; self.kind = kind; self.path = path
    }
}

// MARK: - Event surface (what `ctx.emit(.foo(...))` carries)

public enum AgentEvent: Sendable {
    case status(String)
    case metric(name: String, value: Double, unit: String)
    case progress(current: Int, total: Int, units: String)
    case thought(String)
    case log(level: String, message: String)
    case artifact(ArtifactRef)
}

// MARK: - Tool result envelope

public struct ToolResult: Sendable {
    public let id: String
    public let payload: [String: Any]
    public init(id: String, payload: [String: Any]) {
        self.id = id; self.payload = payload
    }
}

// Convenience accessors so the agent can write
//     let r = try await ctx.toolCall(...)
//     for frame in r.frames { ... }
// without each tool needing a bespoke struct.
public extension ToolResult {
    var frames: [FrameRef] {
        (payload["frames"] as? [[String: Any]])?.compactMap(FrameRef.init(payload:)) ?? []
    }
}

public struct FrameRef: Sendable {
    public let id: String
    public let startS: Double
    public let endS: Double
    public let path: String?
    public init?(payload: [String: Any]) {
        guard let id = payload["id"] as? String,
              let s = payload["startS"] as? Double,
              let e = payload["endS"] as? Double
        else { return nil }
        self.id = id; self.startS = s; self.endS = e
        self.path = payload["path"] as? String
    }
    public init(id: String, startS: Double, endS: Double, path: String? = nil) {
        self.id = id; self.startS = startS; self.endS = endS; self.path = path
    }
}

// MARK: - JobContext (the thing handed to the agent)

/// Lightweight in-process JobContext suitable for the example. Records every
/// emitted event for tests / TUI replay. Resolves `toolCall` by dispatching
/// against a registered tool table.
public final class JobContext: @unchecked Sendable {
    public let jobId: JobId
    public let recordingsRoot: URL
    public let modelsRoot: URL
    public let annotationsRoot: URL
    private let tools: ToolRegistry
    private let credentialMap: [String: (kind: CredentialKind, fileName: String)]

    private let lock = NSLock()
    public private(set) var events: [AgentEvent] = []

    public init(
        jobId: JobId = .random(),
        recordingsRoot: URL,
        modelsRoot: URL,
        annotationsRoot: URL,
        tools: ToolRegistry,
        credentialMap: [String: (kind: CredentialKind, fileName: String)]
    ) {
        self.jobId = jobId
        self.recordingsRoot = recordingsRoot
        self.modelsRoot = modelsRoot
        self.annotationsRoot = annotationsRoot
        self.tools = tools
        self.credentialMap = credentialMap
    }

    public func emit(_ event: AgentEvent) async {
        lock.lock(); events.append(event); lock.unlock()
    }

    public func snapshotEvents() -> [AgentEvent] {
        lock.lock(); defer { lock.unlock() }
        return events
    }

    public func listFiles(under root: URL, matching glob: String) async throws -> [FileEntry] {
        let fm = FileManager.default
        guard let it = fm.enumerator(at: root, includingPropertiesForKeys: nil) else {
            return []
        }
        var out: [FileEntry] = []
        let suffix = glob.hasPrefix("*") ? String(glob.dropFirst()) : glob
        for case let url as URL in it {
            if url.path.hasSuffix(suffix) {
                out.append(FileEntry(name: url.lastPathComponent, path: url.path))
            }
        }
        return out.sorted { $0.path < $1.path }
    }

    public func openProvisionedCredential(
        name: String, kind: CredentialKind
    ) async throws -> CredentialHandle {
        // §9.8: the lease references a logical name; the runtime maps it to
        // a concrete file under /data/models/ (or wherever modelsRoot points).
        guard let entry = credentialMap[name] else {
            throw ArcpStubError.credentialNotFound(name: name)
        }
        let path = modelsRoot.appendingPathComponent(entry.fileName)
        return CredentialHandle(
            id: "cred_\(UUID().uuidString.prefix(6).lowercased())",
            ref: "arcp://credentials/\(jobId.raw)/\(name)",
            kind: entry.kind,
            path: path
        )
    }

    public func toolCall(
        _ name: String, _ args: [String: Any]
    ) async throws -> ToolResult {
        try await tools.invoke(name: name, args: args, ctx: self)
    }

    /// Inference shim. The example never actually calls a model in tests; the
    /// runtime executable wires this up to a tiny ollama HTTP client.
    public func inference(prompt: String, options: InferenceOptions) async throws -> InferenceReply {
        if let injected = InferenceInjector.shared.handler {
            return try await injected(prompt, options)
        }
        return InferenceReply(
            text: "{}",
            usage: .init(promptTokens: 0, completionTokens: 0, usd: 0),
            parsed: .empty
        )
    }
}

public struct FileEntry: Sendable, Hashable {
    public let name: String
    public let path: String
    public init(name: String, path: String) { self.name = name; self.path = path }
}

public enum ArcpStubError: Error, CustomStringConvertible {
    case credentialNotFound(name: String)
    case unknownTool(String)
    case badArguments(String)
    public var description: String {
        switch self {
        case .credentialNotFound(let n): return "provisioned credential not found: \(n)"
        case .unknownTool(let t):        return "unknown tool: \(t)"
        case .badArguments(let m):       return "bad tool arguments: \(m)"
        }
    }
}

// MARK: - Tool registry

public typealias ToolHandlerFn = (_ args: [String: Any], _ ctx: JobContext) async throws -> ToolResult

public final class ToolRegistry: @unchecked Sendable {
    private var table: [String: ToolHandlerFn] = [:]
    private let lock = NSLock()
    public init() {}

    public func register(_ name: String, _ handler: @escaping ToolHandlerFn) {
        lock.lock(); table[name] = handler; lock.unlock()
    }

    public func invoke(name: String, args: [String: Any], ctx: JobContext) async throws -> ToolResult {
        lock.lock(); let h = table[name]; lock.unlock()
        guard let h else { throw ArcpStubError.unknownTool(name) }
        return try await h(args, ctx)
    }

    public var registeredNames: [String] {
        lock.lock(); defer { lock.unlock() }
        return table.keys.sorted()
    }
}

// MARK: - Inference shim plumbing

public struct InferenceOptions: Sendable {
    public let model: String
    public let maxTokens: Int
    public init(model: String, maxTokens: Int) {
        self.model = model; self.maxTokens = maxTokens
    }
}

public struct InferenceUsage: Sendable {
    public let promptTokens: Int
    public let completionTokens: Int
    public let usd: Double
    public init(promptTokens: Int, completionTokens: Int, usd: Double) {
        self.promptTokens = promptTokens
        self.completionTokens = completionTokens
        self.usd = usd
    }
}

public struct InferenceReply: Sendable {
    public let text: String
    public let usage: InferenceUsage
    public let parsed: DisambiguationParsed
    public init(text: String, usage: InferenceUsage, parsed: DisambiguationParsed) {
        self.text = text; self.usage = usage; self.parsed = parsed
    }
}

public struct DisambiguationParsed: Sendable {
    public struct Candidate: Sendable {
        public let label: String
        public let confidence: Double
        public init(label: String, confidence: Double) {
            self.label = label; self.confidence = confidence
        }
    }
    public let reasoning: String
    public let bestGuess: Candidate?
    public let unusual: Bool
    public init(reasoning: String, bestGuess: Candidate?, unusual: Bool) {
        self.reasoning = reasoning; self.bestGuess = bestGuess; self.unusual = unusual
    }
    public static let empty = DisambiguationParsed(
        reasoning: "", bestGuess: nil, unusual: false)
}

/// Test/runtime hook: anything that wants to swap the inference behaviour
/// (the runtime binary wires this to Ollama; tests inject a fake) sets
/// `InferenceInjector.shared.handler`.
public final class InferenceInjector: @unchecked Sendable {
    public static let shared = InferenceInjector()
    public var handler: ((String, InferenceOptions) async throws -> InferenceReply)?
    private init() {}
}
