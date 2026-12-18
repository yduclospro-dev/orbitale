using System.Data;
using System.Globalization;
using Dapper;
using Microsoft.Data.Sqlite;
using Npgsql;
using Orbitale.Api.Data;

namespace Orbitale.Api.Events;

public class EventsService(Database database)
{
    public Event Create(EventCreate input)
    {
        var id = Guid.NewGuid().ToString();

        var startsAt = ToUtcIso(input.StartsAt);
        var now = ToUtcIso(DateTimeOffset.UtcNow);

        return database.Execute((connection, transaction) =>
        {
            connection.Execute(
                """
                INSERT INTO events (
                    id, title, description, venue,
                    starts_at, capacity, sold, price_cents,
                    currency, status, created_at, updated_at
                )
                VALUES (
                    @Id, @Title, @Description, @Venue,
                    @StartsAt, @Capacity, 0, @PriceCents,
                    'EUR', @Status, @CreatedAt, @UpdatedAt
                )
                """,
                new
                {
                    Id = id,
                    input.Title,
                    input.Description,
                    input.Venue,
                    StartsAt = startsAt,
                    input.Capacity,
                    PriceCents = input.Price,
                    input.Status,
                    CreatedAt = now,
                    UpdatedAt = now
                },
                transaction);

            return connection.QuerySingle<Event>(
                "SELECT * FROM events WHERE id = @Id",
                new { Id = id },
                transaction);

        }, transactional: true);
    }

    public Event? Get(string id)
    {
        return database.Execute((connection, transaction) =>
        {
            return connection.QuerySingleOrDefault<Event>(
                "SELECT * FROM events WHERE id = @Id",
                new { Id = id },
                transaction);
        });
    }

    public IReadOnlyList<Event> List(int limit = 20)
    {
        return database.Execute((connection, transaction) =>
        {
            return connection.Query<Event>(
                """
            SELECT *
            FROM events
            ORDER BY starts_at ASC, id ASC
            LIMIT @Limit
            """,
                new { Limit = limit },
                transaction).ToList();
        });
    }

    public EventUpdateResult Update(string id, EventPatch patch)
    {
        var assignments = new List<string>();
        var parameters = new DynamicParameters();

        if (patch.Title is not null)
        {
            assignments.Add("title = @Title");
            parameters.Add("Title", patch.Title);
        }

        if (patch.HasDescription)
        {
            assignments.Add("description = @Description");
            parameters.Add("Description", patch.Description, DbType.String);
        }

        if (patch.Venue is not null)
        {
            assignments.Add("venue = @Venue");
            parameters.Add("Venue", patch.Venue);
        }

        if (patch.StartsAt.HasValue)
        {
            assignments.Add("starts_at = @StartsAt");
            parameters.Add("StartsAt", ToUtcIso(patch.StartsAt.Value));
        }

        if (patch.Capacity.HasValue)
        {
            assignments.Add("capacity = @Capacity");
            parameters.Add("Capacity", patch.Capacity.Value);
        }

        if (patch.Price.HasValue)
        {
            assignments.Add("price_cents = @PriceCents");
            parameters.Add("PriceCents", patch.Price.Value);
        }

        if (patch.Status is not null)
        {
            assignments.Add("status = @Status");
            parameters.Add("Status", patch.Status);
        }

        if (assignments.Count == 0)
        {
            throw new ArgumentException("Aucune modification fournie.");
        }

        assignments.Add("updated_at = @UpdatedAt");
        assignments.Add("version = version + 1");

        parameters.Add("Id", id);
        parameters.Add("UpdatedAt", ToUtcIso(DateTimeOffset.UtcNow));

        return database.Execute((connection, transaction) =>
        {
            var current = connection.QuerySingleOrDefault<Event>(
                "SELECT * FROM events WHERE id = @Id",
                new { Id = id },
                transaction);

            if (current is null)
            {
                return new EventUpdateResult(
                    EventUpdateStatus.NotFound);
            }

            if (patch.Capacity.HasValue &&
                patch.Capacity.Value < current.Sold)
            {
                return new EventUpdateResult(
                    EventUpdateStatus.CapacityConflict, current);
            }

            parameters.Add("Version", current.Version);

            var sql = $"""
            UPDATE events
            SET {string.Join(", ", assignments)}
            WHERE id = @Id AND version = @Version
            """;

            if (patch.Capacity.HasValue)
            {
                sql += " AND sold <= @Capacity";
            }

            var affected = connection.Execute(
                sql, parameters, transaction);

            var updated = connection.QuerySingleOrDefault<Event>(
                "SELECT * FROM events WHERE id = @Id",
                new { Id = id },
                transaction);

            if (updated is null)
            {
                return new EventUpdateResult(
                    EventUpdateStatus.NotFound);
            }

            if (affected == 0)
            {
                if (updated.Version == current.Version &&
                    patch.Capacity.HasValue &&
                    patch.Capacity.Value < updated.Sold)
                {
                    return new EventUpdateResult(
                        EventUpdateStatus.CapacityConflict, updated);
                }

                return new EventUpdateResult(
                    EventUpdateStatus.VersionConflict, updated);
            }

            return new EventUpdateResult(
                EventUpdateStatus.Updated, updated);

        }, transactional: true);
    }

    public EventDeleteStatus Delete(string id)
    {
        try
        {
            return database.Execute((connection, transaction) =>
            {
                var affected = connection.Execute(
                    """
                DELETE FROM events
                WHERE id = @Id
                AND sold = 0
                AND NOT EXISTS (
                    SELECT 1 FROM orders WHERE event_id = @Id
                )
                AND NOT EXISTS (
                    SELECT 1 FROM tickets WHERE event_id = @Id
                )
                """,
                    new { Id = id },
                    transaction);

                if (affected > 0)
                {
                    return EventDeleteStatus.Deleted;
                }

                var exists = connection.QuerySingleOrDefault<int>(
                    "SELECT 1 FROM events WHERE id = @Id",
                    new { Id = id },
                    transaction);

                return exists == 1
                    ? EventDeleteStatus.Conflict
                    : EventDeleteStatus.NotFound;

            }, transactional: true);
        }
        catch (PostgresException exception)
            when (exception.SqlState == PostgresErrorCodes.ForeignKeyViolation)
        {
            return EventDeleteStatus.Conflict;
        }
        catch (SqliteException exception)
            when (exception.SqliteExtendedErrorCode == 787)
        {
            return EventDeleteStatus.Conflict;
        }
    }

    private static string ToUtcIso(DateTimeOffset date)
    {
        return date.ToUniversalTime().ToString(
            "yyyy-MM-dd'T'HH:mm:ss.fff'Z'",
            CultureInfo.InvariantCulture);
    }
}