package dev.arcp.example.audit

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * SARIF 2.1.0 bundle — minimal but spec-compliant: one `Run` per audit,
 * one `Result` per triaged finding. Severity maps to SARIF `level`:
 *   CRITICAL/HIGH → error, MEDIUM → warning, LOW/INFO → note.
 */
data class SarifBundle(val triaged: List<TriagedFinding>, val src: ParsedSource) {
    fun toJsonBytes(): ByteArray = toJson().toByteArray(Charsets.UTF_8)

    fun toJson(): String {
        val json = buildJsonObject {
            put("version", "2.1.0")
            put("\$schema", "https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json")
            put("runs", buildJsonArray { add(runObject()) })
        }
        return Json { prettyPrint = true }.encodeToString(JsonObject.serializer(), json)
    }

    private fun runObject(): JsonObject = buildJsonObject {
        put("tool", buildJsonObject {
            put("driver", buildJsonObject {
                put("name", "arcp-contract-audit")
                put("informationUri", "https://agentruntimecontrolprotocol.io")
                put("version", "0.1.0")
                put("rules", buildJsonArray {
                    triaged.map { it.raw.vulnerabilityClass to it.raw.title }
                        .distinct()
                        .forEach { (cls, title) ->
                            add(buildJsonObject {
                                put("id", "$cls.$title")
                                put("name", cls)
                                put("shortDescription", buildJsonObject { put("text", title) })
                                put("fullDescription", buildJsonObject {
                                    put("text", "ARCP vulnerability check: $cls ($title)")
                                })
                            })
                        }
                })
            })
        })
        put("results", buildJsonArray { triaged.forEach { add(resultObject(it)) } })
    }

    private fun resultObject(t: TriagedFinding): JsonObject = buildJsonObject {
        put("ruleId", "${t.raw.vulnerabilityClass}.${t.raw.title}")
        put("level", JsonPrimitive(levelFor(t.severity)))
        put("message", buildJsonObject {
            put("text", buildString {
                append(t.raw.description)
                if (t.reasoning.isNotBlank()) {
                    append(" — Triage: ")
                    append(t.reasoning)
                }
                if (t.mitigation.isNotBlank()) {
                    append(" Mitigation: ")
                    append(t.mitigation)
                }
            })
        })
        put("locations", buildJsonArray {
            add(buildJsonObject {
                put("physicalLocation", buildJsonObject {
                    put("artifactLocation", buildJsonObject {
                        put("uri", t.raw.location.file)
                    })
                    put("region", buildJsonObject {
                        put("startLine", t.raw.location.line)
                        if (t.raw.location.snippet.isNotBlank()) {
                            put("snippet", buildJsonObject { put("text", t.raw.location.snippet) })
                        }
                    })
                })
            })
        })
        put("properties", buildJsonObject {
            put("verdict", t.verdict.name)
            put("severity", t.severity.name)
            put("vulnerabilityClass", t.raw.vulnerabilityClass)
            put("analyzer", t.raw.analyzer)
        })
    }

    private fun levelFor(s: Severity): String = when (s) {
        Severity.CRITICAL, Severity.HIGH -> "error"
        Severity.MEDIUM -> "warning"
        Severity.LOW, Severity.INFO -> "note"
    }

    companion object {
        fun from(triaged: List<TriagedFinding>, src: ParsedSource): SarifBundle =
            SarifBundle(triaged, src)
    }
}

