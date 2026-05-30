package dev.arcp.example.audit.triage

import dev.arcp.example.audit.RawFinding

object TriagePrompt {
    fun build(f: RawFinding, sourceSlice: String): String = buildString {
        appendLine("You are a smart-contract security auditor.")
        appendLine()
        appendLine("An analyzer flagged a potential issue. Decide whether it is a true")
        appendLine("positive, false positive, or uncertain. Reply with JSON matching the")
        appendLine("schema: {verdict, reasoning, mitigation, adjustedSeverity}.")
        appendLine()
        appendLine("Vulnerability class: ${f.vulnerabilityClass}")
        appendLine("Analyzer/detector: ${f.analyzer} / ${f.title}")
        appendLine("Reported severity: ${f.severity}")
        appendLine("Location: ${f.location.file}:${f.location.line}")
        appendLine("Analyzer description: ${f.description}")
        appendLine()
        appendLine("Source context:")
        appendLine("```solidity")
        appendLine(sourceSlice)
        appendLine("```")
    }
}
