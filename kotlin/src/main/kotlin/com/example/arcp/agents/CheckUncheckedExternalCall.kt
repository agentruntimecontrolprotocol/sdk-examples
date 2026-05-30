package com.example.arcp.agents

import dev.arcp.example.audit.CheckInput
import dev.arcp.example.audit.CheckReport
import dev.arcp.example.stubs.ArcpAgent
import dev.arcp.example.stubs.JobContext

@ArcpAgent("contract.check_unchecked_external_call")
class CheckUncheckedExternalCall {
    suspend operator fun invoke(ctx: JobContext, input: CheckInput): CheckReport {
        val ast = CheckHelpers.ast(ctx, input)
        return CheckHelpers.runDetector(ctx, "unchecked_external_call", "slither.unchecked-external-call", ast)
    }
}
