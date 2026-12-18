namespace Orbitale.Api.Events;

public static class EventMapper
{
    public static EventResponse ToResponse(Event ev)
    {
        return new EventResponse(
            ev.Id,
            ev.Title,
            ev.Description,
            ev.Venue,
            ev.StartsAt,
            ev.Capacity,
            ev.Capacity - ev.Sold,
            ev.PriceCents,
            ev.Currency,
            ev.Status,
            ev.CreatedAt,
            ev.UpdatedAt
        );
    }
}