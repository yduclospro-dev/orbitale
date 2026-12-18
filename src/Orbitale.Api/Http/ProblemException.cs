namespace Orbitale.Api.Http;

public class ProblemException(
    int status,
    string slug,
    string title,
    string? detail = null,
    IReadOnlyList<ValidationError>? errors = null
) : Exception(detail ?? title)
{
    public int Status { get; } = status;
    public string Slug { get; } = slug;
    public string Title { get; } = title;
    public string? Detail { get; } = detail;
    public IReadOnlyList<ValidationError>? Errors { get; } = errors;
}