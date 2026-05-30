package dev.arcp.example.audit

import kotlinx.serialization.Serializable
import org.jgrapht.graph.DefaultDirectedGraph
import org.jgrapht.graph.DefaultEdge

@Serializable
data class CallGraph(
    val id: String,
    val nodes: List<String>,
    val edges: List<Pair<String, String>>,
) {
    fun renderPng(): ByteArray {
        // Minimal 1x1 PNG placeholder; a real impl would invoke graphviz.
        // We keep it self-contained — no native deps in tests.
        return byteArrayOf(
            0x89.toByte(), 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A,
            0x00, 0x00, 0x00, 0x0D, 0x49, 0x48, 0x44, 0x52,
            0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01,
            0x08, 0x06, 0x00, 0x00, 0x00, 0x1F, 0x15, 0xC4.toByte(), 0x89.toByte(),
            0x00, 0x00, 0x00, 0x0D, 0x49, 0x44, 0x41, 0x54,
            0x78, 0x9C.toByte(), 0x63, 0x00, 0x01, 0x00, 0x00, 0x05,
            0x00, 0x01, 0x0D, 0x0A, 0x2D, 0xB4.toByte(), 0x00, 0x00,
            0x00, 0x00, 0x49, 0x45, 0x4E, 0x44, 0xAE.toByte(), 0x42, 0x60, 0x82.toByte(),
        )
    }
}

object CallGraphBuilder {
    fun build(ast: ParsedSource): CallGraph {
        val g = DefaultDirectedGraph<String, DefaultEdge>(DefaultEdge::class.java)
        for (c in ast.contracts) {
            for (f in c.functions) {
                val node = "${c.name}.${f.name}"
                g.addVertex(node)
            }
        }
        // edge inference: scan each function body for `<name>(...)` calls
        for (c in ast.contracts) {
            val names = c.functions.map { it.name }.toSet()
            for (f in c.functions) {
                val src = "${c.name}.${f.name}"
                val callRe = Regex("""\b(\w+)\s*\(""")
                for (m in callRe.findAll(f.body)) {
                    val callee = m.groupValues[1]
                    if (callee in names && callee != f.name) {
                        val tgt = "${c.name}.$callee"
                        if (g.containsVertex(tgt)) g.addEdge(src, tgt)
                    }
                }
            }
        }
        val nodes = g.vertexSet().toList()
        val edges = g.edgeSet().map { e -> g.getEdgeSource(e) to g.getEdgeTarget(e) }
        return CallGraph(id = ast.astId, nodes = nodes, edges = edges)
    }
}
