// Tool wrappers for the seven artifact classes. In a production deployment
// these would shell out to Eric Zimmerman's CLI binaries (RECmd, MFTECmd,
// EvtxECmd, PECmd, AppCompatCacheParser) and parse their CSV/JSON output.
//
// For this CI-friendly demo we ship minimal C# parsers that consume the
// hand-crafted JSON-Lines artifacts under `samples/synthetic-case-001/`.
// The agent shape — `dfir.parse_<class>` tools that return strongly-typed
// rows — matches what the PROMPT describes.
using System.Text.Json;
using System.Text.Json.Serialization;

namespace DfirTriage.Runtime.Tools.Parsers;

public sealed record RawRow(
    DateTimeOffset Timestamp,
    string Source,
    string Summary,
    Dictionary<string, string> Fields
);

public sealed record RawRegistryEntry(DateTimeOffset Modified, string HivePath, string KeyPath, string ValueName, string Value);

public sealed record RawMftRecord(DateTimeOffset Created, string Path, long Size, string Action);

public sealed record RawEvtxRecord(DateTimeOffset Time, string Channel, int EventId, string Source, string Description);

public sealed record RawPrefetchRecord(DateTimeOffset LastRun, string Executable, int RunCount, IReadOnlyList<string> LoadedDlls);

public sealed record RawBrowserHistoryEntry(DateTimeOffset Visited, string Url, string Title);

public sealed record RawAmCacheEntry(DateTimeOffset Installed, string Path, string Sha1);

public sealed record RawShimCacheEntry(DateTimeOffset LastModified, string Path, string Flag);

/// <summary>Shared JSON-Lines reader. Each artifact file under <c>samples/synthetic-case-001/</c>
/// is one JSON object per line; the tool reads and decodes them per-class.</summary>
internal static class JsonLinesReader
{
    private static readonly JsonSerializerOptions Options = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        ReadCommentHandling = JsonCommentHandling.Skip,
        AllowTrailingCommas = true,
    };

    public static IEnumerable<T> Read<T>(IEnumerable<string> paths) where T : class
    {
        foreach (var path in paths)
        {
            if (!File.Exists(path)) continue;
            foreach (var line in File.ReadAllLines(path))
            {
                var trimmed = line.Trim();
                if (trimmed.Length == 0 || trimmed.StartsWith("//")) continue;
                T? row;
                try { row = JsonSerializer.Deserialize<T>(trimmed, Options); }
                catch (JsonException) { continue; }
                if (row is not null) yield return row;
            }
        }
    }
}

public static class RegistryParser
{
    public static IReadOnlyList<RawRegistryEntry> Parse(IEnumerable<string> paths) =>
        JsonLinesReader.Read<RawRegistryEntry>(paths).ToList();
}

public static class MftParser
{
    public static IReadOnlyList<RawMftRecord> Parse(IEnumerable<string> paths) =>
        JsonLinesReader.Read<RawMftRecord>(paths).ToList();
}

public static class EvtxParser
{
    public static IReadOnlyList<RawEvtxRecord> Parse(IEnumerable<string> paths) =>
        JsonLinesReader.Read<RawEvtxRecord>(paths).ToList();
}

public static class PrefetchParser
{
    public static IReadOnlyList<RawPrefetchRecord> Parse(IEnumerable<string> paths) =>
        JsonLinesReader.Read<RawPrefetchRecord>(paths).ToList();
}

public static class BrowserHistoryParser
{
    public static IReadOnlyList<RawBrowserHistoryEntry> Parse(IEnumerable<string> paths) =>
        JsonLinesReader.Read<RawBrowserHistoryEntry>(paths).ToList();
}

public static class AmCacheParser
{
    public static IReadOnlyList<RawAmCacheEntry> Parse(IEnumerable<string> paths) =>
        JsonLinesReader.Read<RawAmCacheEntry>(paths).ToList();
}

public static class ShimCacheParser
{
    public static IReadOnlyList<RawShimCacheEntry> Parse(IEnumerable<string> paths) =>
        JsonLinesReader.Read<RawShimCacheEntry>(paths).ToList();
}
