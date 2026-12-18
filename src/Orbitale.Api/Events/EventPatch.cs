namespace Orbitale.Api.Events;

public record EventPatch(
    string? Title,
    string? Description,
    bool HasDescription,
    string? Venue,
    DateTimeOffset? StartsAt,
    int? Capacity,
    int? Price,
    string? Status
);