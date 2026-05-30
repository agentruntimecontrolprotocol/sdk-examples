// TODO: replace with real SDK API when published
//
// Thin local mirror of the high-level agent surface the PROMPT references
// (`@ArcpAgent`, `JobContext`, `LeaseRequest`, `RawFinding`, …). The real
// ARCP Kotlin SDK at `dev.arcp:arcp` currently exposes only wire-protocol
// types (envelope/messages/runtime). When the agent-author surface lands
// upstream, swap the imports in `com/example/arcp/**` to point at it.
package dev.arcp.example.stubs

import dev.arcp.example.audit.RawFinding
import dev.arcp.example.audit.Severity
import dev.arcp.example.audit.TriagedFinding
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.consumeAsFlow
import kotlinx.serialization.json.JsonObject
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.atomic.AtomicLong
import kotlin.reflect.KClass

@Target(AnnotationTarget.CLASS)
@Retention(AnnotationRetention.RUNTIME)
annotation class ArcpAgent(val name: String)

/** Marker for anything that can stream over the job's event bus. */
interface JobEvent
data class Status(val phase: String) : JobEvent
data class Progress(val current: Int, val total: Int, val units: String) : JobEvent
data class Metric(val name: String, val value: Double, val unit: String) : JobEvent
data class Thought(val text: String) : JobEvent
data class ArtifactRef(val uri: String, val contentType: String) : JobEvent

/** Lease request the PROMPT specifies for parent/child grants. */
data class LeaseRequest(
    val toolCall: List<String> = emptyList(),
    val modelUse: List<String> = emptyList(),
    val costBudget: List<String> = emptyList(),
    val agentDelegate: List<String> = emptyList(),
    val fsRead: List<String> = emptyList(),
    val fsWrite: List<String> = emptyList(),
)

data class InferenceOptions(
    val model: String,
    val maxTokens: Int = 256,
    val responseFormat: ResponseFormat? = null,
)

sealed interface ResponseFormat {
    data class Json<T : Any>(val klass: KClass<T>) : ResponseFormat
    companion object {
        inline fun <reified T : Any> json(): Json<T> = Json(T::class)
    }
}

data class Usage(val usd: Double, val tokensIn: Int = 0, val tokensOut: Int = 0)
data class InferenceResult<T>(val parsed: T, val usage: Usage, val raw: String)

data class ArtifactHandle(val uri: String, val sha256: String, val sizeBytes: Long)

/**
 * In-process tool dispatch table. Tests register stubs here; the real runtime
 * would route `ctx.toolCall(name, args)` over the wire to a registered tool.
 */
object ToolRegistry {
    private val tools = mutableMapOf<String, suspend (Map<String, Any?>) -> Any?>()
    fun <T : Any> register(name: String, handler: suspend (Map<String, Any?>) -> T) {
        tools[name] = handler
    }
    fun clear() = tools.clear()
    suspend fun call(name: String, args: Map<String, Any?>): Any? {
        val h = tools[name] ?: error("tool '$name' not registered")
        return h(args)
    }
}

/** Agent dispatch table — same idea, for `ctx.delegate(...)`. */
object AgentRegistry {
    private val agents = mutableMapOf<String, suspend (JobContext, Any) -> Any>()
    @Suppress("UNCHECKED_CAST")
    fun <I : Any, O : Any> register(name: String, handler: suspend (JobContext, I) -> O) {
        agents[name] = handler as suspend (JobContext, Any) -> Any
    }
    fun clear() = agents.clear()
    internal suspend fun invokeInternal(name: String, ctx: JobContext, input: Any): Any {
        val h = agents[name] ?: error("agent '$name' not registered")
        return h(ctx, input)
    }

    /** Public re-entry for client code that wants to run an agent in-process. */
    @Suppress("UNCHECKED_CAST")
    suspend fun <I : Any, O : Any> run(name: String, ctx: JobContext, input: I): O =
        invokeInternal(name, ctx, input) as O
}

class ChildJob<O>(
    private val events: Channel<JobEvent>,
    private val resultDeferred: Deferred<O>,
) {
    fun eventsAsFlow(): Flow<JobEvent> = events.consumeAsFlow()
    suspend fun awaitResult(): O = resultDeferred.await()
}

/**
 * Per-job context. Carries the event bus, an inference shim, a tool dispatcher,
 * and `delegate` for spawning child agents.
 *
 * The default constructor wires a no-op inference function; tests/clients can
 * supply a custom one.
 */
class JobContext(
    val jobId: String = "job-${System.nanoTime()}",
    val parentScope: CoroutineScope,
    private val inferenceFn: suspend (String, InferenceOptions) -> InferenceResult<JsonObject> = { _, _ ->
        InferenceResult(parsed = JsonObject(emptyMap()), usage = Usage(0.0), raw = "")
    },
    private val artifactSink: suspend (ByteArray, String) -> ArtifactHandle = { bytes, ct ->
        val sha = sha256Hex(bytes)
        ArtifactHandle("arcp://artifact/$sha", sha, bytes.size.toLong())
    },
) {
    val events: Channel<JobEvent> = Channel(Channel.UNLIMITED)
    private val emittedSink = ConcurrentLinkedQueue<JobEvent>()

    suspend fun emit(e: JobEvent) {
        emittedSink.add(e)
        events.trySend(e)
    }

    fun emitted(): List<JobEvent> = emittedSink.toList()

    @Suppress("UNCHECKED_CAST")
    suspend fun <T> toolCall(name: String, args: Map<String, Any?>): T =
        ToolRegistry.call(name, args) as T

    suspend fun upload(bytes: ByteArray, contentType: String): ArtifactHandle =
        artifactSink(bytes, contentType)

    @Suppress("UNCHECKED_CAST")
    suspend fun <T : Any> inference(prompt: String, opts: InferenceOptions): InferenceResult<T> =
        inferenceFn(prompt, opts) as InferenceResult<T>

    suspend fun <I : Any, O : Any> delegate(
        agent: String,
        input: I,
        leaseRequest: LeaseRequest,
    ): ChildJob<O> {
        val childEvents = Channel<JobEvent>(Channel.UNLIMITED)
        val childCtx = JobContext(
            jobId = "$jobId/${counter.incrementAndGet()}",
            parentScope = parentScope,
            inferenceFn = inferenceFn,
            artifactSink = artifactSink,
        )
        val deferred: Deferred<O> = parentScope.async(Dispatchers.Default) {
            try {
                @Suppress("UNCHECKED_CAST")
                val out = AgentRegistry.invokeInternal(agent, childCtx, input) as O
                // forward all events emitted by the child to the child's flow
                for (e in childCtx.emitted()) childEvents.trySend(e)
                out
            } finally {
                childEvents.close()
            }
        }
        return ChildJob(childEvents, deferred)
    }

    companion object {
        private val counter = AtomicLong(0)
    }
}

internal fun sha256Hex(b: ByteArray): String =
    java.security.MessageDigest.getInstance("SHA-256").digest(b)
        .joinToString("") { "%02x".format(it) }
