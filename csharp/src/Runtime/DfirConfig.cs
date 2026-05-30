// Runtime-wide configuration knobs driven by environment variables (see .env.example).
using System.Globalization;
using System.Text.Json;

namespace DfirTriage.Runtime;

internal static class DfirConfig
{
    public static string CasesDir => Environment.GetEnvironmentVariable("CASES_DIR") ?? "/cases";

    public static string ReportsDir => Environment.GetEnvironmentVariable("REPORTS_DIR") ?? "/reports";

    public static double CaseBudgetUsd =>
        double.TryParse(Environment.GetEnvironmentVariable("CASE_BUDGET_USD"), CultureInfo.InvariantCulture, out var v) ? v : 2.00;

    public static double PerClassBudgetUsd =>
        double.TryParse(Environment.GetEnvironmentVariable("PER_CLASS_BUDGET_USD"), CultureInfo.InvariantCulture, out var v) ? v : 0.30;

    public static double SuspicionThreshold =>
        double.TryParse(Environment.GetEnvironmentVariable("SUSPICION_THRESHOLD"), CultureInfo.InvariantCulture, out var v) ? v : 0.60;
}

internal static class JsonOptions
{
    public static readonly JsonSerializerOptions Default = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        WriteIndented = true,
        DefaultIgnoreCondition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull,
    };
}
