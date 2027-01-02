using Aouda.Abstractions;
using Aouda.Abstractions.Query;
using Aouda.Embedded;
using Aouda.Protocol.Schema;
using static Aouda.Abstractions.Query.Ex;

await using IAoudaDatabase db = await AoudaEmbedded.OpenDatabaseAsync();

// the table of the page's examples: an orders table
await db.Schema.CreateTableAsync(new CreateTableRequest
{
    Name = "orders",
    Columns =
    [
        new CreateColumnRequest { Name = "id", Type = "Int64", PrimaryKeyOrder = 1 },
        new CreateColumnRequest { Name = "customer", Type = "String" },
        new CreateColumnRequest { Name = "total", Type = "Decimal", Precision = 18, Scale = 2 },
        new CreateColumnRequest { Name = "status", Type = "String" },
        new CreateColumnRequest { Name = "category", Type = "String", IsNullable = true },
        new CreateColumnRequest { Name = "notes", Type = "String", IsNullable = true },
        new CreateColumnRequest { Name = "customerId", Type = "Int64", IsNullable = true },
        new CreateColumnRequest { Name = "amount", Type = "Decimal", Precision = 18, Scale = 2, IsNullable = true },
    ],
});

// @@BLOCK@@
