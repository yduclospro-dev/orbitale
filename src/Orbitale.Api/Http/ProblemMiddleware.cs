namespace Orbitale.Api.Http;

public class ProblemMiddleware(
    RequestDelegate next,
    ILogger<ProblemMiddleware> logger)
{
    private const string ProblemBase =
        "https://api.orbitale.test/problems/";

    public async Task InvokeAsync(HttpContext context)
    {
        try
        {
            await next(context);

            if (context.Response.HasStarted)
                return;

            switch (context.Response.StatusCode)
            {
                case 404:
                    await WriteProblemAsync(
                        context,
                        new ProblemException(
                            404,
                            "not-found",
                            "Ressource introuvable",
                            $"Route {context.Request.Method} " +
                            $"{context.Request.Path} introuvable"
                        )
                    );
                    break;

                case 405:
                    await WriteProblemAsync(
                        context,
                        new ProblemException(
                            405,
                            "method-not-allowed",
                            "Méthode non autorisée",
                            $"{context.Request.Method} " +
                            "n'est pas disponible sur cette ressource"
                        )
                    );
                    break;
            }
        }
        catch (ProblemException exception)
            when (!context.Response.HasStarted)
        {
            await WriteProblemAsync(context, exception);
        }
        catch (Exception exception)
            when (!context.Response.HasStarted)
        {
            logger.LogError(exception,
                "Une erreur inattendue est survenue");

            await WriteProblemAsync(
                context,
                new ProblemException(
                    500,
                    "internal",
                    "Erreur interne",
                    "Une erreur inattendue est survenue"
                )
            );
        }
    }

    private static Task WriteProblemAsync(
        HttpContext context,
        ProblemException problem)
    {
        context.Response.ContentLength = null;

        var body = new Dictionary<string, object>
        {
            ["type"] = ProblemBase + problem.Slug,
            ["title"] = problem.Title,
            ["status"] = problem.Status,
            ["instance"] = context.Request.Path.ToString()
            + context.Request.QueryString.ToString()
        };

        if (!string.IsNullOrEmpty(problem.Detail))
        {
            body["detail"] = problem.Detail;
        }

        if (problem.Errors is not null)
        {
            body["errors"] = problem.Errors;
        }

        return Results.Json(
            body,
            statusCode: problem.Status,
            contentType: "application/problem+json"
        ).ExecuteAsync(context);
    }
}