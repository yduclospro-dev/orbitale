using Orbitale.Api.Http;

var builder = WebApplication.CreateBuilder(args);

var port = builder.Configuration.GetValue<int>("PORT", 3000);

builder.WebHost.UseUrls($"http://0.0.0.0:{port}");

var app = builder.Build();

app.UseMiddleware<ProblemMiddleware>();
app.UseMiddleware<JsonContentTypeMiddleware>();

app.MapGet("/health", () => Results.Ok(new
{
    status = "ok"
}));

app.Run();

public partial class Program;