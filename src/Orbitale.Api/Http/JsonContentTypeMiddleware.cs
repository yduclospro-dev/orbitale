namespace Orbitale.Api.Http;

public class JsonContentTypeMiddleware(RequestDelegate next)
{
    public async Task InvokeAsync(HttpContext context)
    {
        var request = context.Request;

        var requiresJson =
            HttpMethods.IsPost(request.Method) ||
            HttpMethods.IsPut(request.Method) ||
            HttpMethods.IsPatch(request.Method);

        var hasBody = request.ContentLength > 0;

        var mediaType = request.ContentType?
            .Split(';')[0]
            .Trim();

        if (requiresJson && hasBody &&
            !string.Equals(
                mediaType,
                "application/json",
                StringComparison.OrdinalIgnoreCase))
        {
            throw new ProblemException(
                415,
                "unsupported-media-type",
                "Type de contenu non supporté",
                "Envoie le corps en application/json"
            );
        }

        await next(context);
    }
}