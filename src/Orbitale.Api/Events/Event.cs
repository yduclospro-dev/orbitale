namespace Orbitale.Api.Events;

public class Event
{
    public string Id { get; set; } = string.Empty;
    public string Title { get; set; } = string.Empty;
    public string? Description { get; set; }
    public string Venue { get; set; } = string.Empty;
    public string StartsAt { get; set; } = string.Empty;
    public int Capacity { get; set; }
    public int Sold { get; set; }
    public int PriceCents { get; set; }
    public string Currency { get; set; } = string.Empty;
    public string Status { get; set; } = string.Empty;
    public string? OrganizerId { get; set; }
    public int Version { get; set; }
    public string CreatedAt { get; set; } = string.Empty;
    public string UpdatedAt { get; set; } = string.Empty;
}