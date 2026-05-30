// Sources/Runtime/Models/DisambiguationSchema.swift
//
// JSON schema used to constrain LLM output when disambiguating ambiguous
// frames. Smoke tests validate a known-good response against this schema.

import Foundation

public enum DisambiguationSchema {
    /// The literal JSON schema string. Used both as an inference
    /// `responseFormat` and as a validation reference in tests.
    public static let json: String = """
    {
      "type": "object",
      "required": ["reasoning", "unusual", "candidates"],
      "properties": {
        "reasoning": {"type": "string", "maxLength": 800},
        "unusual": {"type": "boolean"},
        "candidates": {
          "type": "array",
          "minItems": 1,
          "maxItems": 5,
          "items": {
            "type": "object",
            "required": ["label", "confidence"],
            "properties": {
              "label": {"type": "string"},
              "confidence": {"type": "number", "minimum": 0, "maximum": 1}
            }
          }
        },
        "best_guess": {
          "type": "object",
          "required": ["label", "confidence"],
          "properties": {
            "label": {"type": "string"},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1}
          }
        }
      }
    }
    """

    /// Validate `payload` against the schema. Returns the first error found
    /// or `nil` on success. Hand-rolled — sufficient for the demo and tests.
    public static func validate(_ payload: [String: Any]) -> String? {
        guard let r = payload["reasoning"] as? String, r.count <= 800 else {
            return "reasoning missing or too long"
        }
        guard payload["unusual"] is Bool else { return "unusual missing or wrong type" }
        guard let cands = payload["candidates"] as? [[String: Any]],
              cands.count >= 1, cands.count <= 5
        else { return "candidates missing or wrong length" }
        for (i, c) in cands.enumerated() {
            guard c["label"] is String else { return "candidate[\(i)].label missing" }
            guard let conf = c["confidence"] as? Double,
                  conf >= 0, conf <= 1
            else { return "candidate[\(i)].confidence out of range" }
        }
        if let bg = payload["best_guess"] as? [String: Any] {
            guard bg["label"] is String else { return "best_guess.label missing" }
            guard let conf = bg["confidence"] as? Double,
                  conf >= 0, conf <= 1
            else { return "best_guess.confidence out of range" }
        }
        return nil
    }
}

public enum DisambiguationPrompt {
    public static func build(
        clipName: String,
        startS: Double, endS: Double,
        candidates: [(label: String, confidence: Double)]
    ) -> String {
        var lines = [String]()
        lines.append("You are a marine/forest bioacoustic analyst.")
        lines.append("Disambiguate the following ambiguous frame and return JSON only.")
        lines.append("Clip: \(clipName)  start=\(String(format: "%.2f", startS))s "
                     + "end=\(String(format: "%.2f", endS))s")
        lines.append("Top candidates from the classifier:")
        for c in candidates {
            lines.append("  - \(c.label) (\(String(format: "%.2f", c.confidence)))")
        }
        lines.append("Respond using the schema; no prose outside the JSON.")
        return lines.joined(separator: "\n")
    }
}
