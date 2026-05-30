package dev.arcp.example.audit

import com.example.arcp.agents.CheckReentrancy
import dev.arcp.example.stubs.JobContext
import dev.arcp.example.stubs.ToolRegistry
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.runBlocking
import kotlin.test.AfterTest
import kotlin.test.BeforeTest
import kotlin.test.Test
import kotlin.test.assertEquals

class CheckReentrancyTest {

    @BeforeTest fun setup() { ToolRegistry.clear() }
    @AfterTest  fun tearDown() { ToolRegistry.clear() }

    @Test
    fun `reentrancy child returns one finding from stub analyzer-pool`() = runBlocking {
        // Parse the reentrant sample so the AST is in cache for the child.
        val parsed = SolidityAstParser.parse(SAMPLES.reentrantSource, "0.7.6")

        val pool = InMemoryAnalyzerPool().apply {
            setFixture(
                "slither.reentrancy",
                AnalyzerResponse(
                    listOf(
                        AnalyzerHit(
                            analyzer = "slither",
                            detector = "reentrancy-eth",
                            message = "External call before state update in withdraw()",
                            severity = Severity.CRITICAL,
                            file = "Reentrant.sol",
                            line = 14,
                            snippet = "msg.sender.call{value: amount}(\"\")",
                        ),
                    ),
                ),
            )
        }
        Tools.registerAll(pool)

        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
        val ctx = JobContext(parentScope = scope)
        val report = CheckReentrancy().invoke(
            ctx,
            CheckInput(astId = parsed.astId, callGraphId = parsed.astId, severityFloor = Severity.LOW),
        )

        assertEquals(1, report.findings.size)
        assertEquals("reentrancy", report.findings.first().vulnerabilityClass)
        assertEquals(Severity.CRITICAL, report.findings.first().severity)
    }
}
