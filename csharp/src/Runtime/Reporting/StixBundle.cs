// Emits a minimal STIX 2.1 bundle from the merged timeline. Each suspicious
// entry becomes an `indicator` or `observed-data` object depending on shape.
// The output is human-inspectable JSON, not a full STIX-conformant document
// (no signatures, identity references, kill-chain phases).
using System.Text.Json;
using DfirTriage.Runtime.Models;

namespace DfirTriage.Runtime.Reporting;

public sealed class StixBundle
{
    public string Type { get; init; } = "bundle";

    public string Id { get; init; } = $"bundle--{Guid.NewGuid()}";

    public string SpecVersion { get; init; } = "2.1";

    public List<JsonElement> Objects { get; init; } = new();

    public int ObjectCount => Objects.Count;

    public static StixBundle From(MergedTimeline timeline)
    {
        var bundle = new StixBundle();
        foreach (var e in timeline.Suspicious)
        {
            var obj = JsonSerializer.SerializeToElement(new
            {
                type = "indicator",
                spec_version = "2.1",
                id = $"indicator--{Guid.NewGuid()}",
                created = e.Timestamp.ToString("o"),
                modified = e.Timestamp.ToString("o"),
                pattern = $"[arcp:dfir.source = '{Escape(e.Source)}']",
                pattern_type = "stix",
                valid_from = e.Timestamp.ToString("o"),
                labels = new[] { e.ClassName, "dfir-triage" },
                name = e.Summary,
                description = e.Reasoning ?? string.Empty,
                x_arcp_suspicion = e.Suspicion,
            });
            bundle.Objects.Add(obj);
        }

        return bundle;
    }

    public byte[] Serialize()
    {
        var json = JsonSerializer.Serialize(this, JsonOptions.Default);
        return System.Text.Encoding.UTF8.GetBytes(json);
    }

    private static string Escape(string s) => s.Replace("'", "''", StringComparison.Ordinal);
}
