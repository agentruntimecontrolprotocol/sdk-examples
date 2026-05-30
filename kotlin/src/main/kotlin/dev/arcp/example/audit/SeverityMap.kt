package dev.arcp.example.audit

/**
 * Lookup of analyzer-finding identifiers → OWASP-SC severity.
 *
 * Source: OWASP Smart Contract Top 10 (2023) + Slither's documented
 * detector severities (https://github.com/crytic/slither#detectors).
 */
object SeverityMap {
    private val table: Map<String, Severity> = mapOf(
        // Reentrancy
        "reentrancy-eth" to Severity.CRITICAL,
        "reentrancy-no-eth" to Severity.HIGH,
        "reentrancy-benign" to Severity.MEDIUM,
        // Integer overflow (pre-0.8)
        "integer-overflow" to Severity.HIGH,
        "integer-underflow" to Severity.HIGH,
        // Unchecked external call
        "unchecked-lowlevel" to Severity.HIGH,
        "unchecked-send" to Severity.HIGH,
        "unchecked-external-call" to Severity.HIGH,
        // Oracle
        "uninitialized-storage" to Severity.HIGH,
        "oracle-manipulation" to Severity.HIGH,
        // Access control
        "suicidal" to Severity.CRITICAL,
        "arbitrary-send" to Severity.HIGH,
        "access-control" to Severity.HIGH,
        // Signature replay
        "signature-replay" to Severity.HIGH,
        // Front-running
        "front-running" to Severity.MEDIUM,
        // tx.origin
        "tx-origin" to Severity.MEDIUM,
    )

    fun lookup(detector: String): Severity =
        table[detector] ?: Severity.LOW
}
