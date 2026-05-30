// The parent agent: walks the case bundle, delegates per-class child jobs,
// merges results into a single timeline, asks the model for a briefing,
// writes outputs into /reports/<job_id>/.
//
// Compare with PROMPT.md §5 — this is the same shape, adapted to the real
// `Arcp` SDK API (`JobContext.StatusAsync`, `MetricAsync`, `DelegateAsync`,
// `ProgressAsync`, `ArtifactRefAsync`) plus a couple of stand-ins from
// `DfirTriage.Runtime.Stubs` for capabilities the published SDK does not
// yet expose.
using System.Text.Json;
using Arcp.Runtime;
using DfirTriage.Runtime.Agents.Parsers;
using DfirTriage.Runtime.Models;
using DfirTriage.Runtime.Reporting;
using DfirTriage.Runtime.Stubs;

namespace DfirTriage.Runtime.Agents;

public static class DfirTriageAgent
{
    public const string AgentName = "dfir.triage";

    /// <summary>Pure runtime — invoked from the SDK `RegisterAgent` callback.</summary>
    public static async Task<object?> InvokeAsync(JobContext ctx, CancellationToken ct)
    {
        var input = ctx.Input!.Value.Deserialize<CaseInput>(JsonOptions.Default)!;
        return await RunAsync(ctx, input, ct).ConfigureAwait(false);
    }

    /// <summary>Shared body usable from both the SDK callback path and direct in-process
    /// invocation (smoke tests, CLI verification).</summary>
    public static async Task<CaseReport> RunAsync(JobContext? ctx, CaseInput input, CancellationToken ct)
    {
        if (ctx is not null) await ctx.StatusAsync("enumerating", cancellationToken: ct).ConfigureAwait(false);

        var manifest = CaseManifest.Build(input.CaseDir);
        if (ctx is not null)
            await ctx.MetricAsync("artifacts.found", manifest.TotalArtifacts, "artifacts", cancellationToken: ct).ConfigureAwait(false);

        var caseId = manifest.CaseId;
        var perClass = new List<ClassFindings>();
        var i = 0;
        foreach (var cls in manifest.Classes)
        {
            if (ctx is not null) await ctx.StatusAsync($"parsing_{cls.Name.ToLowerInvariant()}", cancellationToken: ct).ConfigureAwait(false);

            var agentName = ClassNameToAgent(cls.Name);
            var classInput = new ClassInput(caseId, cls.Name, cls.Paths, cls.Hints);

            // Emit a `delegate` event for visibility, then call the child agent in-process.
            // The PROMPT envisions `await ctx.DelegateAsync(...).AwaitResultAsync(ct)`; we
            // stand in for the result-await leg with `DelegationStub` until that ships.
            if (ctx is not null)
            {
                var childJobId = Arcp.Core.Ids.JobId.New().Value;
                await ctx.DelegateAsync(childJobId, agentName, classInput, ct).ConfigureAwait(false);
            }

            var findings = await DelegationStub.DelegateAsync(agentName, classInput, ct).ConfigureAwait(false);
            perClass.Add(findings);

            if (ctx is not null)
                await ctx.ProgressAsync(++i, manifest.Classes.Count, "artifact_classes", cancellationToken: ct).ConfigureAwait(false);
            else
                i++;
        }

        if (ctx is not null) await ctx.StatusAsync("synthesizing", cancellationToken: ct).ConfigureAwait(false);

        var timeline = Timeline.Merge(perClass);
        var briefing = InferenceStub.Brief(timeline.Suspicious);
        if (ctx is not null) await ctx.MetricAsync("cost.inference", briefing.Usage.Usd, "USD", cancellationToken: ct).ConfigureAwait(false);

        var reportsDir = Path.Combine(DfirConfig.ReportsDir, caseId);
        Directory.CreateDirectory(reportsDir);

        var timelinePath = Path.Combine(reportsDir, "timeline.json");
        await File.WriteAllBytesAsync(timelinePath, SerializeTimeline(timeline), ct).ConfigureAwait(false);

        var pdfPath = Path.Combine(reportsDir, "brief.pdf");
        var pdfBytes = PdfRenderer.Render(briefing.Parsed, timeline);
        await File.WriteAllBytesAsync(pdfPath, pdfBytes, ct).ConfigureAwait(false);

        var stix = StixBundle.From(timeline);
        var stixPath = Path.Combine(reportsDir, "iocs.stix.json");
        await File.WriteAllBytesAsync(stixPath, stix.Serialize(), ct).ConfigureAwait(false);

        if (ctx is not null)
        {
            await ctx.ArtifactRefAsync($"file://{timelinePath}", "application/json", cancellationToken: ct).ConfigureAwait(false);
            await ctx.ArtifactRefAsync($"file://{pdfPath}", "application/pdf", cancellationToken: ct).ConfigureAwait(false);
            await ctx.ArtifactRefAsync($"file://{stixPath}", "application/x-mitre-stix", cancellationToken: ct).ConfigureAwait(false);
            await ctx.StatusAsync("complete", cancellationToken: ct).ConfigureAwait(false);
        }

        return new CaseReport(
            CaseId: caseId,
            SuspiciousEvents: timeline.Suspicious.Count,
            IocCount: stix.ObjectCount,
            TimelineUri: $"arcp-blob://reports/{caseId}/timeline.json",
            BriefUri: $"arcp-blob://reports/{caseId}/brief.pdf");
    }

    /// <summary>Map an artifact-class folder name (e.g. <c>BrowserHistory</c>) to the
    /// registered agent name (<c>dfir.parse_browser_history</c>). Avoids accidental drift
    /// between the two enumerations.</summary>
    public static string ClassNameToAgent(string className) => className switch
    {
        "Registry" => DfirParseRegistry.AgentName,
        "MFT" => DfirParseMft.AgentName,
        "Evtx" => DfirParseEvtx.AgentName,
        "Prefetch" => DfirParsePrefetch.AgentName,
        "BrowserHistory" => DfirParseBrowserHistory.AgentName,
        "AmCache" => DfirParseAmCache.AgentName,
        "ShimCache" => DfirParseShimCache.AgentName,
        _ => $"dfir.parse_{className.ToLowerInvariant()}",
    };

    public static byte[] SerializeTimeline(MergedTimeline timeline)
    {
        var json = JsonSerializer.Serialize(new
        {
            generated = DateTimeOffset.UtcNow,
            suspicious_count = timeline.Suspicious.Count,
            total_count = timeline.All.Count,
            entries = timeline.All,
            suspicious = timeline.Suspicious,
        }, JsonOptions.Default);
        return System.Text.Encoding.UTF8.GetBytes(json);
    }
}
