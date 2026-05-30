package dev.arcp.example.audit

import dev.arcp.example.stubs.JobEvent
import kotlinx.serialization.Serializable

enum class Severity { CRITICAL, HIGH, MEDIUM, LOW, INFO }
enum class Verdict { TRUE_POSITIVE, FALSE_POSITIVE, UNCERTAIN }

@Serializable
data class AuditInput(
    val source: String,
    val sourcePath: String? = null,
    val compilerVersion: String = "0.8.20",
    val parallelism: Int = 4,
    val severityFloor: Severity = Severity.LOW,
    val sourceSha: String = "",
)

@Serializable
data class AuditReport(
    val sourceSha: String,
    val findingCount: Int,
    val criticalCount: Int,
    val pdfRef: String,
    val sarifRef: String,
)

@Serializable
data class CheckInput(
    val astId: String,
    val callGraphId: String,
    val severityFloor: Severity = Severity.LOW,
)

@Serializable
data class CheckReport(val findings: List<RawFinding>)

@Serializable
data class SourceLocation(
    val file: String,
    val line: Int,
    val column: Int = 0,
    val endLine: Int = line,
    val snippet: String = "",
)

@Serializable
data class RawFinding(
    val id: String,
    val vulnerabilityClass: String,
    val analyzer: String,
    val title: String,
    val description: String,
    val severity: Severity,
    val location: SourceLocation,
) : JobEvent {
    fun applyVerdict(v: TriageVerdict): TriagedFinding =
        TriagedFinding(
            raw = this,
            verdict = v.verdict,
            reasoning = v.reasoning,
            mitigation = v.mitigation,
            severity = v.adjustedSeverity ?: severity,
        )

    companion object {
        fun of(cls: String, hit: AnalyzerHit, cg: CallGraph): RawFinding = RawFinding(
            id = "${cls}-${hit.detector}-${hit.line}",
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
}

@Serializable
data class TriageVerdict(
    val verdict: Verdict,
    val reasoning: String,
    val mitigation: String = "",
    val adjustedSeverity: Severity? = null,
)

@Serializable
data class TriagedFinding(
    val raw: RawFinding,
    val verdict: Verdict,
    val reasoning: String,
    val mitigation: String,
    val severity: Severity,
)

/** Output of an analyzer call. */
@Serializable
data class AnalyzerHit(
    val analyzer: String,
    val detector: String,
    val message: String,
    val severity: Severity,
    val file: String,
    val line: Int,
    val snippet: String = "",
)

@Serializable
data class AnalyzerResponse(val hits: List<AnalyzerHit>)

/** Per-class typed wrappers used by the children. */
@Serializable
data class SlitherReentrancyOut(val findings: List<AnalyzerHit>)
@Serializable
data class SlitherOut(val findings: List<AnalyzerHit>)
@Serializable
data class MythrilOut(val findings: List<AnalyzerHit>)
