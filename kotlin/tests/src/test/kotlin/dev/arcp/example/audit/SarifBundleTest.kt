package dev.arcp.example.audit

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class SarifBundleTest {

    @Test
    fun `SARIF 2_1_0 bundle has one result for one triaged finding`() {
        val ast = SolidityAstParser.parse(SAMPLES.reentrantSource, "0.7.6")
        val raw = RawFinding(
            id = "reentrancy-reentrancy-eth-14",
            vulnerabilityClass = "reentrancy",
            analyzer = "slither",
            title = "reentrancy-eth",
            description = "External call before state update",
            severity = Severity.CRITICAL,
            location = SourceLocation(file = "Reentrant.sol", line = 14, snippet = "msg.sender.call..."),
        )
        val triaged = listOf(raw.applyVerdict(TriageVerdict(Verdict.TRUE_POSITIVE, "withdraw lacks nonReentrant")))
        val sarif = SarifBundle.from(triaged, ast)

        val json = Json.parseToJsonElement(sarif.toJson()).jsonObject
        assertEquals("2.1.0", json["version"]?.jsonPrimitive?.content)

        val runs = json["runs"]!!.jsonArray
        assertEquals(1, runs.size)
        val run = runs[0].jsonObject
        val results = run["results"]!!.jsonArray
        assertEquals(1, results.size)

        val result = results[0].jsonObject
        assertEquals("error", result["level"]!!.jsonPrimitive.content)
        assertEquals(
            "reentrancy.reentrancy-eth",
            result["ruleId"]!!.jsonPrimitive.content,
        )

        // location.physicalLocation.region.startLine
        val locs = result["locations"]!!.jsonArray
        val region = locs[0].jsonObject["physicalLocation"]!!.jsonObject["region"]!!.jsonObject
        assertEquals(14, region["startLine"]!!.jsonPrimitive.content.toInt())

        // driver.name surfaces ARCP
        val driverName = run["tool"]!!.jsonObject["driver"]!!.jsonObject["name"]!!.jsonPrimitive.content
        assertTrue(driverName.contains("arcp"), "expected driver name to contain 'arcp'")
    }
}
