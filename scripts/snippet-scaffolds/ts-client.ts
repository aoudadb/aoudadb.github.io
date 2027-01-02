import * as aouda from "@aouda/client";

const client = aouda.createAoudaClient({
  serverUrl: "http://localhost:5433",
  database: "myapp",
  apiKey: process.env.AOUDA_TOKEN,
});
await client.connect();

// @@BLOCK@@
