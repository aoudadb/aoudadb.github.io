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

// ids 3 to 6, so that the page's inserts of 1 and 2 are new, and each of its queries finds rows and leaves some out
foreach (var (id, customer, amount, status, category, notes, customerId) in new (long, string, double, string, string, string?, long)[]
{
    (3, "Acme", 250, "pending", "electronics", null, 1),
    (4, "Globex", 120, "pending", "tools", null, 1),
    (5, "Initech", 90, "paid", "tools", null, 2),
    (6, "Umbrella", 60, "paid", "toys", "gift", 2),
})
{
    await db.GetTable("orders").InsertAsync(new Dictionary<string, object?>
    {
        ["id"] = id, ["customer"] = customer, ["total"] = amount, ["status"] = status, ["category"] = category, ["notes"] = notes,
        ["customerId"] = customerId, ["amount"] = amount,
    });
}

// @@BLOCK@@
