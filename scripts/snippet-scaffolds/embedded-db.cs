using Aouda.Abstractions;
using Aouda.Abstractions.Query;
using Aouda.Embedded;
using static Aouda.Abstractions.Query.Ex;

await using IAoudaDatabase db = await AoudaEmbedded.OpenDatabaseAsync();

// @@BLOCK@@
