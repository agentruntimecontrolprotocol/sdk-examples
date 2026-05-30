package com.example.arcp.agents

import dev.arcp.example.audit.CheckInput
import dev.arcp.example.audit.CheckReport
import dev.arcp.example.stubs.ArcpAgent
import dev.arcp.example.stubs.JobContext

@ArcpAgent("contract.check_tx_origin")
class CheckTxOrigin {
    suspend operator fun invoke(ctx: JobContext, input: CheckInput): CheckReport {
        val ast = CheckHelpers.ast(ctx, input)
        return CheckHelpers.runDetector(ctx, "tx_origin", "slither.tx-origin", ast)
    }
}
