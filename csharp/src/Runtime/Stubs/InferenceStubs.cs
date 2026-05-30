// Minimal stand-ins for SDK helpers the PROMPT references but the published
// `Arcp` package does not yet expose. Each stub is replaceable when the
// underlying capability ships.
using System.Text.Json;
using DfirTriage.Runtime.Models;

namespace DfirTriage.Runtime.Stubs;

/// <summary>Result of a stubbed inference call.</summary>
/// <typeparam name="T">JSON-shaped result type.</typeparam>
public sealed record InferenceResult<T>(T Parsed, InferenceUsage Usage);

public sealed record InferenceUsage(int PromptTokens, int CompletionTokens, double Usd);

/// <summary>Stubbed inference helper. In a real runtime this would call the local
/// Ollama server (or any tier-fast model) and request JSON-mode output. For the
/// CI-friendly smoke test we synthesize deterministic structured output from
/// simple rule-based reasoning over the prompt.</summary>
// TODO: replace with real SDK API when published (`ctx.InferenceAsync(...)`).
public static class InferenceStub
{
    /// <summary>Score a single suspicious-candidate prompt. Returns a deterministic
    /// `ScoreResult` based on rule-of-thumb token matching so the smoke test is
    /// reproducible without an LLM.</summary>
    public static InferenceResult<ScoreResult> ScoreCandidate(string prompt)
    {
        // Bias toward higher suspicion when the prompt mentions classic IOCs.
        var p = prompt.ToLowerInvariant();
        double s = 0.30;
        if (p.Contains("powershell") || p.Contains("appdata\\..\\..\\")) s += 0.30;
        if (p.Contains("run") && p.Contains("updater")) s += 0.25;
        if (p.Contains("rtf") || p.Contains("winword")) s += 0.20;
        if (p.Contains("c2") || p.Contains("185.") || p.Contains("connect")) s += 0.30;
        if (p.Contains("rundll32") || p.Contains("regsvr32")) s += 0.10;
        s = Math.Clamp(s, 0.0, 1.0);
        return new InferenceResult<ScoreResult>(
            new ScoreResult
            {
                Suspicion = s,
                Reasoning = $"Heuristic score={s:0.00}; matched DFIR-style indicators in prompt.",
            },
            new InferenceUsage(PromptTokens: 250, CompletionTokens: 100, Usd: 0.00035));
    }

    /// <summary>Generate the narrative briefing once the timeline is merged. Produces a
    /// deterministic high-level summary keyed off the suspicious-event count.</summary>
    public static InferenceResult<BriefingResult> Brief(IReadOnlyList<TimelineEntry> timeline)
    {
        var brief = new BriefingResult
        {
            Title = "Synthetic Case 001 — Triage Brief",
            Narrative = timeline.Count == 0
                ? "No suspicious activity detected during triage."
                : "Sequence consistent with macro-borne initial access: user opens a malicious RTF via Word, "
                  + "WINWORD.EXE spawns PowerShell which downloads a payload, persistence is established via "
                  + "a Run-key (\\\\Software\\\\Microsoft\\\\Windows\\\\CurrentVersion\\\\Run\\\\Updater), and "
                  + "the host reaches out to a suspected C2 endpoint.",
            RecommendedActions =
            {
                "Isolate host from network",
                "Collect memory image for malware triage",
                "Block C2 indicators on perimeter",
                "Rotate credentials used on host within 24h",
            },
        };
        return new InferenceResult<BriefingResult>(
            brief,
            new InferenceUsage(PromptTokens: 1200, CompletionTokens: 400, Usd: 0.0018));
    }
}

/// <summary>Stub for the SDK-level child-delegation-with-result helper. The published
/// SDK exposes `ctx.DelegateAsync(childJobId, agent, input, ct)` which only emits the
/// `delegate` event — it does not (yet) return the child's terminal result. This stub
/// runs the child agent in-process so the parent can await its `ClassFindings`.</summary>
// TODO: replace with real SDK API when published (a `DelegateAsync<TOut>(...)` overload).
public static class DelegationStub
{
    private static readonly Dictionary<string, Func<ClassInput, CancellationToken, Task<ClassFindings>>> _agents = new();

    public static void Register(string agentName, Func<ClassInput, CancellationToken, Task<ClassFindings>> impl) =>
        _agents[agentName] = impl;

    public static async Task<ClassFindings> DelegateAsync(string agentName, ClassInput input, CancellationToken ct)
    {
        if (!_agents.TryGetValue(agentName, out var impl))
            throw new InvalidOperationException($"No in-process delegation target registered for '{agentName}'");
        return await impl(input, ct).ConfigureAwait(false);
    }
}
