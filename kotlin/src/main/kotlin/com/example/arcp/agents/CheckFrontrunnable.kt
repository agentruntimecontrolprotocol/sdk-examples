package com.example.arcp.agents

import dev.arcp.example.audit.CheckInput
import dev.arcp.example.audit.CheckReport
import dev.arcp.example.stubs.ArcpAgent
import dev.arcp.example.stubs.JobContext

@ArcpAgent("contract.check_frontrunnable")
class CheckFrontrunnable {
    suspend operator fun invoke(ctx: JobContext, input: CheckInput): CheckReport {
        val ast = CheckHelpers.ast(ctx, input)
        CheckHelpers.callgraph(ctx, ast)
        return CheckHelpers.runDetector(ctx, "frontrunnable", "slither.front-running", ast)
    }
}
