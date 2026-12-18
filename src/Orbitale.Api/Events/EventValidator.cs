using System.Text.Json;
using Orbitale.Api.Http;

namespace Orbitale.Api.Events;

public static class EventValidator
{
    private const int MaxCapacity = 100_000;
    private const int MaxPrice = 214_748_364;

    public static EventCreate ValidateCreate(JsonElement root)
    {
        var validator = new JsonValidator(root);

        validator.RejectUnknownFields(
            "title",
            "description",
            "venue",
            "startsAt",
            "capacity",
            "price",
            "status");

        var title = validator.ReadString("title", 3, 120);

        var description = validator.ReadString(
            "description",
            0,
            2000,
            required: false,
            allowNull: true);

        var venue = validator.ReadString("venue", 2, 120);

        var startsAt = validator.ReadDateTime("startsAt");

        var capacity = validator.ReadInteger(
            "capacity", 1, MaxCapacity);

        var price = validator.ReadInteger(
            "price", 0, MaxPrice);

        var status = validator.ReadEnum(
            "status",
            ["draft", "published"],
            required: false,
            defaultValue: "draft");

        validator.ThrowIfInvalid();

        return new EventCreate(
            title!,
            description,
            venue!,
            startsAt!.Value,
            capacity!.Value,
            price!.Value,
            status!
        );
    }

    public static EventPatch ValidatePatch(JsonElement root)
    {
        var validator = new JsonValidator(root);

        validator.RejectUnknownFields(
            "title",
            "description",
            "venue",
            "startsAt",
            "capacity",
            "price",
            "status");

        if (!root.EnumerateObject().Any())
        {
            validator.AddError(
                "(corps)",
                "Au moins un champ doit être fourni");
        }

        var title = validator.ReadString(
            "title", 3, 120, required: false);

        var hasDescription = root.TryGetProperty(
            "description", out _);

        var description = validator.ReadString(
            "description",
            0,
            2000,
            required: false,
            allowNull: true);

        var venue = validator.ReadString(
            "venue", 2, 120, required: false);

        var startsAt = validator.ReadDateTime(
            "startsAt", required: false);

        var capacity = validator.ReadInteger(
            "capacity", 1, MaxCapacity, required: false);

        var price = validator.ReadInteger(
            "price", 0, MaxPrice, required: false);

        var status = validator.ReadEnum(
            "status",
            ["draft", "published", "cancelled"],
            required: false);

        validator.ThrowIfInvalid();

        return new EventPatch(
            title,
            description,
            hasDescription,
            venue,
            startsAt,
            capacity,
            price,
            status
        );
    }
}