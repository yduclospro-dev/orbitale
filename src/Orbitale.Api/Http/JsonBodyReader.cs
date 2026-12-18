using System.Text.Json;

namespace Orbitale.Api.Http;

public static class JsonBodyReader
{
    public static async Task<JsonDocument> ReadAsync(
        HttpRequest request,
        CancellationToken cancellationToken = default)
    {
        try
        {
            return await JsonDocument.ParseAsync(
                request.Body,
                cancellationToken: cancellationToken);
        }
        catch (JsonException)
        {
            throw new ProblemException(
                400,
                "malformed-json",
                "JSON mal formé",
                "Le corps de la requête n'est pas un JSON valide"
            );
        }
    }
}