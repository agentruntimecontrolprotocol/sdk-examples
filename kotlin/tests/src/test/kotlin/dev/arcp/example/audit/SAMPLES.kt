package dev.arcp.example.audit

import java.nio.file.Path

object SAMPLES {
    private fun read(name: String): String {
        // Tests are invoked from the project root; samples sit at <root>/samples
        val candidates = listOf(
            Path.of("samples", name),
            Path.of("..", "samples", name),
        )
        return candidates.first { it.toFile().exists() }
            .toFile()
            .readText()
    }
    val reentrantSource: String by lazy { read("Reentrant.sol") }
    val safeSource: String by lazy { read("Vault-safe.sol") }
}
