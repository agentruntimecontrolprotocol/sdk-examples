// Fast smoke test for the DFIR triage demo. Runs entirely in-process —
// no docker, no Ollama, no real Zimmerman binaries.
using DfirTriage.Runtime;
using DfirTriage.Runtime.Agents;
using DfirTriage.Runtime.Agents.Parsers;
using DfirTriage.Runtime.Models;
using DfirTriage.Runtime.Reporting;
using DfirTriage.Runtime.Stubs;
using Xunit;

namespace DfirTriage.SmokeTests;

public class DfirSmokeTests
{
    /// <summary>Walk upward from the test bin directory to find <c>samples/synthetic-case-001/</c>.</summary>
    private static string LocateSampleCase()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null)
        {
            var candidate = Path.Combine(dir.FullName, "samples", "synthetic-case-001");
            if (Directory.Exists(candidate)) return candidate;
            dir = dir.Parent;
        }

        throw new DirectoryNotFoundException("synthetic-case-001 not found from " + AppContext.BaseDirectory);
    }

    [Fact]
    public void CaseManifest_FindsAllSevenArtifactClasses()
    {
        var caseDir = LocateSampleCase();
        var manifest = CaseManifest.Build(caseDir);

        Assert.Equal(7, manifest.Classes.Count);
        var names = manifest.Classes.Select(c => c.Name).OrderBy(n => n).ToArray();
        Assert.Equal(
            new[] { "AmCache", "BrowserHistory", "Evtx", "MFT", "Prefetch", "Registry", "ShimCache" },
            names);
        Assert.True(manifest.TotalArtifacts >= 7);
    }

    [Fact]
    public async Task TimelineMerge_OrdersSuspiciousChainCorrectly()
    {
        var caseDir = LocateSampleCase();
        var manifest = CaseManifest.Build(caseDir);

        var perClass = new List<ClassFindings>();
        foreach (var cls in manifest.Classes)
        {
            var input = new ClassInput("synthetic-case-001", cls.Name, cls.Paths, Hints: null);
            var findings = cls.Name switch
            {
                "Registry" => await DfirParseRegistry.RunInProcessAsync(input, threshold: 0.50, CancellationToken.None),
                "MFT" => await DfirParseMft.RunInProcessAsync(input, threshold: 0.50, CancellationToken.None),
                "Evtx" => await DfirParseEvtx.RunInProcessAsync(input, threshold: 0.50, CancellationToken.None),
                "Prefetch" => await DfirParsePrefetch.RunInProcessAsync(input, threshold: 0.50, CancellationToken.None),
                "BrowserHistory" => await DfirParseBrowserHistory.RunInProcessAsync(input, threshold: 0.50, CancellationToken.None),
                "AmCache" => await DfirParseAmCache.RunInProcessAsync(input, threshold: 0.50, CancellationToken.None),
                "ShimCache" => await DfirParseShimCache.RunInProcessAsync(input, threshold: 0.50, CancellationToken.None),
                _ => throw new InvalidOperationException(cls.Name),
            };
            perClass.Add(findings);
        }

        var merged = Timeline.Merge(perClass);

        Assert.NotEmpty(merged.Suspicious);

        // The suspicious chain must be in chronological order.
        var sorted = merged.Suspicious.OrderBy(e => e.Timestamp).ToList();
        Assert.Equal(merged.Suspicious.Select(e => e.Timestamp), sorted.Select(e => e.Timestamp));

        // The Run-key persistence and the C2 connect must both be flagged.
        Assert.Contains(merged.Suspicious, e =>
            e.ClassName == "registry"
            && e.Source.Contains("Run", StringComparison.OrdinalIgnoreCase)
            && e.Summary.Contains("Updater", StringComparison.OrdinalIgnoreCase));

        Assert.Contains(merged.Suspicious, e =>
            e.ClassName == "evtx"
            && (e.Summary.Contains("C2", StringComparison.OrdinalIgnoreCase)
                || e.Summary.Contains("185.", StringComparison.Ordinal)));
    }

    [Fact]
    public async Task ParentAgent_RendersTimelineJsonPdfAndStixWithNonZeroBytes()
    {
        var caseDir = LocateSampleCase();
        var tempReports = Path.Combine(Path.GetTempPath(), "dfir-smoke-" + Guid.NewGuid().ToString("N"));
        Environment.SetEnvironmentVariable("REPORTS_DIR", tempReports);

        // Register the in-process parser agents on the delegation stub.
        var threshold = 0.50;
        DelegationStub.Register(DfirParseRegistry.AgentName, (ci, ct) => DfirParseRegistry.RunInProcessAsync(ci, threshold, ct));
        DelegationStub.Register(DfirParseMft.AgentName, (ci, ct) => DfirParseMft.RunInProcessAsync(ci, threshold, ct));
        DelegationStub.Register(DfirParseEvtx.AgentName, (ci, ct) => DfirParseEvtx.RunInProcessAsync(ci, threshold, ct));
        DelegationStub.Register(DfirParsePrefetch.AgentName, (ci, ct) => DfirParsePrefetch.RunInProcessAsync(ci, threshold, ct));
        DelegationStub.Register(DfirParseBrowserHistory.AgentName, (ci, ct) => DfirParseBrowserHistory.RunInProcessAsync(ci, threshold, ct));
        DelegationStub.Register(DfirParseAmCache.AgentName, (ci, ct) => DfirParseAmCache.RunInProcessAsync(ci, threshold, ct));
        DelegationStub.Register(DfirParseShimCache.AgentName, (ci, ct) => DfirParseShimCache.RunInProcessAsync(ci, threshold, ct));

        var report = await DfirTriageAgent.RunAsync(
            ctx: null,
            input: new CaseInput(CaseDir: caseDir, CaseHint: "synthetic"),
            ct: CancellationToken.None);

        var outDir = Path.Combine(tempReports, "synthetic-case-001");
        Assert.True(Directory.Exists(outDir), $"reports dir not created: {outDir}");

        var timelineFile = Path.Combine(outDir, "timeline.json");
        var pdfFile = Path.Combine(outDir, "brief.pdf");
        var stixFile = Path.Combine(outDir, "iocs.stix.json");

        Assert.True(new FileInfo(timelineFile).Length > 0, "timeline.json is empty");
        Assert.True(new FileInfo(pdfFile).Length > 0, "brief.pdf is empty");
        Assert.True(new FileInfo(stixFile).Length > 0, "iocs.stix.json is empty");

        Assert.True(report.SuspiciousEvents > 0, "expected at least one suspicious event in synthetic case");
        Assert.True(report.IocCount > 0, "expected at least one IOC emitted in STIX bundle");

        // Cleanup so we don't leak under /tmp.
        try { Directory.Delete(tempReports, recursive: true); } catch { /* best-effort */ }
    }
}
