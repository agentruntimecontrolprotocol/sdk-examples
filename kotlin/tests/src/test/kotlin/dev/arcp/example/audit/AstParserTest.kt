package dev.arcp.example.audit

import kotlin.test.Test
import kotlin.test.assertNotNull
import kotlin.test.assertTrue

class AstParserTest {

    @Test
    fun `parses reentrant withdraw function from sample`() {
        val src = SAMPLES.reentrantSource
        val parsed = SolidityAstParser.parse(src, "0.7.6")

        assertTrue(parsed.contracts.any { it.name == "ReentrantDAO" }, "contract not parsed")
        val withdraw = parsed.functions.firstOrNull { it.name == "withdraw" }
        assertNotNull(withdraw, "withdraw function not found")
        assertTrue(withdraw.hasExternalCall, "withdraw should be flagged as having an external call")
        assertTrue(
            withdraw.writesStateAfterCall,
            "withdraw should be flagged as writing state after the external call (reentrancy hint)",
        )
    }

    @Test
    fun `parses safe vault withdraw with nonReentrant modifier`() {
        val src = SAMPLES.safeSource
        val parsed = SolidityAstParser.parse(src, "0.8.20")
        val withdraw = parsed.functions.firstOrNull { it.name == "withdraw" }
        assertNotNull(withdraw)
        assertTrue("nonReentrant" in withdraw.modifiers, "safe withdraw should have nonReentrant modifier")
    }
}
