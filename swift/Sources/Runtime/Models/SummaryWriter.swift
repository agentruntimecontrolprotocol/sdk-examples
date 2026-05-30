// Sources/Runtime/Models/SummaryWriter.swift
//
// Renders the markdown summary that ships with every annotation job.

import Foundation

public enum SummaryWriter {
    public static func render(
        recordingsRoot: URL,
        speciesCounts: [String: Int],
        unusualCount: Int,
        totalSelections: Int
    ) -> String {
        let topSpecies = speciesCounts.sorted { $0.value > $1.value }
        let topLine = topSpecies.prefix(3).map { "**\($0.key)** (\($0.value))" }
            .joined(separator: ", ")
        let dateStr = ISO8601DateFormatter().string(from: Date())

        var md = ""
        md += "# Bioacoustic annotation summary\n\n"
        md += "- **Recordings root**: `\(recordingsRoot.path)`\n"
        md += "- **Generated**: \(dateStr)\n"
        md += "- **Total selections**: \(totalSelections)\n"
        md += "- **Unusual clips**: \(unusualCount)\n\n"

        md += "## Species inventory\n\n"
        if speciesCounts.isEmpty {
            md += "_(no high-confidence detections)_\n\n"
        } else {
            md += "| Species | Count |\n|---|---:|\n"
            for (label, count) in topSpecies {
                md += "| \(label) | \(count) |\n"
            }
            md += "\n"
        }

        md += "## What's notable\n\n"
        if unusualCount > 0 {
            md += "Detected \(unusualCount) frame(s) with overlapping or ambiguous calls "
            md += "that required model disambiguation. Top picks across the session: \(topLine).\n"
        } else if totalSelections > 0 {
            md += "All detections were high-confidence single-species calls. "
            md += "Top species: \(topLine).\n"
        } else {
            md += "No species detected at the configured confidence floor. "
            md += "Consider lowering `CONFIDENCE_FLOOR` or verifying the input recordings.\n"
        }
        return md
    }

    public static func write(
        recordingsRoot: URL, speciesCounts: [String: Int],
        unusualCount: Int, totalSelections: Int, to url: URL
    ) throws {
        let md = render(
            recordingsRoot: recordingsRoot,
            speciesCounts: speciesCounts,
            unusualCount: unusualCount,
            totalSelections: totalSelections)
        try md.write(to: url, atomically: true, encoding: .utf8)
    }
}
