package dev.arcp.example

import com.example.arcp.agents.CheckAccessControl
import com.example.arcp.agents.CheckFrontrunnable
import com.example.arcp.agents.CheckIntegerOverflow
import com.example.arcp.agents.CheckOracleManipulation
import com.example.arcp.agents.CheckReentrancy
import com.example.arcp.agents.CheckSignatureReplay
import com.example.arcp.agents.CheckTxOrigin
import com.example.arcp.agents.CheckUncheckedExternalCall
import com.example.arcp.agents.ContractAudit
import com.example.arcp.client.runClient
import dev.arcp.example.audit.AuditInput
import dev.arcp.example.audit.AuditReport
import dev.arcp.example.audit.CheckInput
import dev.arcp.example.audit.CheckReport
import dev.arcp.example.audit.HttpAnalyzerPool
import dev.arcp.example.audit.Tools
import dev.arcp.example.stubs.AgentRegistry
import dev.arcp.example.stubs.JobContext
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.coroutineScope

/**
 * Entrypoint dispatched on `ROLE` (runtime|client). The runtime registers
 * every agent + tool and (in production) opens the ARCP transport. Here, in
 * the absence of a published high-level SDK harness, we just keep the
 * registry warm and print a readiness banner; the smoke tests drive the
 * agents directly through the registry.
 */
fun main() {
    when (val role = System.getenv("ROLE") ?: "runtime") {
        "runtime" -> runRuntime()
        "client" -> runBlocking { runClient(args = emptyArray()) }
        else -> error("unknown ROLE='$role' (expected runtime|client)")
    }
}

fun registerAgents() {
    val parent = ContractAudit()
    AgentRegistry.register<AuditInput, AuditReport>("contract.audit") { ctx, input -> parent(ctx, input) }
    AgentRegistry.register<CheckInput, CheckReport>("contract.check_reentrancy") { ctx, i -> CheckReentrancy()(ctx, i) }
    AgentRegistry.register<CheckInput, CheckReport>("contract.check_integer_overflow") { ctx, i -> CheckIntegerOverflow()(ctx, i) }
    AgentRegistry.register<CheckInput, CheckReport>("contract.check_unchecked_external_call") { ctx, i -> CheckUncheckedExternalCall()(ctx, i) }
    AgentRegistry.register<CheckInput, CheckReport>("contract.check_oracle_manipulation") { ctx, i -> CheckOracleManipulation()(ctx, i) }
    AgentRegistry.register<CheckInput, CheckReport>("contract.check_access_control") { ctx, i -> CheckAccessControl()(ctx, i) }
    AgentRegistry.register<CheckInput, CheckReport>("contract.check_signature_replay") { ctx, i -> CheckSignatureReplay()(ctx, i) }
    AgentRegistry.register<CheckInput, CheckReport>("contract.check_frontrunnable") { ctx, i -> CheckFrontrunnable()(ctx, i) }
    AgentRegistry.register<CheckInput, CheckReport>("contract.check_tx_origin") { ctx, i -> CheckTxOrigin()(ctx, i) }
}

private fun runRuntime() {
    val pool = HttpAnalyzerPool()
    Tools.registerAll(pool)
    registerAgents()
    println("arcp-runtime ready — registered contract.audit + 8 children")
    // Park forever; the real ARCP transport would own this thread.
    Thread.currentThread().join()
}
