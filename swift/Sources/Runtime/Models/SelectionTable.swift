// Sources/Runtime/Models/SelectionTable.swift
//
// Raven Pro 1.4 selection-table emitter. The format is a tab-separated text
// file with a fixed first column ("Selection") that biologists open directly
// in Raven Pro's "Open Selection Table" dialog.

import Foundation

public enum SelectionTable {
    public static let headerColumns: [String] = [
        "Selection",
        "View",
        "Channel",
        "Begin Time (s)",
        "End Time (s)",
        "Low Freq (Hz)",
        "High Freq (Hz)",
        "Annotation",
        "Confidence",
        "Clip",
    ]

    public static func render(rows: [SelectionRow]) -> String {
        var lines: [String] = []
        lines.append(headerColumns.joined(separator: "\t"))
        for (i, r) in rows.enumerated() {
            let cols: [String] = [
                "\(i + 1)",
                "Spectrogram 1",
                "1",
                fmt(r.start),
                fmt(r.end),
                "0",
                "24000",
                r.label,
                fmt(r.confidence),
                r.clip,
            ]
            lines.append(cols.joined(separator: "\t"))
        }
        return lines.joined(separator: "\n") + "\n"
    }

    public static func write(rows: [SelectionRow], to url: URL) throws {
        let text = render(rows: rows)
        try text.write(to: url, atomically: true, encoding: .utf8)
    }

    static func fmt(_ d: Double) -> String {
        String(format: "%.4f", d)
    }
}
