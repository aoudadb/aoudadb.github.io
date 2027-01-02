using Aouda.Client;
using Aouda.Client.Auth;
using Aouda.Abstractions.Query;
using static Aouda.Abstractions.Query.Ex;

using var client = new AoudaClient(new AoudaClientOptions
{
    ServerUrl = "http://localhost:5433",
    DatabaseName = "myapp",
    Credential = AoudaCredential.Key(Environment.GetEnvironmentVariable("AOUDA_TOKEN")!),
});

// @@BLOCK@@
