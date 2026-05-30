// Models for the DFIR triage demo.
//
// These shape the parent agent's input (`CaseInput`), per-class child
// inputs (`ClassInput`), per-class outputs (`ClassFindings`), and the
// final merged report (`CaseReport`).
using System.Text.Json.Serialization;

namespace DfirTriage.Runtime.Models;

public sealed record CaseInput(
    string CaseDir,
    string? CaseHint
);

public sealed record CaseReport(
    string CaseId,
    int SuspiciousEvents,
    int IocCount,
    string TimelineUri,
    string BriefUri
);

public sealed record ClassInput(
    string CaseId,
    string ClassName,
    IReadOnlyList<string> Paths,
    string? Hints
);

public sealed record ClassFindings(
    string ClassName,
    int RecordsParsed,
    IReadOnlyList<TimelineEntry> Entries
);

public sealed record TimelineEntry(
    DateTimeOffset Timestamp,
    string ClassName,
    string Source,
    string Summary,
    double Suspicion,
    string? Reasoning = null,
    string? Indicator = null
);

public sealed class CaseManifest
{
    public string CaseId { get; init; } = string.Empty;

    public string Root { get; init; } = string.Empty;

    public int TotalArtifacts { get; init; }

    public IReadOnlyList<ArtifactClass> Classes { get; init; } = Array.Empty<ArtifactClass>();

    /// <summary>The seven artifact classes we expect to find under a synthetic case directory.</summary>
    public static readonly string[] ExpectedClasses =
    {
        "Registry", "MFT", "Evtx", "Prefetch", "BrowserHistory", "AmCache", "ShimCache",
    };

    /// <summary>Walk <paramref name="caseDir"/> and build a manifest of artifact classes present.
    /// Returns an empty manifest if the directory does not exist.</summary>
    public static CaseManifest Build(string caseDir)
    {
        var classes = new List<ArtifactClass>();
        if (!Directory.Exists(caseDir))
        {
            return new CaseManifest { CaseId = Path.GetFileName(caseDir), Root = caseDir };
        }

        foreach (var cls in ExpectedClasses)
        {
            var dir = Path.Combine(caseDir, cls);
            if (!Directory.Exists(dir)) continue;
            var files = Directory.EnumerateFiles(dir, "*", SearchOption.AllDirectories)
                                 .Where(f => !Path.GetFileName(f).StartsWith('.'))
                                 .ToArray();
            if (files.Length == 0) continue;
            classes.Add(new ArtifactClass(cls, files, Hints: null));
        }

        return new CaseManifest
        {
            CaseId = Path.GetFileName(caseDir.TrimEnd(Path.DirectorySeparatorChar)),
            Root = caseDir,
            TotalArtifacts = classes.Sum(c => c.Paths.Count),
            Classes = classes,
        };
    }
}

public sealed record ArtifactClass(string Name, IReadOnlyList<string> Paths, string? Hints);

/// <summary>Stand-in for the structured score returned by the local model.</summary>
public sealed class ScoreResult
{
    [JsonPropertyName("suspicion")] public double Suspicion { get; set; }

    [JsonPropertyName("reasoning")] public string Reasoning { get; set; } = string.Empty;
}

/// <summary>Stand-in for the structured briefing returned by the model at synthesis time.</summary>
public sealed class BriefingResult
{
    [JsonPropertyName("title")] public string Title { get; set; } = "DFIR Triage Brief";

    [JsonPropertyName("narrative")] public string Narrative { get; set; } = string.Empty;

    [JsonPropertyName("recommended_actions")] public List<string> RecommendedActions { get; set; } = new();
}
