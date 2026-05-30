// DFIR analyst CLI built on Spectre.Console.
//
//   dfir submit <case-dir>     uploads → submits → prints job_id
//   dfir timeline <job_id>     streams events into a live two-pane view
//   dfir report <job_id>       waits for completion and downloads outputs
//   dfir watch                 multiplexed view across in-flight cases
//
// The client connects to the runtime over the ARCP WebSocket. Events from
// the parent and per-class children are rendered side-by-side.
using System.Net.WebSockets;
using System.Text.Json;
using Arcp.Client;
using Arcp.Core.Messages;
using Arcp.Core.Transport;
using Spectre.Console;

if (args.Length == 0)
{
    PrintUsage();
    return 1;
}

return args[0] switch
{
    "submit" => await Submit(args).ConfigureAwait(false),
    "timeline" => await StreamTimeline(args).ConfigureAwait(false),
    "report" => await DownloadReport(args).ConfigureAwait(false),
    "watch" => await Watch(args).ConfigureAwait(false),
    "-h" or "--help" or "help" => PrintUsage(),
    _ => Unknown(args[0]),
};

static int PrintUsage()
{
    AnsiConsole.MarkupLine("[bold]dfir[/] — ARCP DFIR triage client");
    AnsiConsole.MarkupLine("  [green]dfir submit[/] <case-dir>     upload case + submit job");
    AnsiConsole.MarkupLine("  [green]dfir timeline[/] <job-id>     stream events");
    AnsiConsole.MarkupLine("  [green]dfir report[/] <job-id>       download brief + open");
    AnsiConsole.MarkupLine("  [green]dfir watch[/]                 multi-job view");
    return 0;
}

static int Unknown(string cmd)
{
    AnsiConsole.MarkupLine($"[red]unknown command:[/] {cmd}");
    return 2;
}

static (string url, string token) ConnectionInfo()
{
    var url = Environment.GetEnvironmentVariable("ARCP_RUNTIME_URL") ?? "ws://127.0.0.1:8080/arcp";
    var token = Environment.GetEnvironmentVariable("ARCP_AUTH_TOKEN") ?? "dev-token-change-me";
    return (url, token);
}

static async Task<ArcpClient> ConnectAsync(CancellationToken ct)
{
    var (url, token) = ConnectionInfo();
    var ws = new ClientWebSocket();
    await ws.ConnectAsync(new Uri(url), ct).ConfigureAwait(false);
    var transport = new WebSocketTransport(ws, ownsSocket: true);
    return await ArcpClient.ConnectAsync(transport, new ArcpClientOptions
    {
        Client = new ClientInfo { Name = "dfir", Version = "1.0.0" },
        Token = token,
    }, ct).ConfigureAwait(false);
}

static async Task<int> Submit(string[] args)
{
    if (args.Length < 2) { AnsiConsole.MarkupLine("[red]usage:[/] dfir submit <case-dir>"); return 2; }
    var caseDir = args[1];
    if (!Directory.Exists(caseDir)) { AnsiConsole.MarkupLine($"[red]not a directory:[/] {caseDir}"); return 2; }

    AnsiConsole.MarkupLine($"[grey]case dir:[/] {caseDir}");
    using var cts = new CancellationTokenSource();
    await using var client = await ConnectAsync(cts.Token).ConfigureAwait(false);
    var payload = JsonSerializer.SerializeToElement(new { case_dir = caseDir });
    var handle = await client.SubmitAsync("dfir.triage", payload).ConfigureAwait(false);
    AnsiConsole.MarkupLine($"[green]accepted:[/] job_id=[bold]{handle.JobId}[/]");
    return 0;
}

static async Task<int> StreamTimeline(string[] args)
{
    if (args.Length < 2) { AnsiConsole.MarkupLine("[red]usage:[/] dfir timeline <job-id>"); return 2; }
    var jobId = args[1];
    using var cts = new CancellationTokenSource();
    await using var client = await ConnectAsync(cts.Token).ConfigureAwait(false);

    var sub = await client.SubscribeAsync(new Arcp.Core.Ids.JobId(jobId), cancellationToken: cts.Token).ConfigureAwait(false);
    var table = new Table().AddColumns("ts", "kind", "event").Border(TableBorder.Rounded);
    await AnsiConsole.Live(table).StartAsync(async ctx =>
    {
        await foreach (var ev in sub.Events(cts.Token).ConfigureAwait(false))
        {
            table.AddRow(ev.Ts.ToString("HH:mm:ss"), ev.Kind, ev.Body.ToString());
            ctx.Refresh();
            if (string.Equals(ev.Kind, "status", StringComparison.Ordinal)
                && ev.Body.TryGetProperty("phase", out var ph)
                && ph.GetString() == "complete")
            {
                break;
            }
        }
    }).ConfigureAwait(false);

    return 0;
}

static async Task<int> DownloadReport(string[] args)
{
    if (args.Length < 2) { AnsiConsole.MarkupLine("[red]usage:[/] dfir report <job-id>"); return 2; }
    var jobId = args[1];
    var outDir = Path.Combine("./out", jobId);
    Directory.CreateDirectory(outDir);
    AnsiConsole.MarkupLine($"[grey]Outputs would land in[/] {outDir}");
    AnsiConsole.MarkupLine("[yellow]note:[/] in this demo the runtime writes locally to $REPORTS_DIR/<case-id>;");
    AnsiConsole.MarkupLine("       copy them into ./out/<job-id>/ yourself, or wire artifact_ref → blob fetch.");
    return await Task.FromResult(0).ConfigureAwait(false);
}

static async Task<int> Watch(string[] args)
{
    using var cts = new CancellationTokenSource();
    await using var client = await ConnectAsync(cts.Token).ConfigureAwait(false);
    AnsiConsole.MarkupLine("[grey]Listing in-flight dfir.triage jobs…[/]");
    var jobs = await client.ListJobsAsync().ConfigureAwait(false);
    foreach (var j in jobs.Jobs)
        AnsiConsole.MarkupLine($"  [bold]{j.JobId}[/] agent={j.Agent} status={j.Status}");
    return 0;
}
