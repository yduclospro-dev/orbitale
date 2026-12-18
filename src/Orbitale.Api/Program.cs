using Orbitale.Api.Data;
using Orbitale.Api.Http;
using Dapper;
using Orbitale.Api.Events;

var builder = WebApplication.CreateBuilder(args);
DefaultTypeMap.MatchNamesWithUnderscores = true;

var port = builder.Configuration.GetValue<int>("PORT", 3000);

builder.WebHost.UseUrls($"http://0.0.0.0:{port}");

builder.Services.AddSingleton(services =>
{
    var configuration =
        services.GetRequiredService<IConfiguration>();

    var databaseUrl =
        configuration["DATABASE_URL"] ?? "sqlite:./orbitale.db";

    return new Database(databaseUrl);
});

builder.Services.AddScoped<EventsService>();

var app = builder.Build();

app.Services.GetRequiredService<Database>().Initialize();

app.UseMiddleware<ProblemMiddleware>();
app.UseMiddleware<JsonContentTypeMiddleware>();

app.MapGet("/health", () => Results.Ok(new
{
    status = "ok"
}));

app.MapEventRoutes();

app.Run();

public partial class Program;