package dev.arcp.example.audit

import kotlinx.serialization.Serializable

/**
 * Stub `evm.disassemble`. The PROMPT lists this as a tool but the canonical
 * sample contracts are source-only. We provide the surface (an Op list) so
 * the registry resolves; bytecode-only audits would replace this with
 * `evm-bytecode-parser`.
 */
@Serializable
data class EvmDisassembly(val ops: List<Op>) {
    @Serializable
    data class Op(val pc: Int, val mnemonic: String, val arg: String? = null)
}

object EvmDisassembler {
    fun disassemble(@Suppress("UNUSED_PARAMETER") bytecode: String): EvmDisassembly = EvmDisassembly(emptyList())
}
