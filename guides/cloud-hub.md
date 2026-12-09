---
title: "Cloud and Hub"
nav_order: 14
parent: "Guides"
---

# Aouda Cloud, Hub, and Deployment

{: .warning }
**Replication is not supported in any release of Aouda yet.** A replica cannot catch up after a disconnect, keeps streamed rows only in memory, and a primary's election and failover are not proven; run one node per database and protect data with [backups](backup.md). This page describes the code as it stands.

_Domain: Server CLI, Docker, Kubernetes, Aouda Hub, Managed Cloud_
_Status: MVP Complete + P34 Distribution (2026-06-23)_
_Primary Phases: P16, P34_
_Repos: `aouda` (server), `aouda-hub` (Hub backend), `aouda-studio` (web console)_

---

## 1) What This Covers

This document describes how Aouda is deployed, distributed, and managed at the infrastructure level:

- **Server CLI** — how to start and configure Aouda from the command line
- **Docker** — official container images and Compose configurations
- **Kubernetes** — Helm chart (single node supported; see the note at the top)
- **Aouda Hub** — central management platform (accounts, orgs, server registry)
- **Managed Cloud** — control plane and K8s operator for automated cluster lifecycle

---

## 2) Start Here

| I want to... | Go to |
|---|---|
| Run Aouda locally for development | §3 Server CLI — `aouda start` |
| Install Aouda interactively (no CLI knowledge) | §3.1 Aouda.Setup Installer |
| Run Aouda in Docker | §4 Docker |
| Deploy to Kubernetes (single node) | §5 Kubernetes Helm Chart |
| Manage servers across a team | §6 Aouda Hub |
| Provision managed clusters | §7 Managed Cloud |
| Configure CORS for Studio or browser access | §8 Server Admin APIs — CORS |

---

## 3) Server CLI

The Aouda server binary is a single executable supporting subcommand dispatch.

### Commands

| Command | Purpose | Key Options |
|---------|---------|-------------|
| `aouda start` | Production server with persistent storage | `--data-dir <path>`, `--bind <ip:port>`, `--port <port>` ((**Replication-Build-2, next train**) `--join` and `--role` are removed: a set is configured, `SETTING_REMOVED`) |
| `aouda stop` | Gracefully stop a locally-running server | `--server <url>`, `--force` |
| `aouda reload` | (**BL-1427, 0.14.0**) Re-read a running server's declaration (databases, schema, roles and principals) and converge it without a restart; exit `0` nothing to change, `2` applied changes, `1` refused or partial | `--server <url>`, `--key-file <path>` / `--key-env <name>` (a server key; `--key` is refused), `--json` |
| `aouda version` | Print version and exit | — |
| `aouda databases <subcommand>` | Database administration | `list`, `get`, `create`, `drop` (each with `--server`, `--name`, `--token`) |
| `aouda schema <subcommand>` | Schema management | `diff`, `apply`, `export`, `validate`, `history` |
| `aouda plan` | Check what `aouda start` would refuse, offline, every problem at once (**BL-1463, 0.14.0**) | the same arguments as `aouda start`, `--skip-secrets`, `--json` |
| `aouda init` | First-run server admin bootstrap | `--server <url>`, `--admin-email`, `--admin-password-file`/`--admin-password-stdin` |
| `aouda bulk-load` | Bulk-load rows into multiple tables atomically | `--tables <list>`, `--file <path>`, `--server`, `--database` |
| `aouda table bulk-load` | Bulk-load rows into a single table | `<table>`, `--file <path>`, `--server`, `--database` |

### Production Mode (`aouda start`)

```bash
aouda start --data-dir ./data --bind 0.0.0.0:5000
```

- Persistent storage to `--data-dir` (default: current directory)
- Bind address supports IP literals only (e.g. `0.0.0.0:5000`, `127.0.0.1:5000`)
- Configuration via environment variables (`AOUDA_*`) or config files
- `--port` forwarded to existing ASP.NET Core configuration system

### Development Mode

`aouda dev` is not a shipped command. For local development with ephemeral data, use `aouda start` with a temporary directory:

```bash
aouda start --data-dir /tmp/aouda-dev --bind 127.0.0.1:5000
```

This gives fast startup with persistent-across-restarts behavior. For a fully ephemeral (no retained files) experience, delete the data directory between runs.

### CLI-to-Config Mapping

| CLI Flag | Config Key | Environment Variable |
|----------|-----------|---------------------|
| `--data-dir` | `Aouda:DataPath` | `AOUDA_DATAPATH`, `AOUDA_DATA_PATH` (alias) |
| `--bind` | `Aouda:Bind` | `AOUDA_BIND` |
| `--port` | `Aouda:Port` | `AOUDA_PORT` |
| `--role` | `Aouda:Role` | `AOUDA_ROLE` — (**Replication-Build-2, next train**) removed, refused at start (`SETTING_REMOVED`) |
| `--join` | `Aouda:Join` | `AOUDA_JOIN` — (**Replication-Build-2, next train**) removed, refused at start (`SETTING_REMOVED`) |

### Cluster bootstrap

(**Replication-Build-2, next train**) **Membership is static**: `--join` and `--role` are removed and refuse the start (`SETTING_REMOVED`).
A set is configured, identically on every member, in `Aouda:ReplicaSet` — `Name`, `Members`, and `TieBreaker:Arbiter` when one member is the
set's arbiter — plus each node's own `ThisNode:Address`, `Tls` and `ListenAddress`; the [replication guide](replication.md) has the settings.
A set is changed by changing that configuration on every member and restarting them. Two data members and an arbiter, as environment
variables (one host each; the certificates from `aouda replication certs --member … --out <dir>`):

```bash
# On every member: the set, named the same way everywhere.
export AOUDA_REPLICASET__NAME=orders-set
export AOUDA_REPLICASET__MEMBERS__0=db-a.example.net:5433
export AOUDA_REPLICASET__MEMBERS__1=db-b.example.net:5433
export AOUDA_REPLICASET__MEMBERS__2=arbiter.example.net:5433
export AOUDA_REPLICASET__TIEBREAKER__ARBITER=arbiter.example.net:5433

# On each member: itself, its certificate, the listen address.
export AOUDA_REPLICASET__THISNODE__ADDRESS=db-a.example.net:5433      # db-b… on the second, arbiter… on the arbiter
export AOUDA_REPLICASET__LISTENADDRESS=0.0.0.0
export AOUDA_REPLICASET__TLS__CERTFILE=/etc/aouda/tls/node.crt
export AOUDA_REPLICASET__TLS__PRIVATEKEYFILE=/etc/aouda/tls/node.key
export AOUDA_REPLICASET__TLS__CAFILE=/etc/aouda/tls/ca.crt
aouda start --data-dir /var/lib/aouda --bind 0.0.0.0:5000
```

The arbiter is an `aouda` server like the others: it votes and sends heartbeats, keeps its election state in its data directory, holds no data
and never becomes primary. Run exactly one, on a host of its own (**Replication-Build-2, next train**; the
[replication guide](replication.md#the-tie-breaker) says what each shape survives).

### 3.1 Aouda.Setup Installer

`Aouda.Setup` is a zero-dependency, single-binary console app for first-time interactive installs. It replaces the expert-only PowerShell/bash install scripts (`scripts/install-aouda.ps1` / `install-aouda.sh`) with a double-click experience.

**When to use:**
- First-time installation by a developer or end user who doesn't want to work with CLI flags
- Setting up Windows Service or systemd on a new machine interactively
Access is a principal's statements. The credential is an `aouda_` key or a session; `GET /api/auth/whoami` names the principal (**BL-1464, 0.16.0**).

**How it works:**

1. Place `Aouda.Setup.exe` (Windows) or `Aouda.Setup` (Linux) alongside `Aouda.Server.exe` / `Aouda.Server` in the release archive.
2. Double-click or run `sudo ./Aouda.Setup`. Answer five prompts (install mode, port, directories, admin email, admin password — all have defaults).
Access is a principal's statements. The credential is an `aouda_` key or a session; `GET /api/auth/whoami` names the principal (**BL-1464, 0.16.0**).

See the [Studio guide §12](studio.md#12-aoudasetup-installer) and [Server configuration](server-configuration.md) for the full interactive prompt sequence, service registration details, and configuration precedence.

**Existing scripts are preserved:** `scripts/install-aouda.ps1` and `scripts/install-aouda.sh` are unchanged and remain the tool of choice for CI/CD pipelines and scripted deployments.

---

## 4) Docker

### Server Image

```bash
docker run -p 5000:5000 -v aouda-data:/data ghcr.io/aoudadb/aouda-server
```

- Base: `mcr.microsoft.com/dotnet/aspnet:10.0-alpine` (**BL-739, 0.2.0**; `8.0-alpine` before)
- Exposes port 5000
- Data volume at `/data`
- Environment variable `AOUDA_DATA_PATH=/data` set by default (alias for `AOUDA_DATAPATH` — see [Server configuration](server-configuration.md#21-environment-variable-naming-aouda_))

### Studio Image

```bash
docker run -p 3000:3000 -e AOUDA_STUDIO_DEFAULT_SERVER=http://aouda:5000 aouda/studio
```

- Base: Node 20 Alpine with Next.js standalone build
- No external CDN dependencies (fully self-contained)
- Configurable via environment variables

### Studio Environment Variables

| Variable | Purpose | Default |
|----------|---------|---------|
| `AOUDA_STUDIO_DEFAULT_SERVER` | Default Aouda server URL | — |
| `AOUDA_STUDIO_HUB_URL` | Hub API URL (enables Hub mode) | — |
| `AOUDA_STUDIO_THEME` | UI theme | `system` |
| `AOUDA_STUDIO_CONFIG_PATH` | Path to `aouda-studio.config.json` | `./aouda-studio.config.json` |

### Docker Compose — Single Node

`docker-compose.yml` provides Aouda server + Studio:

```bash
docker compose up
```

- Aouda at `http://localhost:5000`
- Studio at `http://localhost:3000`

The compose file takes one declaration: an operator in a declaration file, `aouda.json` next to the compose file with its volume line uncommented, and `AOUDA_DECLARATION=/etc/aouda/aouda.json` plus, for a first admin seeded from `{ "password": { "env": "AOUDA_ADMIN_PASSWORD" } }`, `AOUDA_ADMIN_PASSWORD=<something long>` in `.env` (**BL-1464, 0.16.0**; a key-only operator needs no human admin), or, for a throwaway, `AOUDA_DEV_ADMIN=true docker compose up` (**BL-1423, 0.12.0**; the line to read is the `AOUDA-DEV-ADMIN` line of `docker compose logs aouda`). With none, the server waits in setup mode and `/ready` answers `503 setup_required`. The old `AOUDA_SERVER_KEY`, `AOUDA_ROOT_EMAIL` and `AOUDA_ROOT_PASSWORD` are no longer passed. See [Docker](../deployment/docker.md#compose).
- Named volume for persistent data

### Docker Compose — Cluster

`docker-compose.cluster.yml` is an example of the topology the code supports, not a deployment to run: replication is not supported, so run one node. It lays out two data members, their arbiter (the witness) and Studio (**Replication-Build-2, next train**; before, three data members and a witness that was no member):

```bash
docker compose -f docker-compose.cluster.yml up
```

- Two data members (`aouda-primary`, `aouda-replica1`) and the witness `aouda-witness`, named set-wide by every member as the arbiter (`AOUDA_REPLICASET__TIEBREAKER__ARBITER`), with a volume of its own
- Replication settings passed as environment variables
- Studio pre-configured to connect to primary

---

## 5) Kubernetes Helm Chart

### Quick Start

```bash
helm install aouda charts/aouda-cluster
```

### Chart: `charts/aouda-cluster/`

| Resource | Purpose |
|----------|---------|
| StatefulSet | Aouda data nodes with stable DNS names |
| Headless Service | Stable pod DNS for inter-node communication |
| Client Service | External access to Aouda |
| ConfigMap | Shared configuration |
| PVCs | Per-node persistent storage |

### Standalone Mode (1 Node)

```yaml
# values.yaml
replicaCount: 1
```

No replication environment variables set. Single-node standalone operation.

### Cluster Mode (3+ Nodes)

Chart reference only: `replicaCount > 1` is not supported, so keep `replicaCount: 1`.

```yaml
# values.yaml
replicaCount: 3
```

With `replicaCount > 1` the chart renders these replication settings:
- `AOUDA_REPLICASET__NAME` set from chart
- `AOUDA_REPLICASET__MEMBERS__0..N-1` enumerated for all pods
- `AOUDA_REPLICASET__THISNODE__ADDRESS` uses `$(POD_NAME)` downward-API substitution
- `AOUDA_REPLICASET__REPLICATIONPORT` configured per chart values

### Witness Node

```yaml
# values.yaml
witness:
  enabled: true
```

(**Replication-Build-2, next train**) The witness is the set's arbiter: a one-replica **StatefulSet** with a small persistent volume
(`witness.persistence.size`, default `1Gi`) for its election state, and a dedicated ClusterIP Service whose name is its member address. Every
data pod names it as a member and as `AOUDA_REPLICASET__TIEBREAKER__ARBITER`. It is never a Deployment: a Deployment's rolling update starts the
new pod before the old one is gone, and two arbiters answering as one member can grant two candidates the same term. The chart refuses
`witness.enabled` unless `replicaCount` is even (2, 4, …), as every member would refuse that shape at start. Before this train: a Deployment on
an `emptyDir`.

### Studio in Helm

```yaml
# values.yaml
studio:
  enabled: true
```

Creates Studio Deployment + Service. Auto-configured `AOUDA_STUDIO_DEFAULT_SERVER` pointing to Aouda headless service.

### Probes

| Probe | Path | Purpose |
|-------|------|---------|
| Startup | `/startup` | 200 when initialization complete, 503 during startup |
| Liveness | `/health` | 200 when the process is running. Not “ready for traffic or schema apply”. |
| Readiness | `/ready` | 200 when catalog + WAL are healthy. Does not fail for a `Creating`/`Dropping` operator DB. |
| Per-database | `GET /api/databases/{name}` | 200 + `state=Active` before schema apply. 404 while `Dropping`. |
| Detailed | `/health/detailed` | Per-component and per-database `state` (admin listener) |

### Key `values.yaml` Settings

| Key | Default | Purpose |
|-----|---------|---------|
| `replicaCount` | 1 | Number of data nodes |
| `image.repository` | `ghcr.io/aoudadb/aouda-server` | Server image |
| `persistence.size` | `10Gi` | PVC size per node |
| `resources.limits.memory` | `2Gi` | Memory limit |
| `witness.enabled` | `false` | Enable the witness (the set's arbiter; with an even `replicaCount`) |
| `witness.persistence.size` | `1Gi` | The witness's PVC (**Replication-Build-2, next train**) |
| `studio.enabled` | `false` | Enable Studio deployment |
| `probes.readiness.failureThreshold` | `3` | Readiness probe tolerance |

### CI Validation

`.github/workflows/helm-chart-validation.yml` validates lint + template rendering for default/studio/witness/both scenarios.

Full documentation: `docs/dev/Kubernetes-Helm-Deployment-Guide.md`.

---

## 6) Aouda Hub

### What Hub Provides

Aouda Hub (`hub.aouda.com`) is a central management platform for teams:

- **User accounts**: email/password registration, JWT authentication
- **Organizations**: team management with roles (owner, admin, member, viewer)
- **Server registry**: register Aouda servers, connection testing, credential vault
- **Cloud projects**: managed cluster provisioning (see §7)

### Architecture

Hub uses Aouda as its own database (self-hosting). It is an ASP.NET Core web API.

**Browser-direct architecture**: Studio SPA runs in the user's browser and connects directly to Aouda servers for data operations. Hub serves metadata only (accounts, server list). Hub never stores or proxies customer data.

### Hub API Surface

| Area | Endpoints | Purpose |
|------|-----------|---------|
| Auth | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/refresh`, `GET /api/auth/me`, `POST /api/auth/logout` | User authentication |
| Organizations | `POST /api/organizations`, `GET /api/organizations`, `POST /api/organizations/{id}/members` | Org management |
| Servers | `POST /api/servers`, `GET /api/servers`, `GET /api/servers/{id}/credential`, `PUT /api/servers/{id}/credential` | Server registry + credential vault |
| Cloud | `POST /api/projects`, `GET /api/projects`, `POST /api/projects/{id}/clusters`, etc. | Managed clusters (§7) |

### Studio Integration Modes

| Mode | Configuration | Behavior |
|------|--------------|----------|
| Direct | `NEXT_PUBLIC_AOUDA_URL=http://localhost:5000` | Connects to single server, no Hub needed |
| Hub | `NEXT_PUBLIC_HUB_URL=https://hub.aouda.com` | Login to Hub, browse registered servers, switch between them |

### Credential Vault

Server credentials (API keys, passwords) stored encrypted in Hub, accessible only to org members. Credential flow:
1. User selects server in Studio
2. Studio checks server health and detects auth requirement
3. If stored credential exists in vault → auto-apply
4. If not → prompt user, offer "Save to Hub" option

### Offline/Air-gapped Operation

- `aouda-studio.config.json` provides server connections when Hub is unreachable
- Studio Docker image works fully offline (no external resource loading)
- Aouda servers function fully when Hub is unreachable (Hub is management plane, not data path)

### Hub Configuration

Environment variables with `AOUDA_HUB_` prefix:
- `AOUDA_HUB_AOUDA_URL` — backing Aouda instance URL (**admin listener**, not the data-plane bind). JWKS works on both; Hub data/admin calls 404 on the data-plane. See [Direct client access](direct-client-access.md#studio-and-hub).
Access is a principal's statements. The credential is an `aouda_` key or a session; `GET /api/auth/whoami` names the principal (**BL-1464, 0.16.0**).
- `AOUDA_HUB_K8S_ENABLED` — enable K8s provisioner (default: false)

---

## 7) Managed Cloud Foundation

### Control Plane

The control plane is a module within Hub that manages cloud project and cluster lifecycle:

- **Projects**: scoped to organizations, CRUD with membership authorization
- **Managed clusters**: async provisioning state machine

### Cluster Lifecycle States

```
pending → provisioning → running → scaling → deprovisioning → deleted
```

All mutating cluster operations return HTTP 202 (accepted, async). Cluster events are recorded with timestamps.

### AoudaCluster CRD

Kubernetes Custom Resource Definition (`aouda.dev/v1/AoudaCluster`):

```yaml
apiVersion: aouda.dev/v1
kind: AoudaCluster
metadata:
  name: my-cluster
spec:
  nodes: 3
  storageSizeGb: 50
  memoryBudgetGb: 4
  witness:
    enabled: true
  image:
    tag: "latest"
```

Status subresource reports phase, ready replicas, endpoint, and observed generation.

### K8s Operator

Go-based controller-runtime operator that reconciles `AoudaCluster` CRD objects:

- Creates/manages StatefulSet, headless Service, client Service
- Owner references with `BlockOwnerDeletion` for garbage collection
- Finalizer lifecycle for clean deletion
- Witness management (add/remove on spec changes) — (**Replication-Build-2, next train**) the witness is the set's arbiter: one instance per set, never two at once, on a persistent volume (a one-replica `StatefulSet`, as the Helm chart runs it)
- Standalone mode detection (1 node = no replication env vars)
- Status phase transitions (Provisioning → Running)

### Hub K8s Provisioner

`IClusterProvisioner` interface with two implementations:
- `StubClusterProvisioner` — development/testing (instant transitions)
- `KubernetesClusterProvisioner` — creates/updates/deletes AoudaCluster CRD objects via `KubernetesClient`

Conditional registration: `AOUDA_HUB_K8S_ENABLED=true` enables the K8s provisioner.

---

## 8) Server Admin APIs

All management APIs are under the `/admin/` prefix, separated from data APIs under `/api/`.

### API Summary

| Area | Prefix | Endpoints |
|------|--------|-----------|
| Cluster | `/admin/cluster/` | `POST promote`, `POST failover`, `GET config` (**Replication-Build-2, next train**: `POST join`, `DELETE leave` and `POST drain/{nodeAddress}` answer `404`, `PATCH config` `405` — membership is static) |
| Backup | `/admin/backup/` | `POST trigger`, `GET list`, `POST restore/{id}`, `GET schedule`, `PUT schedule` |
| Config | `/admin/config` | get, patch, schema |
| Capabilities | `/admin/capabilities` | server capabilities discovery |
| Node | `/admin/node` | node info, logs, log streaming (SSE) |

### Authentication

When a server auth database is configured, all admin endpoints require a bearer token (server auth scope). When no auth database is configured, admin endpoints pass through (same graceful behavior as all other endpoints).

Access is a principal's statements. The credential is an `aouda_` key or a session; `GET /api/auth/whoami` names the principal (**BL-1464, 0.16.0**).

### Cluster API Examples

(**Replication-Build-2, next train**) Membership is static: a replica set is `Aouda:ReplicaSet`, identical on every member, so there is no
join, leave or drain, and the configuration is read only (`POST join`, `DELETE leave` and `POST drain/{nodeAddress}` answer `404`,
`PATCH config` `405`). A membership change is a configuration change and a restart of every member ([Replication](replication.md)).

```bash
# Get cluster config (as the node runs it)
curl -s http://localhost:5000/admin/cluster/config \
     -H "Authorization: Bearer $AOUDA_KEY"
# → 200 + { "mode": "cluster", "replicaSetName": "prod-rs", ... }

# The planned switchover, on the primary: its writes stop, it waits for a replica to hold every database's end, then steps down
curl -s -X POST http://localhost:5000/admin/cluster/failover \
     -H "Authorization: Bearer $AOUDA_KEY"
# → 200 + { "term": 4, "message": "This node stepped down from term 4; its replica holds every database's end and stands for the next term." }
# → 409 STEP_DOWN_REFUSED, details.reason "not primary", "replica behind" or "check failed"; details.writable says whether it still takes writes

# Promote this member (an ordinary election started on it). A set of two data-bearing members with no tie-breaker:
# name the other member, stopped or cut off from its clients, as "down".
curl -s -X POST http://localhost:5000/admin/cluster/promote \
     -H "Authorization: Bearer $AOUDA_KEY" \
     -H "Content-Type: application/json" \
     -d '{"down":"node2:5433"}'
# → 200 + { "term": 5, "databases": [ ... ], "message": "..." }
# → 409 PROMOTE_REFUSED, details.reason as the HTTP API reference lists them (nothing changed)
```

`$AOUDA_KEY` is an `aouda_` key (or a session) of a principal allowed to manage the server; `GET /api/auth/whoami` names the principal.

### Backup API Examples

```bash
# Trigger an immediate backup
curl -s -X POST http://localhost:5000/admin/backup/trigger \
     -H "Content-Type: application/json" \
# an aouda_ key or a session. GET /api/auth/whoami names the principal.
     -d '{"incremental":true}'
# → 202 + { "backupId": "...", "totalBytes": 1048576, "newBytes": 65536, ... }

# List available backups
curl -s http://localhost:5000/admin/backup/list \
# an aouda_ key or a session. GET /api/auth/whoami names the principal.
# → 200 + { "backups": [ { "backupId": "...", "createdUtc": "...", ... } ] }

# Restore from a backup
curl -s -X POST http://localhost:5000/admin/backup/restore/<backupId> \
# an aouda_ key or a session. GET /api/auth/whoami names the principal.
# → 200 + { "backupId": "...", "filesRestored": 42, "integrityVerified": true, ... }

# Get backup schedule
curl -s http://localhost:5000/admin/backup/schedule \
# an aouda_ key or a session. GET /api/auth/whoami names the principal.
# → 200 + { "cronExpression": null, "incremental": true }

# Set backup schedule (daily at 02:00)
curl -s -X PUT http://localhost:5000/admin/backup/schedule \
     -H "Content-Type: application/json" \
# an aouda_ key or a session. GET /api/auth/whoami names the principal.
     -d '{"cronExpression":"0 2 * * *","incremental":true}'
```

TypeScript client examples:

```typescript
import { createAoudaClient } from "@aouda/client";

const client = createAoudaClient({
  serverUrl: "http://localhost:5000",
  database: "appdb",
// client.whoami() — apiKey is an aouda_ key, or session, never both.
});

// Cluster management
await client.admin.cluster.join({ primaryAddress: "192.168.1.10:5000", replicaSetName: "prod-rs" });
const config = await client.admin.cluster.getConfig();
await client.admin.cluster.patchConfig({ heartbeatIntervalMs: 3000 });
await client.admin.cluster.failover();
await client.admin.cluster.leave();

// Backup management
const result = await client.admin.backup.trigger({ incremental: true });
const list = await client.admin.backup.list();
const restored = await client.admin.backup.restore(list.backups[0].backupId);
const schedule = await client.admin.backup.getSchedule();
await client.admin.backup.setSchedule({ cronExpression: "0 2 * * *", incremental: true });
```

.NET client examples:

```csharp
using Aouda.Client;
using Aouda.Client.Admin;

await using var client = new AoudaClient(new AoudaClientOptions
{
    ServerUrl = "http://localhost:5000",
    DatabaseName = "appdb",
// WhoAmIAsync() — an aouda_ key (AoudaCredential.Key) or a session.
});

// Backup management
var result = await client.Backup.TriggerAsync(new TriggerBackupRequest(Incremental: true));
Console.WriteLine($"Backup {result.BackupId}: {result.NewBytes} new bytes");

var list = await client.Backup.ListAsync();
foreach (var b in list.Backups)
    Console.WriteLine($"  {b.BackupId}  {b.CreatedUtc:u}  {b.TotalBytes / 1024} KB");

var restored = await client.Backup.RestoreAsync(list.Backups[0].BackupId);
Console.WriteLine($"Restored {restored.FilesRestored} files in {restored.DurationSeconds:F1}s");

var schedule = await client.Backup.GetScheduleAsync();
await client.Backup.SetScheduleAsync(schedule with { CronExpression = "0 2 * * *" });
```

### CORS

**Default allowed origins (nothing configured):** `https://hub.aouda.com` and `https://studio.aouda.com`.

`http://localhost:3000` is **no longer** in the defaults as of P34. Localhost must be added explicitly.

| Configuration | Behavior |
|---|---|
| Nothing set | Allows `https://hub.aouda.com` + `https://studio.aouda.com` |
| `AOUDA_CORS_ORIGINS=...` | **Replaces** all defaults — must include every origin needed |
| `AOUDA_STUDIO_ORIGIN=http://localhost:3000` | **Appends** one origin to defaults without replacing them |

**Adding localhost to defaults (local Studio dev):**

```bash
# Option A: append via AOUDA_STUDIO_ORIGIN (keeps studio.aouda.com + hub.aouda.com in defaults)
AOUDA_STUDIO_ORIGIN=http://localhost:3000

# Option B: full override via AOUDA_CORS_ORIGINS (must list every origin)
AOUDA_CORS_ORIGINS=https://studio.aouda.com,https://hub.aouda.com,http://localhost:3000
```

**Optional appsettings.json example (local dev — prefer env vars in production):**

See [Server configuration](server-configuration.md) for precedence vs `AOUDA_CORS_ORIGINS`.

```json
{
  "Aouda": {
    "CorsOrigins": "https://studio.aouda.com,https://hub.aouda.com,http://localhost:3000,http://127.0.0.1:3000"
  }
}
```

**Important pitfall:** If `AOUDA_CORS_ORIGINS` / `Aouda:CorsOrigins` is set and omits `https://studio.aouda.com`, browsers at the hosted Studio (`studio.aouda.com`) cannot call your server — CORS preflight fails. Always include every browser origin you need in the override list.

---

## 9) Defaults and Zero-Config Behavior

| Scenario | What Happens |
|----------|-------------|
| `docker run ghcr.io/aoudadb/aouda-server` | Single-node server, port 5000, data at `/data`, no auth, CORS allows Hub + `studio.aouda.com` (not localhost) |
| `aouda start` (temp data dir) | Ephemeral data path, schema inference, auth via API |
| `aouda start` | Persistent storage in current directory, port 5000 |
| Hub unreachable | Servers continue operating normally, Studio direct-mode works |
| No backup schedule | No scheduled backups; manual trigger via API/Studio available |
| Single replica in Helm | Standalone mode, no replication env vars |
| 3 replicas in Helm | Renders replication settings; not supported, keep one replica |

---

## 10) Differentiators

| Capability | Aouda | Traditional |
|------------|-------|-------------|
| Single binary | `aouda start` in one binary | Separate CLI tools, agents, config generators |
| Self-hosting Hub | Hub uses Aouda as its own database | Separate management database required |
| Browser-direct | Studio connects directly to servers; Hub never proxies data | Management plane often proxies all traffic |
| AI-manageable | All admin APIs idempotent, JSON schema documented, MCP tool definitions shipped in client SDK | Manual runbooks, ad-hoc scripts |

---

## 11) Phase Coverage Matrix

| Phase | Delivered | Evidence |
|-------|----------|---------|
| P16 Epic A | CLI, Docker, cluster APIs, backup APIs, config APIs, capabilities, node info, witness, CORS, status page, server admin keys | `docs/tasks/P16/P16-SA1-CLI-Command-Layer.md` through `P16-SA5-Config-Capabilities-Node-Info.md`, `P16-SA3b-Server-Admin-Auth.md` |
| P16 Epic B | Hub backend, auth, orgs, server registry, Studio Hub integration, Docker images, deployment | `aouda-hub/docs/tasks/P16-SB1-Hub-Backend-And-Auth.md` through `P16-SB5-Deploy-Hub-And-License-Tracking.md`; `aouda-studio/docs/tasks/P16-SB3-Studio-Hub-Integration.md`, `P16-SB4-Studio-Docker-Config-Offline.md` |
| P16 Epic E | Helm chart, probes, Studio Helm, K8s docs, witness in Helm | `docs/tasks/P16/P16-SE1-Helm-Chart-And-Probes.md`, `P16-SE2-Helm-Studio-Docs-And-Witness.md` |
| P16 Epic F | Control plane, CRD, operator, K8s provisioner | `aouda-hub/docs/tasks/P16-SF1-Control-Plane-Service.md`, `P16-SF2-CRD-And-Operator.md`, `P16-SF3-Provider-Studio-Backup-And-Upgrade.md` |
| P34 | CORS updated (`studio.aouda.com` in defaults, localhost removed), `AOUDA_STUDIO_ORIGIN` config key, `GET /_studio/config` endpoint, Aouda.Setup cross-platform installer, Vercel deploy config | `aouda/docs/tasks/P34/P34-COMPLETION.md` |

---

## 12) Deferred Items

| Item | When to Implement |
|------|-------------------|
| Embedded Studio in server binary | P35+ — air-gapped / offline; Firefox localhost support |
| Windows MSI / NSIS installer | When Windows-native distribution demand exists (P34 ships `.exe` console app) |
| macOS `.app` bundle / launchd support | When macOS-native install demand exists |
| Auto-update / in-place upgrade of installed server | Version management TBD |
| Billing/payment integration | When commercial offering launches |
| Multi-cloud provider interface beyond K8s | When non-K8s deployment targets emerge |
| S3/Azure/GCS backup providers (full implementation) | Seam exists; implement when cloud storage integration needed |
| `aouda backup create/list/restore` CLI subcommands | CLI wrapping of backup REST APIs |
