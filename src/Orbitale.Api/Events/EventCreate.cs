namespace Orbitale.Api.Events;

public record EventCreate(
    string Title,
    string? Description,
    string Venue,
    DateTimeOffset StartsAt,
    int Capacity,
    int Price,
    string Status
);