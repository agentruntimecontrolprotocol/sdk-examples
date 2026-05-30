package dev.arcp.example.audit

import kotlinx.serialization.Serializable
import java.util.concurrent.ConcurrentHashMap

/**
 * Minimal lexical Solidity "AST". We deliberately don't ship a full parser
 * (no `solidity-parser-jvm` on Maven Central). The PROMPT's analyzers only
 * need:
 *   - contract names
 *   - function signatures with line numbers
 *   - which functions make external calls (`.call`, `.transfer`, `.send`)
 *   - which functions write state after an external call (reentrancy hint)
 *
 * Everything else is the analyzer-pool container's responsibility.
 */
@Serializable
data class ParsedSource(
    val astId: String,
    val source: String,
    val contracts: List<ContractNode>,
    val compilerVersion: String,
) {
    val functions: List<FunctionNode> get() = contracts.flatMap { it.functions }

    fun sliceAround(loc: SourceLocation, contextLines: Int): String {
        val lines = source.lines()
        val start = (loc.line - contextLines).coerceAtLeast(1)
        val end = (loc.line + contextLines).coerceAtMost(lines.size)
        return (start..end).joinToString("\n") { i -> "%4d  %s".format(i, lines[i - 1]) }
    }
}

@Serializable
data class ContractNode(
    val name: String,
    val line: Int,
    val isContract: Boolean,
    val functions: List<FunctionNode>,
)

@Serializable
data class FunctionNode(
    val name: String,
    val visibility: String,
    val modifiers: List<String>,
    val line: Int,
    val endLine: Int,
    val body: String,
    val hasExternalCall: Boolean,
    val externalCallLine: Int,
    val writesStateAfterCall: Boolean,
    val usesTxOrigin: Boolean,
    val usesBlockTimestamp: Boolean,
)

object SolidityAstParser {
    private val cache = ConcurrentHashMap<String, ParsedSource>()

    fun parse(source: String, compilerVersion: String): ParsedSource {
        val sha = dev.arcp.example.stubs.sha256Hex(source.toByteArray())
        cache[sha]?.let { return it }
        val parsed = doParse(sha, source, compilerVersion)
        cache[sha] = parsed
        return parsed
    }

    fun lookup(astId: String): ParsedSource? = cache[astId]

    private val contractRe = Regex("""^\s*(contract|library|interface)\s+(\w+)""")
    private val functionRe = Regex(
        """^\s*function\s+(\w+)\s*\([^)]*\)\s*((?:\w+\s+)*?)(?:returns\s*\([^)]*\)\s*)?\{?\s*$"""
    )
    private val externalCallRe = Regex("""\.(call|send|transfer|delegatecall|staticcall)\s*[\({]""")
    private val txOriginRe = Regex("""\btx\.origin\b""")
    private val timestampRe = Regex("""\b(block\.timestamp|now)\b""")
    private val visibilityRe = Regex("""\b(public|private|internal|external)\b""")

    private fun doParse(sha: String, source: String, compilerVersion: String): ParsedSource {
        val lines = source.lines()
        val contracts = mutableListOf<ContractNode>()

        var i = 0
        while (i < lines.size) {
            val cm = contractRe.find(lines[i])
            if (cm == null) { i++; continue }
            val (kind, cname) = cm.destructured
            val cline = i + 1

            // Find matching closing brace
            var depth = 0
            var start = i
            var end = i
            var seenOpen = false
            for (j in i until lines.size) {
                val l = lines[j]
                for (ch in l) {
                    if (ch == '{') { depth++; seenOpen = true }
                    if (ch == '}') depth--
                }
                if (seenOpen && depth == 0) { end = j; break }
            }
            if (!seenOpen) end = lines.lastIndex

            val functions = parseFunctions(lines, start + 1, end)
            contracts.add(
                ContractNode(
                    name = cname,
                    line = cline,
                    isContract = kind == "contract",
                    functions = functions,
                ),
            )
            i = end + 1
        }

        return ParsedSource(
            astId = sha,
            source = source,
            contracts = contracts,
            compilerVersion = compilerVersion,
        )
    }

    private fun parseFunctions(lines: List<String>, startInclusive: Int, endInclusive: Int): List<FunctionNode> {
        val out = mutableListOf<FunctionNode>()
        var i = startInclusive
        while (i <= endInclusive) {
            val fm = functionRe.find(lines[i])
            if (fm == null) { i++; continue }
            val name = fm.groupValues[1]
            val tail = fm.groupValues[2]
            val visibility = visibilityRe.find(tail)?.value ?: "internal"
            val modifiers = tail
                .split(Regex("""\s+"""))
                .filter { it.isNotBlank() && it !in setOf("public", "private", "internal", "external", "view", "pure", "payable", "virtual", "override") }

            var depth = 0
            var seenOpen = false
            var end = i
            val bodyLines = mutableListOf<String>()
            for (j in i..endInclusive) {
                val l = lines[j]
                bodyLines.add(l)
                for (ch in l) {
                    if (ch == '{') { depth++; seenOpen = true }
                    if (ch == '}') depth--
                }
                if (seenOpen && depth == 0) { end = j; break }
            }
            val body = bodyLines.joinToString("\n")

            val extMatch = externalCallRe.find(body)
            val hasExt = extMatch != null
            val extLine = if (hasExt) {
                val charOffset = extMatch!!.range.first
                val offsetLine = body.substring(0, charOffset).count { it == '\n' }
                i + offsetLine + 1
            } else 0

            val writesAfter = if (hasExt) {
                val tail2 = body.substring(extMatch!!.range.last)
                Regex("""\b\w+\s*=\s*[^;]+;""").containsMatchIn(tail2) ||
                        Regex("""\b\w+\s*\[[^]]*\]\s*=""").containsMatchIn(tail2) ||
                        Regex("""\b\w+\s*\[[^]]*\]\s*-=""").containsMatchIn(tail2)
            } else false

            out.add(
                FunctionNode(
                    name = name,
                    visibility = visibility,
                    modifiers = modifiers,
                    line = i + 1,
                    endLine = end + 1,
                    body = body,
                    hasExternalCall = hasExt,
                    externalCallLine = extLine,
                    writesStateAfterCall = writesAfter,
                    usesTxOrigin = txOriginRe.containsMatchIn(body),
                    usesBlockTimestamp = timestampRe.containsMatchIn(body),
                ),
            )
            i = end + 1
        }
        return out
    }
}
