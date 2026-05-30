package com.example.arcp.agents

import dev.arcp.example.audit.CheckInput
import dev.arcp.example.audit.CheckReport
import dev.arcp.example.stubs.ArcpAgent
import dev.arcp.example.stubs.JobContext

@ArcpAgent("contract.check_oracle_manipulation")
class CheckOracleManipulation {
    suspend operator fun invoke(ctx: JobContext, input: CheckInput): CheckReport {
        val ast = CheckHelpers.ast(ctx, input)
        CheckHelpers.callgraph(ctx, ast)
        return CheckHelpers.runDetector(ctx, "oracle_manipulation", "slither.uninitialized-storage", ast)
    }
}
