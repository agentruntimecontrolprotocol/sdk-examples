// Per-class child agents. Each follows the same shape per PROMPT §6:
//
//   1. Tool-call the per-class parser to fetch raw records.
//   2. Run a small set of heuristic candidates.
//   3. Ask the model to score each candidate.
//   4. Keep entries above the configured suspicion threshold.
//
// The body is shared across all seven classes through `ParserAgentCore`.
using System.Text.Json;
using Arcp.Core.Ids;
using Arcp.Runtime;
using DfirTriage.Runtime.Models;
using DfirTriage.Runtime.Stubs;
using DfirTriage.Runtime.Tools;
using DfirTriage.Runtime.Tools.Parsers;

namespace DfirTriage.Runtime.Agents.Parsers;

internal static class ParserAgentCore
{
    public static async Task<ClassFindings> RunAsync(
        JobContext? ctx,
        string className,
        IReadOnlyList<string> paths,
        Func<IReadOnlyList<string>, int> parseCount,
        Func<IEnumerable<TimelineEntry>> candidates,
        double suspicionThreshold,
        CancellationToken ct)
    {
        if (ctx is not null)
            await ctx.StatusAsync($"parsing_{className}", cancellationToken: ct).ConfigureAwait(false);

        var recordCount = parseCount(paths);
        if (ctx is not null)
            await ctx.MetricAsync($"class.{className}.records_parsed", recordCount, "records", cancellationToken: ct)
                     .ConfigureAwait(false);

        var rated = new List<TimelineEntry>();
        var callIndex = 0;
        foreach (var c in candidates())
        {
            var promptStub = $"class={className} source={c.Source} summary={c.Summary}";
            var score = InferenceStub.ScoreCandidate(promptStub);

            if (ctx is not null)
            {
                await ctx.MetricAsync("cost.inference", score.Usage.Usd, "USD", cancellationToken: ct).ConfigureAwait(false);
                await ctx.ThoughtAsync(score.Parsed.Reasoning, ct).ConfigureAwait(false);
            }

            if (score.Parsed.Suspicion >= suspicionThreshold)
            {
                rated.Add(c with { Suspicion = score.Parsed.Suspicion, Reasoning = score.Parsed.Reasoning });
                if (ctx is not null)
                    await ctx.MetricAsync("events.suspicious.count", 1, "events", cancellationToken: ct).ConfigureAwait(false);
            }

            callIndex++;
        }

        return new ClassFindings(className, recordCount, rated);
    }
}

/// <summary>Registry-class child agent. Heuristics select Run-key / AppInit / service entries.</summary>
public static class DfirParseRegistry
{
    public const string AgentName = "dfir.parse_registry";

    public static Task<ClassFindings> RunInProcessAsync(ClassInput input, double threshold, CancellationToken ct) =>
        ParserAgentCore.RunAsync(
            ctx: null,
            className: "registry",
            paths: input.Paths,
            parseCount: p => RegistryParser.Parse(p).Count,
            candidates: () => Heuristics.RegistryCandidates(RegistryParser.Parse(input.Paths)),
            suspicionThreshold: threshold,
            ct);

    public static async Task<object?> InvokeAsync(JobContext ctx, CancellationToken ct)
    {
        var input = ctx.Input!.Value.Deserialize<ClassInput>(JsonOptions.Default)!;
        return await ParserAgentCore.RunAsync(
            ctx, "registry", input.Paths,
            p => RegistryParser.Parse(p).Count,
            () => Heuristics.RegistryCandidates(RegistryParser.Parse(input.Paths)),
            DfirConfig.SuspicionThreshold, ct).ConfigureAwait(false);
    }
}

public static class DfirParseMft
{
    public const string AgentName = "dfir.parse_mft";

    public static Task<ClassFindings> RunInProcessAsync(ClassInput input, double threshold, CancellationToken ct) =>
        ParserAgentCore.RunAsync(null, "mft", input.Paths,
            p => MftParser.Parse(p).Count,
            () => Heuristics.MftCandidates(MftParser.Parse(input.Paths)),
            threshold, ct);

    public static async Task<object?> InvokeAsync(JobContext ctx, CancellationToken ct)
    {
        var input = ctx.Input!.Value.Deserialize<ClassInput>(JsonOptions.Default)!;
        return await ParserAgentCore.RunAsync(ctx, "mft", input.Paths,
            p => MftParser.Parse(p).Count,
            () => Heuristics.MftCandidates(MftParser.Parse(input.Paths)),
            DfirConfig.SuspicionThreshold, ct).ConfigureAwait(false);
    }
}

public static class DfirParseEvtx
{
    public const string AgentName = "dfir.parse_evtx";

    public static Task<ClassFindings> RunInProcessAsync(ClassInput input, double threshold, CancellationToken ct) =>
        ParserAgentCore.RunAsync(null, "evtx", input.Paths,
            p => EvtxParser.Parse(p).Count,
            () => Heuristics.EvtxCandidates(EvtxParser.Parse(input.Paths)),
            threshold, ct);

    public static async Task<object?> InvokeAsync(JobContext ctx, CancellationToken ct)
    {
        var input = ctx.Input!.Value.Deserialize<ClassInput>(JsonOptions.Default)!;
        return await ParserAgentCore.RunAsync(ctx, "evtx", input.Paths,
            p => EvtxParser.Parse(p).Count,
            () => Heuristics.EvtxCandidates(EvtxParser.Parse(input.Paths)),
            DfirConfig.SuspicionThreshold, ct).ConfigureAwait(false);
    }
}

public static class DfirParsePrefetch
{
    public const string AgentName = "dfir.parse_prefetch";

    public static Task<ClassFindings> RunInProcessAsync(ClassInput input, double threshold, CancellationToken ct) =>
        ParserAgentCore.RunAsync(null, "prefetch", input.Paths,
            p => PrefetchParser.Parse(p).Count,
            () => Heuristics.PrefetchCandidates(PrefetchParser.Parse(input.Paths)),
            threshold, ct);

    public static async Task<object?> InvokeAsync(JobContext ctx, CancellationToken ct)
    {
        var input = ctx.Input!.Value.Deserialize<ClassInput>(JsonOptions.Default)!;
        return await ParserAgentCore.RunAsync(ctx, "prefetch", input.Paths,
            p => PrefetchParser.Parse(p).Count,
            () => Heuristics.PrefetchCandidates(PrefetchParser.Parse(input.Paths)),
            DfirConfig.SuspicionThreshold, ct).ConfigureAwait(false);
    }
}

public static class DfirParseBrowserHistory
{
    public const string AgentName = "dfir.parse_browser_history";

    public static Task<ClassFindings> RunInProcessAsync(ClassInput input, double threshold, CancellationToken ct) =>
        ParserAgentCore.RunAsync(null, "browser", input.Paths,
            p => BrowserHistoryParser.Parse(p).Count,
            () => Heuristics.BrowserCandidates(BrowserHistoryParser.Parse(input.Paths)),
            threshold, ct);

    public static async Task<object?> InvokeAsync(JobContext ctx, CancellationToken ct)
    {
        var input = ctx.Input!.Value.Deserialize<ClassInput>(JsonOptions.Default)!;
        return await ParserAgentCore.RunAsync(ctx, "browser", input.Paths,
            p => BrowserHistoryParser.Parse(p).Count,
            () => Heuristics.BrowserCandidates(BrowserHistoryParser.Parse(input.Paths)),
            DfirConfig.SuspicionThreshold, ct).ConfigureAwait(false);
    }
}

public static class DfirParseAmCache
{
    public const string AgentName = "dfir.parse_amcache";

    public static Task<ClassFindings> RunInProcessAsync(ClassInput input, double threshold, CancellationToken ct) =>
        ParserAgentCore.RunAsync(null, "amcache", input.Paths,
            p => AmCacheParser.Parse(p).Count,
            () => Heuristics.AmCacheCandidates(AmCacheParser.Parse(input.Paths)),
            threshold, ct);

    public static async Task<object?> InvokeAsync(JobContext ctx, CancellationToken ct)
    {
        var input = ctx.Input!.Value.Deserialize<ClassInput>(JsonOptions.Default)!;
        return await ParserAgentCore.RunAsync(ctx, "amcache", input.Paths,
            p => AmCacheParser.Parse(p).Count,
            () => Heuristics.AmCacheCandidates(AmCacheParser.Parse(input.Paths)),
            DfirConfig.SuspicionThreshold, ct).ConfigureAwait(false);
    }
}

public static class DfirParseShimCache
{
    public const string AgentName = "dfir.parse_shimcache";

    public static Task<ClassFindings> RunInProcessAsync(ClassInput input, double threshold, CancellationToken ct) =>
        ParserAgentCore.RunAsync(null, "shimcache", input.Paths,
            p => ShimCacheParser.Parse(p).Count,
            () => Heuristics.ShimCacheCandidates(ShimCacheParser.Parse(input.Paths)),
            threshold, ct);

    public static async Task<object?> InvokeAsync(JobContext ctx, CancellationToken ct)
    {
        var input = ctx.Input!.Value.Deserialize<ClassInput>(JsonOptions.Default)!;
        return await ParserAgentCore.RunAsync(ctx, "shimcache", input.Paths,
            p => ShimCacheParser.Parse(p).Count,
            () => Heuristics.ShimCacheCandidates(ShimCacheParser.Parse(input.Paths)),
            DfirConfig.SuspicionThreshold, ct).ConfigureAwait(false);
    }
}
