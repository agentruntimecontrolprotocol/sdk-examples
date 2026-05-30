package com.example.arcp.agents

import dev.arcp.example.audit.AuditInput
import dev.arcp.example.audit.AuditReport
import dev.arcp.example.audit.CallGraph
import dev.arcp.example.audit.CheckInput
import dev.arcp.example.audit.CheckReport
import dev.arcp.example.audit.ParsedSource
import dev.arcp.example.audit.RawFinding
import dev.arcp.example.audit.SarifBundle
import dev.arcp.example.audit.Severity
import dev.arcp.example.audit.TriagedFinding
import dev.arcp.example.audit.TriageVerdict
import dev.arcp.example.audit.Verdict
import dev.arcp.example.audit.report.AuditPdf
import dev.arcp.example.audit.triage.TriagePrompt
import dev.arcp.example.stubs.ArcpAgent
import dev.arcp.example.stubs.ArtifactRef
import dev.arcp.example.stubs.InferenceOptions
import dev.arcp.example.stubs.JobContext
import dev.arcp.example.stubs.LeaseRequest
import dev.arcp.example.stubs.Metric
import dev.arcp.example.stubs.Progress
import dev.arcp.example.stubs.ResponseFormat
import dev.arcp.example.stubs.Status
import dev.arcp.example.stubs.Thought
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.asFlow
import kotlinx.coroutines.flow.emitAll
import kotlinx.coroutines.flow.filter
import kotlinx.coroutines.flow.filterIsInstance
import kotlinx.coroutines.flow.flatMapMerge
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.toList
import java.util.concurrent.atomic.AtomicInteger

/**
 * Parent auditor — fans out the 8 vulnerability-class children, triages with
 * the model, renders PDF + SARIF artifacts, emits severity metrics.
 *
 * Mirrors PROMPT §5/§7 line-for-line; the only deviation is `delegate` returns
 * a typed `ChildJob<CheckReport>` instead of an opaque handle so the awaitable
 * is explicit.
 */
@ArcpAgent("contract.audit")
class ContractAudit {

    private val classes = listOf(
        "reentrancy", "integer_overflow", "unchecked_external_call",
        "oracle_manipulation", "access_control", "signature_replay",
        "frontrunnable", "tx_origin",
    )

    @OptIn(kotlinx.coroutines.ExperimentalCoroutinesApi::class)
    suspend operator fun invoke(ctx: JobContext, input: AuditInput): AuditReport = coroutineScope {
        ctx.emit(Status("parsing"))
        val src: ParsedSource = ctx.toolCall(
            "solidity.parse_ast",
            mapOf("source" to input.source, "compiler" to input.compilerVersion),
        )

        ctx.emit(Status("mapping_callgraph"))
        val cg: CallGraph = ctx.toolCall("callgraph.build", mapOf("ast" to src))
        val cgRef = ctx.upload(cg.renderPng(), "image/png")
        ctx.emit(ArtifactRef(cgRef.uri, "image/png"))

        ctx.emit(Status("fanout_checks"))
        val classesDone = AtomicInteger(0)

        val findings: List<RawFinding> = classes
            .asFlow()
            .flatMapMerge(concurrency = input.parallelism) { cls ->
                flow {
                    val child = ctx.delegate<CheckInput, CheckReport>(
                        agent = "contract.check_$cls",
                        input = CheckInput(src.astId, cg.id, input.severityFloor),
                        leaseRequest = LeaseRequest(
                            toolCall = leaseGrantsFor(cls),
                            modelUse = listOf("tier-fast/*"),
                            costBudget = listOf("USD:0.10"),
                        ),
                    )
                    emitAll(child.eventsAsFlow().filterIsInstance<RawFinding>())
                    val report = child.awaitResult()
                    report.findings.forEach { emit(it) }
                    ctx.emit(Progress(classesDone.incrementAndGet(), classes.size, "vuln_classes"))
                }
            }
            .toList()

        ctx.emit(Status("triaging_findings"))
        val triaged = triageWithModel(ctx, findings, src)

        ctx.emit(Status("synthesizing"))

        val pdf = AuditPdf.render(triaged, cg, src)
        val pdfRef = ctx.upload(pdf, "application/pdf")
        ctx.emit(ArtifactRef(pdfRef.uri, "application/pdf"))

        val sarif = SarifBundle.from(triaged, src)
        val sarifRef = ctx.upload(sarif.toJsonBytes(), "application/sarif+json")
        ctx.emit(ArtifactRef(sarifRef.uri, "application/sarif+json"))

        triaged.groupBy { it.severity }.forEach { (sev, list) ->
            ctx.emit(Metric("findings.${sev.name.lowercase()}.count", list.size.toDouble(), "findings"))
        }

        ctx.emit(Status("complete"))
        return@coroutineScope AuditReport(
            sourceSha = input.sourceSha.ifEmpty { src.astId },
            findingCount = triaged.size,
            criticalCount = triaged.count { it.severity == Severity.CRITICAL },
            pdfRef = pdfRef.uri,
            sarifRef = sarifRef.uri,
        )
    }

    @OptIn(kotlinx.coroutines.ExperimentalCoroutinesApi::class)
    private suspend fun triageWithModel(
        ctx: JobContext,
        findings: List<RawFinding>,
        src: ParsedSource,
    ): List<TriagedFinding> {
        return findings.asFlow()
            .flatMapMerge(concurrency = 4) { f ->
                flow {
                    val verdict = ctx.inference<TriageVerdict>(
                        prompt = TriagePrompt.build(f, src.sliceAround(f.location, 40)),
                        opts = InferenceOptions(
                            model = "tier-fast/qwen2.5-1.5b",
                            maxTokens = 350,
                            responseFormat = ResponseFormat.json<TriageVerdict>(),
                        ),
                    )
                    ctx.emit(Metric("cost.inference", verdict.usage.usd, "USD"))
                    ctx.emit(Thought(verdict.parsed.reasoning))
                    emit(f.applyVerdict(verdict.parsed))
                }
            }
            .filter { it.verdict != Verdict.FALSE_POSITIVE }
            .toList()
    }

    companion object {
        fun leaseGrantsFor(cls: String): List<String> = when (cls) {
            "reentrancy"              -> listOf("solidity.parse_ast", "callgraph.build", "slither.reentrancy")
            "integer_overflow"        -> listOf("solidity.parse_ast", "slither.integer-overflow")
            "unchecked_external_call" -> listOf("solidity.parse_ast", "slither.unchecked-external-call")
            "oracle_manipulation"     -> listOf("solidity.parse_ast", "callgraph.build", "mythril.simple", "slither.uninitialized-storage")
            "access_control"          -> listOf("solidity.parse_ast", "slither.access-control")
            "signature_replay"        -> listOf("solidity.parse_ast", "mythril.simple")
            "frontrunnable"           -> listOf("solidity.parse_ast", "callgraph.build", "slither.front-running")
            "tx_origin"               -> listOf("solidity.parse_ast", "slither.tx-origin")
            else                      -> emptyList()
        }
    }
}
