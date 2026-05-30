package com.example.arcp.agents

import dev.arcp.example.audit.AnalyzerResponse
import dev.arcp.example.audit.CallGraph
import dev.arcp.example.audit.CheckInput
import dev.arcp.example.audit.CheckReport
import dev.arcp.example.audit.ParsedSource
import dev.arcp.example.audit.RawFinding
import dev.arcp.example.audit.SourceLocation
import dev.arcp.example.stubs.JobContext

internal object CheckHelpers {
    suspend fun ast(ctx: JobContext, input: CheckInput): ParsedSource =
        ctx.toolCall("solidity.parse_ast", mapOf("astId" to input.astId))

    suspend fun callgraph(ctx: JobContext, ast: ParsedSource): CallGraph =
        ctx.toolCall("callgraph.build", mapOf("ast" to ast))

    suspend fun runDetector(
        ctx: JobContext,
        cls: String,
        detector: String,
        ast: ParsedSource,
    ): CheckReport {
        val raw: AnalyzerResponse = ctx.toolCall(detector, mapOf("source" to ast.source, "ast" to ast))
        val findings = raw.hits.map { hit ->
            RawFinding(
                id = "$cls-${hit.detector}-${hit.line}",
                vulnerabilityClass = cls,
                analyzer = hit.analyzer,
                title = hit.detector,
                description = hit.message,
                severity = hit.severity,
                location = SourceLocation(
                    file = hit.file,
                    line = hit.line,
                    snippet = hit.snippet,
                ),
            )
        }
        findings.forEach { ctx.emit(it) }
        return CheckReport(findings = findings)
    }
}
