using Orbitale.Api.Http;

namespace Orbitale.Api.Events;

public static class EventRoutes
{
    public static void MapEventRoutes(this IEndpointRouteBuilder app)
    {
        var group = app.MapGroup("/v1/events");

        group.MapPost("", CreateAsync);
        group.MapGet("", ListEvents);
        group.MapGet("/{eventId}", GetById);
        group.MapPatch("/{eventId}", UpdateAsync);
        group.MapDelete("/{eventId}", DeleteById);
    }

    private static async Task<IResult> CreateAsync(
        HttpRequest request,
        EventsService service,
        CancellationToken cancellationToken)
    {
        using var document = await JsonBodyReader.ReadAsync(
            request,
            cancellationToken);

        var input = EventValidator.ValidateCreate(
            document.RootElement);

        var ev = service.Create(input);

        return Results.Created(
            $"/v1/events/{ev.Id}",
            EventMapper.ToResponse(ev));
    }

    private static IResult ListEvents(EventsService service)
    {
        const int limit = 20;

        var events = service.List(limit);

        return Results.Ok(new
        {
            data = events.Select(EventMapper.ToResponse).ToArray(),
            page = new
            {
                limit,
                nextCursor = (string?)null
            }
        });
    }

    private static IResult GetById(
        string eventId,
        EventsService service)
    {
        if (!Guid.TryParse(eventId, out var id))
        {
            throw new ProblemException(
                400,
                "bad-request",
                "Paramètre invalide",
                "L'identifiant doit être un UUID valide");
        }

        var ev = service.Get(id.ToString()) ?? throw new ProblemException(
                404,
                "not-found",
                "Ressource introuvable",
                "Événement introuvable");
        return Results.Ok(EventMapper.ToResponse(ev));
    }

    private static async Task<IResult> UpdateAsync(
        string eventId,
        HttpRequest request,
        EventsService service,
        CancellationToken cancellationToken)
    {
        if (!Guid.TryParse(eventId, out var id))
        {
            throw new ProblemException(
                400,
                "bad-request",
                "Paramètre invalide",
                "L'identifiant doit être un UUID valide");
        }

        using var document = await JsonBodyReader.ReadAsync(
            request,
            cancellationToken);

        var patch = EventValidator.ValidatePatch(
            document.RootElement);

        var result = service.Update(id.ToString(), patch);

        return result.Status switch
        {
            EventUpdateStatus.Updated =>
                Results.Ok(EventMapper.ToResponse(result.Event!)),

            EventUpdateStatus.NotFound =>
                throw new ProblemException(
                    404,
                    "not-found",
                    "Ressource introuvable",
                    "Événement introuvable"),

            EventUpdateStatus.CapacityConflict =>
                throw new ProblemException(
                    409,
                    "conflict",
                    "Conflit",
                    "La capacité ne peut pas être inférieure " +
                    "au nombre de billets vendus"),

            EventUpdateStatus.VersionConflict =>
                throw new ProblemException(
                    412,
                    "precondition-failed",
                    "Précondition échouée",
                    "La version de l'événement a changé"),

            _ => throw new InvalidOperationException(
                "Résultat de modification inconnu")
        };
    }

    private static IResult DeleteById(
    string eventId,
    EventsService service)
    {
        if (!Guid.TryParse(eventId, out var id))
        {
            throw new ProblemException(
                400,
                "bad-request",
                "Paramètre invalide",
                "L'identifiant doit être un UUID valide");
        }

        var result = service.Delete(id.ToString());

        return result switch
        {
            EventDeleteStatus.Deleted =>
                Results.NoContent(),

            EventDeleteStatus.NotFound =>
                throw new ProblemException(
                    404,
                    "not-found",
                    "Ressource introuvable",
                    "Événement introuvable"),

            EventDeleteStatus.Conflict =>
                throw new ProblemException(
                    409,
                    "conflict",
                    "Conflit",
                    "L'événement a des billets vendus, " +
                    "des commandes ou des billets associés"),

            _ => throw new InvalidOperationException(
                "Résultat de suppression inconnu")
        };
    }
}