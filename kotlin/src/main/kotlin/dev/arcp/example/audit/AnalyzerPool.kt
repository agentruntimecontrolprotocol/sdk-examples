package dev.arcp.example.audit

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import java.net.URI
import java.net.http.HttpClient
import java.net.http.HttpRequest
import java.net.http.HttpResponse
import java.time.Duration
import java.util.concurrent.ConcurrentHashMap

/**
 * Talks to the analyzer-pool sidecar (Slither + Mythril, Python container).
 * Cache by (tool, sourceSha) — server caches too, this is the belt-and-braces
 * layer for the local in-process tool table.
 *
 * For tests, see [InMemoryAnalyzerPool] which fulfils the same interface
 * without docker.
 */
interface AnalyzerPool {
    suspend fun analyze(tool: String, source: String, opts: Map<String, String> = emptyMap()): AnalyzerResponse
}

class HttpAnalyzerPool(
    private val baseUrl: String = System.getenv("ANALYZER_POOL_URL") ?: "http://analyzer-pool:9300",
    private val timeout: Duration = Duration.ofSeconds(60),
) : AnalyzerPool {
    private val http: HttpClient = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).build()
    private val json = Json { ignoreUnknownKeys = true }
    private val cache = ConcurrentHashMap<String, AnalyzerResponse>()

    override suspend fun analyze(tool: String, source: String, opts: Map<String, String>): AnalyzerResponse {
        val sha = dev.arcp.example.stubs.sha256Hex(source.toByteArray())
        val cacheKey = "$tool|$sha|${opts.entries.sortedBy { it.key }.joinToString { "${it.key}=${it.value}" }}"
        cache[cacheKey]?.let { return it }

        val body: JsonObject = buildJsonObject {
            put("tool", tool)
            put("source", source)
            put("sha256", sha)
            put("opts", buildJsonObject { opts.forEach { (k, v) -> put(k, v) } })
        }
        val req = HttpRequest.newBuilder(URI.create("$baseUrl/analyze"))
            .timeout(timeout)
            .header("content-type", "application/json")
            .POST(HttpRequest.BodyPublishers.ofString(json.encodeToString(JsonObject.serializer(), body)))
            .build()
        val resp = http.send(req, HttpResponse.BodyHandlers.ofString())
        check(resp.statusCode() == 200) { "analyzer-pool returned ${resp.statusCode()}: ${resp.body()}" }
        val parsed = json.decodeFromString(AnalyzerResponse.serializer(), resp.body())
        cache[cacheKey] = parsed
        return parsed
    }
}

/** Test/Smoke-test fixture. Returns fixed hits keyed by (tool, source-shape). */
class InMemoryAnalyzerPool(
    private val fixtures: MutableMap<String, AnalyzerResponse> = mutableMapOf(),
) : AnalyzerPool {
    fun setFixture(tool: String, response: AnalyzerResponse) {
        fixtures[tool] = response
    }
    override suspend fun analyze(tool: String, source: String, opts: Map<String, String>): AnalyzerResponse =
        fixtures[tool] ?: AnalyzerResponse(emptyList())
}
