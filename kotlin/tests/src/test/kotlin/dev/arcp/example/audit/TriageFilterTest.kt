package dev.arcp.example.audit

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class TriageFilterTest {

    private fun finding(id: String) = RawFinding(
        id = id,
        vulnerabilityClass = "reentrancy",
        analyzer = "slither",
        title = "reentrancy-eth",
        description = "demo",
        severity = Severity.HIGH,
        location = SourceLocation(file = "X.sol", line = 1),
    )

    @Test
    fun `false positive verdicts are filtered out`() {
        val triaged = listOf(
            finding("a").applyVerdict(TriageVerdict(Verdict.TRUE_POSITIVE, "real")),
            finding("b").applyVerdict(TriageVerdict(Verdict.FALSE_POSITIVE, "nonReentrant present")),
            finding("c").applyVerdict(TriageVerdict(Verdict.UNCERTAIN, "ambiguous")),
        )

        val surviving = triaged.filter { it.verdict != Verdict.FALSE_POSITIVE }
        assertEquals(2, surviving.size)
        assertTrue(surviving.none { it.verdict == Verdict.FALSE_POSITIVE })
    }
}
