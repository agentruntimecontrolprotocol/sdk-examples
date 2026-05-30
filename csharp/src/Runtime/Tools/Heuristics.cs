// Per-class heuristic filters. These narrow the firehose of raw records down
// to a small set of "interesting" candidates that the local LLM is asked to
// score. The motivation matches §6 of the PROMPT: keep the model on the
// genuinely suspicious records, not the entire hive / MFT.
using DfirTriage.Runtime.Models;
using DfirTriage.Runtime.Tools.Parsers;

namespace DfirTriage.Runtime.Tools;

internal static class Heuristics
{
    private static readonly string[] SuspiciousRunValueIndicators =
    {
        "%appdata%", "appdata\\..\\..\\", "public\\", "temp\\", ".vbs", ".ps1", ".bat",
        "rundll32", "regsvr32", "mshta", "wscript",
    };

    public static IEnumerable<TimelineEntry> RegistryCandidates(IReadOnlyList<RawRegistryEntry> rows) =>
        rows.Where(r => r.KeyPath.Contains("\\Run", StringComparison.OrdinalIgnoreCase)
                        || r.KeyPath.Contains("AppInit_DLLs", StringComparison.OrdinalIgnoreCase)
                        || r.KeyPath.Contains("Services", StringComparison.OrdinalIgnoreCase))
            .Where(r => SuspiciousRunValueIndicators.Any(i => r.Value.ToLowerInvariant().Contains(i))
                        || r.ValueName.Equals("Updater", StringComparison.OrdinalIgnoreCase))
            .Select(r => new TimelineEntry(
                Timestamp: r.Modified,
                ClassName: "registry",
                Source: r.KeyPath + "\\" + r.ValueName,
                Summary: $"Run-key value '{r.ValueName}' → {r.Value}",
                Suspicion: 0.0));

    public static IEnumerable<TimelineEntry> MftCandidates(IReadOnlyList<RawMftRecord> rows) =>
        rows.Where(r => r.Path.Contains("AppData", StringComparison.OrdinalIgnoreCase)
                        || r.Path.Contains("Public", StringComparison.OrdinalIgnoreCase)
                        || r.Path.EndsWith(".exe", StringComparison.OrdinalIgnoreCase)
                        || r.Path.EndsWith(".rtf", StringComparison.OrdinalIgnoreCase))
            .Select(r => new TimelineEntry(
                Timestamp: r.Created,
                ClassName: "mft",
                Source: r.Path,
                Summary: $"File {r.Action}: {r.Path} ({r.Size} bytes)",
                Suspicion: 0.0));

    public static IEnumerable<TimelineEntry> EvtxCandidates(IReadOnlyList<RawEvtxRecord> rows) =>
        rows.Where(r => r.EventId is 4688 or 1 or 3 or 4624 or 7045 or 4720
                        || r.Description.Contains("powershell", StringComparison.OrdinalIgnoreCase)
                        || r.Description.Contains("winword", StringComparison.OrdinalIgnoreCase)
                        || r.Description.Contains("network connect", StringComparison.OrdinalIgnoreCase))
            .Select(r => new TimelineEntry(
                Timestamp: r.Time,
                ClassName: "evtx",
                Source: $"{r.Channel}#{r.EventId}",
                Summary: r.Description,
                Suspicion: 0.0));

    public static IEnumerable<TimelineEntry> PrefetchCandidates(IReadOnlyList<RawPrefetchRecord> rows) =>
        rows.Where(r => r.Executable.Contains("powershell", StringComparison.OrdinalIgnoreCase)
                        || r.Executable.Contains("winword", StringComparison.OrdinalIgnoreCase)
                        || r.LoadedDlls.Any(d => d.Contains("wininet", StringComparison.OrdinalIgnoreCase)))
            .Select(r => new TimelineEntry(
                Timestamp: r.LastRun,
                ClassName: "prefetch",
                Source: r.Executable,
                Summary: $"Executed {r.Executable} (runs={r.RunCount})",
                Suspicion: 0.0));

    public static IEnumerable<TimelineEntry> BrowserCandidates(IReadOnlyList<RawBrowserHistoryEntry> rows) =>
        rows.Where(r => r.Url.Contains("doc?", StringComparison.OrdinalIgnoreCase)
                        || r.Url.Contains(".rtf", StringComparison.OrdinalIgnoreCase)
                        || r.Title.Contains("download", StringComparison.OrdinalIgnoreCase))
            .Select(r => new TimelineEntry(
                Timestamp: r.Visited,
                ClassName: "browser",
                Source: r.Url,
                Summary: $"Visited: {r.Title} ({r.Url})",
                Suspicion: 0.0));

    public static IEnumerable<TimelineEntry> AmCacheCandidates(IReadOnlyList<RawAmCacheEntry> rows) =>
        rows.Where(r => r.Path.Contains("AppData", StringComparison.OrdinalIgnoreCase)
                        || r.Path.Contains("Public", StringComparison.OrdinalIgnoreCase))
            .Select(r => new TimelineEntry(
                Timestamp: r.Installed,
                ClassName: "amcache",
                Source: r.Path,
                Summary: $"AmCache entry: {r.Path} sha1={r.Sha1[..Math.Min(12, r.Sha1.Length)]}",
                Suspicion: 0.0));

    public static IEnumerable<TimelineEntry> ShimCacheCandidates(IReadOnlyList<RawShimCacheEntry> rows) =>
        rows.Where(r => r.Path.Contains("AppData", StringComparison.OrdinalIgnoreCase)
                        || r.Path.Contains("Public", StringComparison.OrdinalIgnoreCase)
                        || r.Flag.Equals("Executed", StringComparison.OrdinalIgnoreCase))
            .Select(r => new TimelineEntry(
                Timestamp: r.LastModified,
                ClassName: "shimcache",
                Source: r.Path,
                Summary: $"ShimCache: {r.Path} flag={r.Flag}",
                Suspicion: 0.0));
}
