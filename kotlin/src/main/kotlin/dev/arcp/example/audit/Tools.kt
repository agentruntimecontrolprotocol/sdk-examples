package dev.arcp.example.audit

import dev.arcp.example.stubs.ToolRegistry

/**
 * Register every in-process JVM tool the PROMPT enumerates plus per-detector
 * analyzer-pool proxies. Call once at runtime boot.
 */
object Tools {
    fun registerAll(pool: AnalyzerPool) {
        ToolRegistry.register<ParsedSource>("solidity.parse_ast") { args ->
            val astId = args["astId"] as? String
            if (!astId.isNullOrBlank()) {
                SolidityAstParser.lookup(astId)
                    ?: error("solidity.parse_ast: unknown astId='$astId' (parent must parse first)")
            } else {
                val source = (args["source"] as? String).orEmpty()
                require(source.isNotEmpty()) { "solidity.parse_ast: 'source' required when 'astId' absent" }
                val compiler = (args["compiler"] as? String) ?: "0.8.20"
                SolidityAstParser.parse(source, compiler)
            }
        }
        ToolRegistry.register<EvmDisassembly>("evm.disassemble") { args ->
            val bc = (args["bytecode"] as? String).orEmpty()
            EvmDisassembler.disassemble(bc)
        }
        ToolRegistry.register<CallGraph>("callgraph.build") { args ->
            // `ast` can be either a ParsedSource handle (id-only) or the full
            // ParsedSource — we accept both since the PROMPT passes ast-id.
            val ast = args["ast"]
            val parsed = when (ast) {
                is ParsedSource -> ast
                is String -> SolidityAstParser.parse(args["source"] as? String ?: "", "0.8.20")
                else -> error("callgraph.build expects 'ast' = ParsedSource or astId")
            }
            CallGraphBuilder.build(parsed)
        }
        ToolRegistry.register<Severity>("severity.map") { args ->
            val det = args["detector"] as String
            SeverityMap.lookup(det)
        }

        // Analyzer-pool proxies — one per detector the children request.
        val proxies = listOf(
            "slither.reentrancy" to "reentrancy-eth",
            "slither.integer-overflow" to "integer-overflow",
            "slither.unchecked-external-call" to "unchecked-lowlevel",
            "slither.access-control" to "access-control",
            "slither.front-running" to "front-running",
            "slither.tx-origin" to "tx-origin",
            "slither.uninitialized-storage" to "uninitialized-storage",
            "mythril.simple" to "mythril-simple",
        )
        for ((tool, _) in proxies) {
            ToolRegistry.register<AnalyzerResponse>(tool) { args ->
                val source = args["source"] as? String
                    ?: (args["ast"] as? ParsedSource)?.source
                    ?: error("analyzer tool '$tool' missing 'source'")
                pool.analyze(tool, source)
            }
        }
    }
}
