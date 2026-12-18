namespace Orbitale.Api.Events;

public record EventResponse(
    string Id,
    string Title,
    string? Description,
    string Venue,
    string StartsAt,
    int Capacity,
    int Remaining,
    int Price,
    string Currency,
    string Status,
    string CreatedAt,
    string UpdatedAt
);