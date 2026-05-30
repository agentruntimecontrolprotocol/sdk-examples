package dev.arcp.example.audit

import com.example.arcp.agents.ContractAudit
import kotlin.test.Test
import kotlin.test.assertEquals

class LeaseGrantsTest {

    @Test
    fun `reentrancy grants match PROMPT spec`() {
        val grants = ContractAudit.leaseGrantsFor("reentrancy")
        assertEquals(
            listOf("solidity.parse_ast", "callgraph.build", "slither.reentrancy"),
            grants,
        )
    }

    @Test
    fun `all 8 vulnerability classes have non-empty grants`() {
        val classes = listOf(
            "reentrancy", "integer_overflow", "unchecked_external_call",
            "oracle_manipulation", "access_control", "signature_replay",
            "frontrunnable", "tx_origin",
        )
        for (c in classes) {
            val grants = ContractAudit.leaseGrantsFor(c)
            assert(grants.isNotEmpty()) { "no grants for $c" }
            assert("solidity.parse_ast" in grants) { "$c missing solidity.parse_ast" }
        }
    }
}
