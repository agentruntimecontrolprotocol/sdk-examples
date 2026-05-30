// One-page IR briefing PDF, rendered with QuestPDF (community license).
using DfirTriage.Runtime.Models;
using QuestPDF.Fluent;
using QuestPDF.Helpers;
using QuestPDF.Infrastructure;

namespace DfirTriage.Runtime.Reporting;

public static class PdfRenderer
{
    private static int _licenseConfigured;

    private static void EnsureLicense()
    {
        if (Interlocked.Exchange(ref _licenseConfigured, 1) == 1) return;
        QuestPDF.Settings.License = LicenseType.Community;
    }

    public static byte[] Render(BriefingResult brief, MergedTimeline timeline)
    {
        EnsureLicense();
        return Document.Create(container =>
        {
            container.Page(page =>
            {
                page.Size(PageSizes.A4);
                page.Margin(36);
                page.DefaultTextStyle(t => t.FontSize(10));

                page.Header().Column(col =>
                {
                    col.Item().Text(brief.Title).FontSize(18).SemiBold();
                    col.Item().Text($"Generated: {DateTimeOffset.UtcNow:yyyy-MM-dd HH:mm} UTC").FontSize(9).FontColor(Colors.Grey.Darken1);
                });

                page.Content().Column(col =>
                {
                    col.Spacing(12);
                    col.Item().PaddingTop(10).Text("Narrative").SemiBold().FontSize(12);
                    col.Item().Text(brief.Narrative);

                    col.Item().Text("Recommended Actions").SemiBold().FontSize(12);
                    foreach (var a in brief.RecommendedActions)
                        col.Item().Text($"  - {a}");

                    col.Item().Text($"Suspicious Events ({timeline.Suspicious.Count})").SemiBold().FontSize(12);
                    foreach (var e in timeline.Suspicious.Take(20))
                    {
                        col.Item().Text($"  [{e.Timestamp:yyyy-MM-dd HH:mm:ss}] {e.ClassName}: {e.Summary} "
                                        + $"(suspicion={e.Suspicion:0.00})");
                    }
                });

                page.Footer().AlignCenter().Text(t =>
                {
                    t.Span("ARCP DFIR triage demo — page ").FontSize(8);
                    t.CurrentPageNumber().FontSize(8);
                });
            });
        }).GeneratePdf();
    }
}
