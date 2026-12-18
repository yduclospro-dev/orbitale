namespace Orbitale.Api.Events;

public enum EventUpdateStatus
{
    Updated,
    NotFound,
    CapacityConflict,
    VersionConflict
}

public record EventUpdateResult(
    EventUpdateStatus Status,
    Event? Event = null
);