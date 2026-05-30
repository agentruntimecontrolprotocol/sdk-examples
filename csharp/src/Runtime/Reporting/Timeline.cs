// Merges per-class findings into a single ordered timeline.
using DfirTriage.Runtime.Models;

namespace DfirTriage.Runtime.Reporting;

public sealed record MergedTimeline(
    IReadOnlyList<TimelineEntry> All,
    IReadOnlyList<TimelineEntry> Suspicious
);

public static class Timeline
{
    /// <summary>Merge per-class findings into one ordered timeline. The
    /// <c>Suspicious</c> view filters at <paramref name="suspicionThreshold"/>;
    /// entries already passed the per-class scoring filter, so callers are
    /// free to keep this loose.</summary>
    public static MergedTimeline Merge(IEnumerable<ClassFindings> perClass, double suspicionThreshold = 0.50)
    {
        var all = perClass.SelectMany(c => c.Entries)
                          .OrderBy(e => e.Timestamp)
                          .ThenBy(e => e.ClassName, StringComparer.Ordinal)
                          .ToList();
        var sus = all.Where(e => e.Suspicion >= suspicionThreshold).ToList();
        return new MergedTimeline(all, sus);
    }
}
