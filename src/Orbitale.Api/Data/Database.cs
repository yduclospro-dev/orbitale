using System.Data.Common;
using Dapper;
using Microsoft.Data.Sqlite;
using Npgsql;

namespace Orbitale.Api.Data;

public sealed class Database : IDisposable
{
    private readonly SqliteConnection? _sqliteConnection;
    private readonly string? _postgresConnectionString;
    private readonly object _sqliteLock = new();

    public Database(string databaseUrl)
    {
        if (databaseUrl.StartsWith("sqlite:"))
        {
            var path = databaseUrl["sqlite:".Length..];

            var connectionString = new SqliteConnectionStringBuilder
            {
                DataSource = path,
                ForeignKeys = true
            };

            _sqliteConnection = new SqliteConnection(
                connectionString.ToString());

            _sqliteConnection.Open();
        }
        else if (databaseUrl.StartsWith("postgres://") ||
                 databaseUrl.StartsWith("postgresql://"))
        {
            _postgresConnectionString =
                BuildPostgresConnectionString(databaseUrl);
        }
        else
        {
            throw new ArgumentException(
                "DATABASE_URL invalide.",
                nameof(databaseUrl));
        }
    }

    public void Initialize()
    {
        var assembly = typeof(Database).Assembly;

        using var stream = assembly.GetManifestResourceStream(
            "Orbitale.Api.Data.schema.sql")
            ?? throw new InvalidOperationException(
                "Le schéma SQL est introuvable.");

        using var reader = new StreamReader(stream);

        var schema = reader.ReadToEnd();

        Execute((connection, transaction) =>
        {
            return connection.Execute(
                schema,
                transaction: transaction);
        }, transactional: true);
    }

    public T Execute<T>(
        Func<DbConnection, DbTransaction?, T> work,
        bool transactional = false)
    {
        if (_sqliteConnection is not null)
        {
            lock (_sqliteLock)
            {
                return ExecuteWork(
                    _sqliteConnection,
                    work,
                    transactional);
            }
        }

        using var connection =
            new NpgsqlConnection(_postgresConnectionString!);

        connection.Open();

        return ExecuteWork(connection, work, transactional);
    }

    private static string BuildPostgresConnectionString(
        string databaseUrl)
    {
        var uri = new Uri(databaseUrl);
        var credentials = uri.UserInfo.Split(':', 2);

        var builder = new NpgsqlConnectionStringBuilder
        {
            Host = uri.Host,
            Port = uri.Port == -1 ? 5432 : uri.Port,
            Database = Uri.UnescapeDataString(
                uri.AbsolutePath.TrimStart('/')),
            Username = Uri.UnescapeDataString(credentials[0]),
            Password = credentials.Length == 2
                ? Uri.UnescapeDataString(credentials[1])
                : string.Empty
        };

        return builder.ConnectionString;
    }

    private static T ExecuteWork<T>(
        DbConnection connection,
        Func<DbConnection, DbTransaction?, T> work,
        bool transactional)
    {
        if (!transactional)
        {
            return work(connection, null);
        }

        using var transaction = connection.BeginTransaction();

        var result = work(connection, transaction);

        transaction.Commit();

        return result;
    }

    public void Dispose()
    {
        _sqliteConnection?.Dispose();
    }
}