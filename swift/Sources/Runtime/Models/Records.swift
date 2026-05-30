// Sources/Runtime/Models/Records.swift
//
// Data records exchanged between the agent, tools, and output writers.

import Foundation

public struct AnnotateInput: Codable, Sendable {
    public let recordingsRoot: URL
    public let modelName: String
    public let confidenceFloor: Double
    public let entropyTrigger: Double
    public init(
        recordingsRoot: URL,
        modelName: String = "BirdNET-v2.4",
        confidenceFloor: Double = 0.85,
        entropyTrigger: Double = 1.2
    ) {
        self.recordingsRoot = recordingsRoot
        self.modelName = modelName
        self.confidenceFloor = confidenceFloor
        self.entropyTrigger = entropyTrigger
    }
}

public struct SelectionRow: Codable, Sendable {
    public let clip: String
    public let start: Double        // seconds
    public let end: Double
    public let label: String
    public let confidence: Double
    public init(clip: String, start: Double, end: Double, label: String, confidence: Double) {
        self.clip = clip; self.start = start; self.end = end
        self.label = label; self.confidence = confidence
    }
}

public struct AnnotateReport: Codable, Sendable {
    public let recordingsRoot: URL
    public let clipCount: Int
    public let speciesCounts: [String: Int]
    public let unusualCount: Int
    public let selectionTableUri: String
    public let summaryUri: String
    public init(
        recordingsRoot: URL, clipCount: Int,
        speciesCounts: [String: Int], unusualCount: Int,
        selectionTableUri: String, summaryUri: String
    ) {
        self.recordingsRoot = recordingsRoot
        self.clipCount = clipCount
        self.speciesCounts = speciesCounts
        self.unusualCount = unusualCount
        self.selectionTableUri = selectionTableUri
        self.summaryUri = summaryUri
    }
}
