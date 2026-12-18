using System.Globalization;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace Orbitale.Api.Http;

public class JsonValidator
{
    private readonly JsonElement _root;
    private readonly List<ValidationError> _errors = new();

    public JsonValidator(JsonElement root)
    {
        _root = root;

        if (root.ValueKind != JsonValueKind.Object)
        {
            _errors.Add(new ValidationError(
                "(corps)",
                "Un objet JSON est attendu"));

            ThrowIfInvalid();
        }
    }

    public void AddError(string field, string message)
    {
        _errors.Add(new ValidationError(field, message));
    }

    public void ThrowIfInvalid()
    {
        if (_errors.Count > 0)
        {
            throw new ProblemException(
                422,
                "validation",
                "Requête invalide",
                "La requête ne respecte pas le contrat",
                _errors
            );
        }
    }

    public void RejectUnknownFields(params string[] allowedFields)
    {
        var allowed = new HashSet<string>(
            allowedFields,
            StringComparer.Ordinal);

        foreach (var property in _root.EnumerateObject())
        {
            if (!allowed.Contains(property.Name))
            {
                AddError(
                    property.Name,
                    "Ce champ n'est pas autorisé");
            }
        }
    }

    public string? ReadString(
    string field,
    int minLength,
    int maxLength,
    bool required = true,
    bool allowNull = false,
    string? defaultValue = null)
    {
        if (!_root.TryGetProperty(field, out var value))
        {
            if (required)
            {
                AddError(field, "Champ obligatoire");
            }

            return defaultValue;
        }

        if (value.ValueKind == JsonValueKind.Null && allowNull)
        {
            return null;
        }

        if (value.ValueKind != JsonValueKind.String)
        {
            AddError(field, "Une chaîne de caractères est attendue");
            return null;
        }

        var text = value.GetString()!;

        var length = 0;

        foreach (var rune in text.EnumerateRunes())
        {
            length++;
        }

        if (length < minLength || length > maxLength)
        {
            AddError(
                field,
                $"La longueur doit être comprise entre " +
                $"{minLength} et {maxLength} caractères");
        }

        return text;
    }

    public int? ReadInteger(
    string field,
    int min,
    int max,
    bool required = true)
    {
        if (!_root.TryGetProperty(field, out var value))
        {
            if (required)
            {
                AddError(field, "Champ obligatoire");
            }

            return null;
        }

        if (value.ValueKind != JsonValueKind.Number ||
            !value.TryGetDouble(out var number) ||
            !double.IsFinite(number) ||
            number != Math.Truncate(number))
        {
            AddError(field, "Un entier est attendu");
            return null;
        }

        if (number < min || number > max)
        {
            AddError(
                field,
                $"La valeur doit être comprise entre {min} et {max}");

            return null;
        }

        return (int)number;
    }

    public DateTimeOffset? ReadDateTime(
    string field,
    bool required = true)
    {
        if (!_root.TryGetProperty(field, out var value))
        {
            if (required)
            {
                AddError(field, "Champ obligatoire");
            }

            return null;
        }

        if (value.ValueKind != JsonValueKind.String)
        {
            AddError(field, "Une date ISO 8601 est attendue");
            return null;
        }

        var text = value.GetString()!;

        const string pattern =
            @"^[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt]" +
            @"[0-9]{2}:[0-9]{2}:[0-9]{2}" +
            @"(?:\.[0-9]+)?" +
            @"(?:[Zz]|[+-][0-9]{2}:[0-9]{2})\z";

        if (!Regex.IsMatch(text, pattern) ||
            !DateTimeOffset.TryParse(
                text,
                CultureInfo.InvariantCulture,
                DateTimeStyles.None,
                out var date))
        {
            AddError(
                field,
                "Une date ISO 8601 avec fuseau horaire est attendue");

            return null;
        }

        return date;
    }

    public string? ReadEnum(
    string field,
    IReadOnlyCollection<string> allowedValues,
    bool required = true,
    string? defaultValue = null)
    {
        var value = ReadString(
            field,
            minLength: 0,
            maxLength: int.MaxValue,
            required: required,
            defaultValue: defaultValue);

        if (value is not null &&
            !allowedValues.Contains(value, StringComparer.Ordinal))
        {
            AddError(
                field,
                $"Valeurs autorisées : {string.Join(", ", allowedValues)}");
        }

        return value;
    }
}