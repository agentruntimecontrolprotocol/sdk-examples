// ASP.NET Core 9 host: serves the ARCP WebSocket endpoint at /arcp and a
// /health probe for compose. All seven `dfir.parse_*` agents plus the parent
// `dfir.triage` are registered against the runtime.
using Arcp.AspNetCore;
using Arcp.Core.Auth;
using Arcp.Core.Messages;
using Arcp.Runtime;
using DfirTriage.Runtime;
using DfirTriage.Runtime.Agents;
using DfirTriage.Runtime.Agents.Parsers;
using DfirTriage.Runtime.Models;
using DfirTriage.Runtime.Stubs;

var builder = WebApplication.CreateBuilder(args);
builder.Logging.AddConsole();

var host = Environment.GetEnvironmentVariable("ARCP_RUNTIME_HOST") ?? "0.0.0.0";
var port = int.TryParse(Environment.GetEnvironmentVariable("ARCP_RUNTIME_PORT"), out var p) ? p : 8080;
var path = Environment.GetEnvironmentVariable("ARCP_RUNTIME_PATH") ?? "/arcp";
var token = Environment.GetEnvironmentVariable("ARCP_AUTH_TOKEN") ?? "dev-token-change-me";

builder.WebHost.UseUrls($"http://{host}:{port}");

var server = new ArcpServer(new ArcpServerOptions
{
    Runtime = new RuntimeInfo { Name = "arcp-csharp-dfir", Version = "1.0.0" },
    Auth = new StaticBearerVerifier((token, new AuthPrincipal("dfir-analyst"))),
});

// Register the per-class child agents.
server.RegisterAgent(DfirParseRegistry.AgentName, DfirParseRegistry.InvokeAsync);
server.RegisterAgent(DfirParseMft.AgentName, DfirParseMft.InvokeAsync);
server.RegisterAgent(DfirParseEvtx.AgentName, DfirParseEvtx.InvokeAsync);
server.RegisterAgent(DfirParsePrefetch.AgentName, DfirParsePrefetch.InvokeAsync);
server.RegisterAgent(DfirParseBrowserHistory.AgentName, DfirParseBrowserHistory.InvokeAsync);
server.RegisterAgent(DfirParseAmCache.AgentName, DfirParseAmCache.InvokeAsync);
server.RegisterAgent(DfirParseShimCache.AgentName, DfirParseShimCache.InvokeAsync);
server.RegisterAgent(DfirTriageAgent.AgentName, DfirTriageAgent.InvokeAsync);

// Register the same agents with the in-process delegation stub so the parent
// can `await` a child's `ClassFindings` until the SDK ships a typed-result delegate.
var threshold = DfirConfig.SuspicionThreshold;
DelegationStub.Register(DfirParseRegistry.AgentName, (ci, ct) => DfirParseRegistry.RunInProcessAsync(ci, threshold, ct));
DelegationStub.Register(DfirParseMft.AgentName, (ci, ct) => DfirParseMft.RunInProcessAsync(ci, threshold, ct));
DelegationStub.Register(DfirParseEvtx.AgentName, (ci, ct) => DfirParseEvtx.RunInProcessAsync(ci, threshold, ct));
DelegationStub.Register(DfirParsePrefetch.AgentName, (ci, ct) => DfirParsePrefetch.RunInProcessAsync(ci, threshold, ct));
DelegationStub.Register(DfirParseBrowserHistory.AgentName, (ci, ct) => DfirParseBrowserHistory.RunInProcessAsync(ci, threshold, ct));
DelegationStub.Register(DfirParseAmCache.AgentName, (ci, ct) => DfirParseAmCache.RunInProcessAsync(ci, threshold, ct));
DelegationStub.Register(DfirParseShimCache.AgentName, (ci, ct) => DfirParseShimCache.RunInProcessAsync(ci, threshold, ct));

builder.Services.AddSingleton(server);
var app = builder.Build();
app.UseWebSockets();
app.MapArcp(server, opts => opts.Path = path);
app.MapGet("/health", () => Results.Ok(new { status = "ok", agent = DfirTriageAgent.AgentName }));

Console.WriteLine($"ARCP DFIR runtime listening on ws://{host}:{port}{path}");
await app.RunAsync();
