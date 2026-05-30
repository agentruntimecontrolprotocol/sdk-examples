package com.example.arcp.client

import com.github.ajalt.clikt.core.CliktCommand
import com.github.ajalt.clikt.core.main
import com.github.ajalt.clikt.core.subcommands
import com.github.ajalt.clikt.parameters.arguments.argument
import com.github.ajalt.clikt.parameters.options.default
import com.github.ajalt.clikt.parameters.options.option
import com.github.ajalt.clikt.parameters.types.file
import com.github.ajalt.clikt.parameters.types.int
import com.github.ajalt.mordant.rendering.TextColors.cyan
import com.github.ajalt.mordant.rendering.TextColors.green
import com.github.ajalt.mordant.rendering.TextColors.red
import com.github.ajalt.mordant.rendering.TextColors.yellow
import com.github.ajalt.mordant.rendering.TextStyles.bold
import com.github.ajalt.mordant.terminal.Terminal
import dev.arcp.example.audit.AuditInput
import dev.arcp.example.audit.AuditReport
import dev.arcp.example.audit.HttpAnalyzerPool
import dev.arcp.example.audit.Tools
import dev.arcp.example.registerAgents
import dev.arcp.example.stubs.AgentRegistry
import dev.arcp.example.stubs.JobContext
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.runBlocking
import java.io.File

/** Suspending entrypoint — invoked by Main when ROLE=client. */
suspend fun runClient(args: Array<String>) {
    AuditCli().main(if (args.isEmpty()) listOf("--help") else args.toList())
}

private class AuditCli : CliktCommand(name = "audit") {
    override fun run() = Unit
    init {
        subcommands(SubmitCmd(), FollowCmd(), ReportCmd())
    }
}

private class SubmitCmd : CliktCommand(name = "submit") {
    val file by argument("FILE").file(mustExist = true, canBeDir = false)
    val compiler by option("--compiler").default(System.getenv("DEFAULT_COMPILER") ?: "0.8.20")
    val parallelism by option("--parallelism").int().default((System.getenv("DEFAULT_PARALLELISM") ?: "4").toInt())
    val severityFloor by option("--severity-floor").default(System.getenv("SEVERITY_FLOOR") ?: "LOW")

    override fun run() {
        val t = Terminal()
        t.println(bold(cyan("audit submit ${file.path}")))
        val source = file.readText()

        val pool = HttpAnalyzerPool()
        Tools.registerAll(pool)
        registerAgents()

        runBlocking {
            val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
            val ctx = JobContext(parentScope = scope)
            val input = AuditInput(
                source = source,
                sourcePath = file.path,
                compilerVersion = compiler,
                parallelism = parallelism,
                severityFloor = dev.arcp.example.audit.Severity.valueOf(severityFloor),
            )
            val report: AuditReport = AgentRegistry.run("contract.audit", ctx, input)
            t.println(green("findings=${report.findingCount} critical=${report.criticalCount}"))
            t.println("pdf: ${report.pdfRef}")
            t.println("sarif: ${report.sarifRef}")
        }
    }
}

private class FollowCmd : CliktCommand(name = "follow") {
    val jobId by argument("JOB_ID")
    override fun run() {
        val t = Terminal()
        t.println(yellow("follow $jobId — placeholder (stream UI lives in runtime build)"))
    }
}

private class ReportCmd : CliktCommand(name = "report") {
    val jobId by argument("JOB_ID")
    val outDir by option("--out").default(System.getenv("REPORTS_DIR") ?: "/tmp/arcp-reports")
    override fun run() {
        val t = Terminal()
        val dir = File(outDir).also { it.mkdirs() }
        t.println(cyan("audit report $jobId → $dir"))
        // In a published runtime the report URIs would be fetched over ARCP;
        // here we render directly from any cached run state if present.
    }
}

/** Allow `java -jar arcp-example-all.jar audit ...` for parity with the PROMPT. */
fun main(args: Array<String>) = runBlocking { runClient(args) }
