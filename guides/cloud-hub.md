---
title: "Cloud and Hub"
nav_order: 14
parent: "Guides"
---

# Aouda Cloud, Hub, and Deployment

{: .warning }
**Replication is not supported in any release of Aouda yet.** A replica cannot catch up after a disconnect, keeps streamed rows only in memory, and a primary's election and failover are not proven; run one node per database and protect data with [backups](backup.md). This page describes the code as it stands.

_Domain: Server CLI, Docker, Kubernetes, Aouda Hub, Managed Cloud_
_Status: server CLI, Docker and Helm as released; Hub on the principals model (**Hub-1, next train**); managed cloud not available_
_Primary Phases: P16, P34, Hub-1_
_Repos: `aouda` (server), `aouda-hub` (Hub backend), `aouda-studio` (web console)_

---

## 1) What This Covers

This document describes how Aouda is deployed, distributed, and managed at the infrastructure level:

- **Server CLI** — how to start and configure Aouda from the command line
- **Docker** — official container images and Compose configurations
- **Kubernetes** — Helm chart (single node supported; see the note at the top)
- **Aouda Hub** — organisations, a registry of the servers a team runs, and the identity token that opens them from Studio (**Hub-1, next train**)
- **Managed Cloud** — not available; what exists is a preview of a control plane

---

## 2) Start Here

| I want to... | Go to |
|---|---|
| Run Aouda locally for development | §3 Server CLI — `aouda start` |
| Install Aouda interactively (no CLI knowledge) | §3.1 Aouda.Setup Installer |
| Run Aouda in Docker | §4 Docker |
| Deploy to Kubernetes (single node) | §5 Kubernetes Helm Chart |
| Use Hub: sign up, organisations, register a server, open it from Studio | §6.2 Using Hub |
| Let a team come into my server through Hub | §6.3 Letting Hub's users into your server |
| Host Hub | §6.4 Hosting Hub |
| Provision managed clusters | §7 Managed Cloud (not available) |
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

**How it works:**

1. Place `Aouda.Setup.exe` (Windows) or `Aouda.Setup` (Linux) alongside `Aouda.Server.exe` / `Aouda.Server` in the release archive.
2. Double-click or run `sudo ./Aouda.Setup`. Answer five prompts (install mode, port, directories, admin email, admin password — all have defaults).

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
docker run -p 3000:3000 -e AOUDA_STUDIO_DEFAULT_SERVER=http://aouda:5000 ghcr.io/aoudadb/aouda-studio
```

- Base: Node 22 Alpine with Next.js standalone build
- Private like the server's image: `docker login ghcr.io` first (`aouda/studio`, the name older pages carried, was never published)
- Built without `NEXT_PUBLIC_HUB_URL`, so it is the direct mode; a Studio for Hub is built with that variable ([§6.4](#64-hosting-hub))
- No external CDN dependencies (fully self-contained)
- Configurable via environment variables

### Studio Environment Variables

| Variable | Purpose | Default |
|----------|---------|---------|
| `AOUDA_STUDIO_DEFAULT_SERVER` | Default Aouda server URL | — |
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

## 6) Aouda Hub (**Hub-1, next train**) {#aouda-hub}

Aouda Hub is where a team keeps **who belongs to which organisation** and **which Aouda servers the organisation runs**, and the
issuer that lets [Studio](studio.md#9-hub-integration) open any of those servers after one sign-in. It is itself an Aouda application: its users and its tables live on
its own Aouda server. **Hub holds no key, password or session of any server it lists, and its backend never contacts one.**

{: .note }
Hub as this page describes it is built and not released (**Hub-1, next train**). The image `ghcr.io/aoudadb/aouda-hub` is not published
yet; the compose profile in the `aouda-hub` repository builds it from source. The "No Hub" way of working, Studio or any client talking to a
server directly, needs none of this and is unchanged.

| I am… | Read |
|---|---|
| a person who wants to sign up, join an organisation, register a server or open one from Studio | [6.2 Using Hub](#62-using-hub) |
| the operator of a server, and want a team to come in through Hub | [6.3 Letting Hub's users into your server](#63-letting-hubs-users-into-your-server) |
| setting Hub itself up, or running it | [6.4 Hosting Hub](#64-hosting-hub) |
| looking up a route, a refusal or a setting | [6.5 Reference](#65-reference) |
| coming from the Hub that kept server credentials | [6.6 What changed](#66-what-changed-from-the-earlier-hub) |

### 6.1 What Hub does, and what it never does

- **A directory.** Organisations, their members and roles, invitations, and a registry of servers: a name, tags, an address and an
  *audience* for each. Every change is an audit row.
- **An issuer.** For a signed-in member of the organisation that registered a server, Hub signs an **identity token** (ES256, five
  minutes, one audience). Studio hands it to *that server*, which exchanges it at `POST /api/auth/oidc/token` for a session of its own. The
  server's own policy decides what the session may do; a Hub role is only a claim the server may read.
- **Browser-direct.** Studio talks to Hub for metadata and to each server for everything else. Hub never proxies, caches or sees a
  customer's data, and no Hub route takes a URL or a server id and makes a request to it. There is no health check and no reachability
  test: whether a server trusts Hub shows only in the browser, when it is opened.
- **No customer secret.** A registration is an address and an audience. The credential vault of the earlier Hub is gone; nothing a server
  gave Hub, because it gave Hub nothing, can open it. Hub's own secrets are its signing key and its backend's key to its own server
  ([6.4](#64-hosting-hub)).
- **One identity model.** Hub's users are *principals* of Hub's own auth database `hubauth` (they sign up there, with a password and a
  second factor), Hub's backend is a declared principal `hubauth/hub-api` with a [derived key](../auth/credentials.md#derived-keys), and the
  identity token is an external issuer's token like a GitHub Actions one ([credentials](../auth/credentials.md#oidc)). Hub has no token of
  its own that any server accepts as a credential.

### 6.2 Using Hub

1. **Sign up** in Studio built for Hub (it opens on `/login`) with an e-mail address and a password. Hub's *server* takes them, on its
   own sign-up route; Hub's backend never sees a password.
2. **Enrol a second factor.** Every Hub user has one: there is no setting and no exemption. Studio takes a new account straight to enrolling
   an authenticator app (TOTP); until it is verified every Hub route answers `403 HUB_MFA_REQUIRED`, which names the enrolment routes. A
   session counts as MFA only when it is `aal2` **and** the account holds an active factor, so an account that removes its last factor is
   sent back to enrolment. After a factor is verified Studio ends the account's other sessions, so an earlier session made without one
   cannot go on passing Hub's gate.
3. **Create an organisation** (a slug of 3 to 40 lower-case letters, digits and hyphens, and a name; you are its `owner`), or **accept an
   invitation**.
4. **Roles.** They decide actions in Hub only; on a customer's server a Hub role never decides anything by itself.

   | In Hub | `owner` | `admin` | `member` | `viewer` |
   |---|---|---|---|---|
   | See the organisation, its members and its registry; open a registered server | yes | yes | yes | yes |
   | Register a server, edit its display fields, delete it | yes | yes | | |
   | Invite, change the role of, or remove a `member` or `viewer` | yes | yes | | |
   | The same for an `admin` or an `owner`; rename or delete the organisation | yes | | | |

   An organisation keeps at least one `owner` (`409 HUB_LAST_OWNER`). Anyone may leave an organisation they are in.
5. **Invite someone.** An invitation is a single-use code of 256 random bits, shown **once**, valid for seven days; Hub stores only its
   SHA-256. Hub sends no mail: pass the code on yourself. Whoever is signed in and holds it can accept it, so give it to the person it is
   for. A wrong, used, revoked or expired code is one answer, `404 HUB_INVITATION_INVALID`. Membership is never granted by matching an e-mail
   address: a server does not prove that a signup principal owns the address it is named by.
6. **Register a server** (owner or admin): a name, optional description and tags (at most 32 of 64 characters), the server's `url` as your
   browser reaches it (its **admin** listener: `https://db.example.com:8443`), and optionally the `dataPlaneUrl`. Each is an `http` or
   `https` URL with no user information, query or fragment. Hub makes the registration's `id` and its **audience**, `hub:<id>`, and shows the
   [trust lines](#63-letting-hubs-users-into-your-server) to give the server's operator.

   **The address and the audience are fixed for the registration's life** (`400 HUB_REGISTRATION_ADDRESS_FIXED` on an edit). A server that
   moves is a *new* registration with a new audience, and its operator updates the trust. Otherwise an administrator who edited the address
   of a trusted registration to a host they run would receive every member's tokens for the trusted audience. Name, description and tags stay
   editable.
7. **Open a server** from the switcher. Studio asks Hub for an identity token (a mint, at most 30 a minute per user; `429 HUB_RATE_LIMITED`
   with `Retry-After`), sends it only to the address Hub returned with it, exchanges it there, and keeps the resulting session of *that
   server* in memory. About a minute before it ends Studio repeats the two steps; there is no refresh token, Hub's answer is the renewal.
   What each refusal at the server means is on the [Studio page](studio.md#opening-a-server).
8. **When Hub is down**, servers go on working. Sessions already exchanged run to their end, at most the identity token's lifetime (five
   minutes by default); after that anyone with
   another credential on the server (a key, a password) signs in directly, as in the "No Hub" way. A principal whose *only* credential is a
   Hub trust cannot, until Hub is back ([break-glass](#63-letting-hubs-users-into-your-server)).
9. **Your account.** `GET /api/me` answers who you are, whether you hold a factor and your organisations. `DELETE /api/me` deletes the account
   (not while you are the only owner of an organisation). An `owner` or an `admin` sees the organisation's whole audit; a `member` or a
   `viewer` sees only their own rows. The audit holds the token's `jti`, audience and expiry, never the token.

### 6.3 Letting Hub's users into your server

Trusting Hub is **your** decision, made on your server and ended on your server: Hub cannot grant itself access. The server fetches Hub's
discovery document and key set from Hub's issuer URL, accepts an identity token whose `iss`, `aud` and claims match a trust or a
`signup.oidc` entry **you** wrote, and gives the session the policy **you** wrote. Each registration's page in Studio, and the `trust`
member of its API answer, shows the issuer, the audience, the organisation, your own `sub` and the two lines below, ready to paste.

**What a token carries.** `iss` (Hub's issuer, byte for byte; no trailing `/`), `sub` (the user's principal id in Hub, a GUID, stable for
the account's life), `aud` (the registration's `hub:<id>`), `iat`, `exp` (five minutes by default, at most fifteen), `jti`, `org` (the
organisation's id), `org_role` (`owner`, `admin`, `member` or `viewer`), `aal` (always `aal2`: Hub mints only from an MFA session) and
`preferred_username` (the user's e-mail address as typed, **never verified**: display only). Trusts compare strings exactly, which is why
`aal` is a string you can pin. The session your server gives is its own: `aal1`, no refresh token, ending at the token's `exp` (at most an hour).

| | Named trust | Organisation sign-in (`signup.oidc`) |
|---|---|---|
| Lets in | one Hub user, as one principal **you** name | every member of the organisation you pin (and, if you pin `org_role`, only that role) |
| Where | any auth database, `_serverauth` included | an application auth database only; never `_serverauth` |
| What it can grant | whatever you give that principal, **administration included**. It is the only way a Hub user gets `manage`, and how operators come in | data access only: no `manage` (the built-in `admin` is refused too), and no unconditional access to a row-scoped table without `unrestricted` |
| The principal | yours, by name, in `aouda.json` or created in Studio | created on first use and keyed by issuer and subject, never adopted by name or e-mail; named `oidc-` and 16 characters |
| Revoke | remove the trust, or disable the principal | remove the entry, narrow it, or disable the principal (the next exchange makes it again if you only delete it) |

A named trust that matches a token wins over an entry: an operator you listed by name is that principal, not a new signup principal.

**A named trust**, on a principal of your own (this is what the line looks like once placed; Hub's own copy is the `oidc` array alone):

<!-- declaration-example: fragment /server -->
```json
{
  "principals": {
    "alice": {
      "roles": ["admin"],
      "credentials": {
        "oidc": [
          { "issuer": "https://hub.aouda.com",
            "audience": "hub:6f0c2a7e-1b3d-4c5e-9f70-2a4b6c8d0e12",
            "subject": "3d9a41f0-7c2e-4b8a-a1d6-5e0f9b2c7a44",
            "claims": { "org": "8a1d5e20-4f6b-4c3a-9e7d-1b2c3d4e5f60", "aal": "aal2" } }
        ]
      }
    }
  }
}
```

**Organisation sign-in**, on an application auth database. Hub's line names no roles; you add the ones you mean:

<!-- declaration-example: fragment /databases/app_auth -->
```json
{
  "kind": "auth",
  "signup": {
    "enabled": false,
    "oidc": [
      { "name": "hub-members",
        "issuer": "https://hub.aouda.com",
        "audience": "hub:6f0c2a7e-1b3d-4c5e-9f70-2a4b6c8d0e12",
        "claims": { "org": "8a1d5e20-4f6b-4c3a-9e7d-1b2c3d4e5f60" },
        "roles": ["reader"],
        "attributesFromClaims": { "hub_org": "org", "hub_role": "org_role" } }
    ]
  }
}
```

The exact members are in the [declaration reference](../reference/declaration.md#signupoidc) and the
[principals page](../auth/principals.md#organisation-sign-in-signupoidc). An operator who is signed in can also add a trust for a colleague
at run time, from Studio's access page (`POST /api/auth/{authDatabase}/principals/{name}/oidc`, on the admin listener); a **declared**
principal's trusts are the file's, and a run-time one is refused with `409 DECLARED_IN_CONFIGURATION`.

**Rules for the lines you write**

- **Pin `org`.** Hub's lines always do. The audience already names one registration of one organisation, so `org` is a second lock; an
  entry with no `claims` at all is refused (`SIGNUP_OIDC_UNPINNED`) unless it says `"unpinned": true`, and you should not.
- **One audience, one server.** An audience is never reused: copy a registration's line to a second server and a token minted for the first
  is accepted by the second. Two organisations may register the same address; their audiences differ, so each trust names its own.
- **Pin `aal` to `aal2`** on a named trust for an operator. Hub always writes it, and the pin keeps you safe if a Hub ever relaxed that.
- **Trust Hub's issuer only.** Never trust the issuer of `hubauth`'s own sessions (`…/api/databases/hubauth`): its tokens are not per
  audience, so every server that trusted it would accept the same token.
- **`preferred_username` is not an e-mail address you can rely on.** Anyone may sign up under any address. Do not pin it, key anything by
  it, or map it with `attributesFromClaims` into a condition that grants rows.
- **The role is a claim, not a grant.** You may pin `org_role` or map it to an attribute your own statements read; what the session can do is
  those statements, always.
- **One key source per issuer on a server.** Every trust and entry naming Hub shares one source for its keys: the issuer's discovery
  (the default), or a declared `jwks.file`. Mixing them is `409 AUTH_OIDC_JWKS_CONFLICT`, so moving from one to the other means changing every
  Hub line at once.
- **Allow Studio's origin.** Studio calls your server from the browser, at the registration's address, so that listener's CORS must admit
  Studio's origin. The admin listener's defaults are `https://studio.aouda.com` and `https://hub.aouda.com`; add a self-hosted Studio with
  `Aouda:StudioOrigin`, or replace the list with `Aouda:CorsOrigins` ([§8](#cors)). Otherwise Studio reports the server as unreachable.
- **Break-glass.** A principal whose only credential is a Hub trust cannot sign in while Hub is down. Keep a key or a password on at least
  one `_serverauth` principal of every server you let Hub users operate.

**Who is cut off, how fast.** Hub ends a person's access by not minting, you end it by changing your server; nothing Hub holds needs
taking back. A token Hub minted before the change can still be exchanged until its `exp`, and a session lives until its token's `exp`
(and the server accepts it for about 30 seconds more, its clock-skew allowance). With Hub's default, **a removal made in Hub reaches a
server within five and a half minutes** of the person's last mint.

| What happens | At your server |
|---|---|
| A member is removed from the organisation, or their role is lowered | Hub stops minting for them at once. Sessions they already have end at their `exp`. A lowered role reaches a `signup.oidc` principal at its next exchange. |
| A Hub account is disabled, deleted or signed out everywhere | Hub stops minting at once; the same bound. |
| A registration is deleted in Hub | No more tokens for its audience; open sessions end at their `exp`. |
| **You** disable the principal | Its sessions end at once, over HTTP and realtime, and the exchange refuses it from then on. |
| **You** delete the principal | Its sessions end at once. A named-trust principal is gone with its trust; a `signup.oidc` principal is created again at its next exchange, so disable it instead. |
| **You** remove a named trust or an entry | The sessions that came through it end at once, over HTTP and realtime (the next request is `401 AUTH_CREDENTIAL_REVOKED`). |
| **You** stop trusting Hub | Remove every trust and entry naming Hub's issuer and reload. Hub holds nothing of yours to revoke. |
| Hub withdraws a signing key | Tokens signed by it stop verifying on every server within five minutes (the key set's cache lifetime). Sessions already exchanged run to their `exp`: at most the token lifetime for tokens Hub minted. |
| A Hub signing key is stolen | An attacker can mint any subject, organisation and role, with any `exp`, and act as any Hub identity your server trusts, within *your* policy for it. A session from a forged token can last **up to an hour**. The cut is yours: disable the principals (at once) and remove the trusts. |

Two consequences worth knowing. **Removing a named trust does not lock a person out of an organisation-wide entry that still matches
them**: the next exchange makes (or reuses) their separate `oidc-…` principal, with only that entry's rights. To keep one member out while
the entry stays, disable that member's signup principal, which exists after their first exchange, or narrow the entry with `org_role`;
to keep everyone out, remove the entry. And **a `jwks.file` you replace in place is cached for up to five minutes even after a reload**
(BL-2131, open): when a key leaked, give the new key set a new file name, or disable the principals first.

**What you accept by trusting Hub's issuer.**

- Whoever controls Hub (or its signing key) can sign in as any Hub identity your server has a trust or an entry for. That is inherent in
  trusting an issuer, as with GitHub Actions. It gets no key of yours, and it cannot reach anything your policy does not give that identity.
- An organisation's administrators can add accounts to the organisation. An entry pinned on `org` alone admits them with that entry's
  (data-only) rights; pin `org_role`, or use named trusts only, if that delegation is too wide. Only owners change administrators, and every
  membership change is an audit row.
- A hostile server registered by an organisation member receives only tokens for **its own** audience, which are useless anywhere else; it
  learns the user's Hub `sub`, `preferred_username`, `org`, `org_role` and `aal`.
- If you cannot accept the first point, keep `_serverauth` off Hub (named trusts only where you choose) or use the "No Hub" way.

**A self-hosted Hub as the issuer.** The issuer string must be an `https` URL with a DNS name, not `localhost` and not an IP address, and it
is checked even when you take the keys from a `jwks.file`. The server fetches `{issuer}/.well-known/openid-configuration` and the key
set (each answered `200` directly, no redirect, at most 1 MiB, within 10 seconds) and caches the set for what its `Cache-Control` says,
between five minutes and 24 hours; Hub sends five. A server that cannot reach Hub (a private network, an air gap) takes the key set as a
declared `jwks.file` and is given the new file at each rotation. A name that resolves to a private address is fetched today; BL-2034
would refuse it, and `jwks.file` is the way then.

### 6.4 Hosting Hub

Hub is three things behind one origin: **Hub's server** (an `aouda` server started from the declaration template `deploy/hub/aouda/` of
the `aouda-hub` repository: the application auth database `hubauth`, the data database `hub` with its tables declared, the principal `hub-api`
and an operator `hub-operator`); **Hub's backend** (an ASP.NET Core service, `Aouda.Hub`, that reaches Hub's server with `hub-api`'s key and
contacts nothing else); and **Studio built for Hub**.

**The compose profile.** `deploy/hub/compose.yml` runs all of it on one machine as the profile `hub`: Hub's server, Hub's backend, an edge
(Caddy) that terminates TLS, Studio built with `NEXT_PUBLIC_HUB_URL`, and a throwaway customer server, over the test names `hub.test`,
`studio.test` and `customer.test`. Its README is the run sheet; in outline:

```bash
cd deploy/hub
./setup.sh                                          # every secret, into .secrets/ (git-ignored), nowhere else
AOUDA_NUGET_TOKEN=… docker compose --profile hub up -d --build
python3 smoke.py --studio-dir ../../../aouda-studio  # the flow end to end through the edge
```

`setup.sh` makes Hub's signing key and a local certificate authority with `openssl`, and the key root and the two derived keys
(`hubauth/hub-api`, `_serverauth/hub-operator`) with the server image's own `aouda keys` commands. `compose.yml` holds no secret value: the
containers read mounted files. `smoke.py` checks that first, then walks sign-up, MFA, an organisation, an invitation, a registration, a
named trust, the mint, the exchange, a query at the customer, a member's removal and the data-plane boundary, each step bounded.

**One origin, two listeners.** Hub's origin serves Hub's backend, **and**, for the prefix `/api/databases/hub/auth`, Hub's server's
**data-plane** listener, so that a browser can sign up, sign in and enrol a factor without Hub's backend handling a password. The data plane
serves a browser only the application auth routes (not `auth/admin`), discovery, `whoami`, the exchange and named artifacts, so nothing
else of Hub's server opens through the edge. Hub's server's **admin** listener has no published port and no route in the edge: only
`hub-api` reaches it, on a network of its own. Hub's server reads `X-Forwarded-For` from the edge's one address only
(`Aouda:ForwardedHeaders:Enabled` and `:KnownProxies`, [Behind a reverse proxy](../deployment/reverse-proxy.md)); without it every browser
is one client address to the server's per-address sign-up and sign-in limits.

**Settings.** Hub's backend reads the `Hub` section (the environment form is `Hub__Aouda__Url`). It refuses to start, naming the key, when
one is missing or wrong.

| Key | Meaning | Default |
|---|---|---|
| `Hub:Aouda:Url` | Hub's own server's **admin** listener: the one address the backend dials | required |
| `Hub:Aouda:Database`, `Hub:Aouda:AuthDatabase` | Hub's data and auth databases | `hub`, `hubauth` |
| `Hub:Aouda:KeyFile` **or** `Hub:Aouda:Key` | `hubauth/hub-api`'s derived key (exactly one; prefer the file; never logged) | required |
| `Hub:Aouda:SessionIssuer` | the `iss` of `hubauth` sessions: the server's `Aouda:BaseUrl` plus `/api/databases/hubauth` | `{Hub:Issuer}/api/databases/{AuthDatabase}` |
| `Hub:Issuer` | Hub's issuer: `https`, a DNS name (not `localhost`, not an IP), no path, no trailing `/` | `https://hub.aouda.com` |
| `Hub:SigningKeys:Current`, `:Next`, `:Previous` | `{ Kid, File }`: a PKCS#8 PEM file of a P-256 key. `Current` is required, at most one other, distinct `Kid`s | none |
| `Hub:IdentityToken:Lifetime` | the identity token's lifetime, at most 15 minutes | `00:05:00` |
| `Hub:IdentityToken:MintsPerMinute` | mints per user per minute | `30` |
| `Hub:Cors:Origins` | the origins allowed to call Hub's API (bearer tokens, no cookies, so no credentials mode) | `https://studio.aouda.com` |
| `Hub:Cloud:Provider`, `Hub:Cloud:KubernetesEnabled` | managed clusters ([§7](#7-managed-cloud)) | `kubernetes`, `false` |

Hub's server needs two settings the declaration cannot carry: `Aouda:BaseUrl`, which must be Hub's public origin (it becomes the `iss` of
every `hubauth` session), and `Aouda:Listeners:DataPlane:CorsOrigins`, Studio's origin (the data plane allows no origin by default).

**The issuer name.** `Hub:Issuer` is the string every customer's trust names. Changing it breaks every trust, so choose it once; the hosted
Hub's is `https://hub.aouda.com`. It must pass the rule in [6.3](#63-letting-hubs-users-into-your-server): `https` and a DNS name, even for
a Hub you only use inside a company.

**Signing keys and rotation.** Hub publishes `{Hub:Issuer}/.well-known/openid-configuration` and `/.well-known/jwks.json`, each `200`
directly with `Cache-Control: public, max-age=300`. Serve them **not through a shared cache or CDN**: a cache would add its own lifetime to
the five minutes a withdrawn key stays trusted. At most two keys are published. Rotation is configuration and a restart of the backend:

1. Publish the next key: set `Hub:SigningKeys:Next`. Hub still signs with `Current`.
2. After at least six minutes (the cache lifetime plus a minute), every server has the next key: make it `Current`, the old one `Previous`.
3. After the token lifetime plus 60 seconds (six minutes by default), no token signed by the old key is valid: remove `Previous`.

**An emergency withdrawal** (a key leaked): remove the key at once and sign with the next. Servers stop accepting it within five minutes;
the cost is one renewal per open Studio tab. Customers who trust Hub by a `jwks.file` need the new key set under a new file name.

**The secrets, and where they live.** The key root of Hub's server, `hub-api`'s derived key and Hub's signing keys are files mounted from a
secret store (a Docker or Kubernetes secret, a cloud secret manager's file mount): never an environment value in a compose file, an image
or git. The **key root** is the most valuable, since it derives every declared key of Hub's server, so it stays with that server's
deployment and Hub's backend never sees it. The operator's key is for a person (backup, restore, schema, account lifecycle by hand) and is
mounted nowhere. `hub-api` can read, write and delete `hub`'s rows and manage `hubauth`'s principals (to disable or delete an account); it
cannot change the schema and cannot read `hubauth`'s tables.

**What Hub stores**: `organizations`, `org_members`, `invitations` (the SHA-256 of each code), `server_registrations` (an address and an
audience), `audit` (no token), and, for managed clusters, the `cp_*` tables. **Never**, in any table, setting, log line or response: a key
or key hash of a customer's server, a password, a session or refresh token, a key root, a client secret, an exchanged session. Encrypting a
value at rest would not make it allowed: a value Hub can decrypt is a value Hub holds. Hub's own tests pin this against every column and
every response type.

**Backups and instances.** Hub's state is Hub's server's: back it up with the server's [own backups](backup.md) as its operator
(`aouda dump` writes data databases only, so it does not cover `hubauth`) and keep the key root with the backup's secrets, because a restored
server without it cannot verify the derived keys it declares. Run **one** instance of Hub's backend: a slug's uniqueness and an
organisation's last owner are decided under a lock in the process, and the mint limit and the MFA answer's cache are in its memory.

**Not in the profile**: managed clusters (Tier C, [§7](#7-managed-cloud)), mail (invitation codes are passed on by the inviter), customers'
servers, and Hub's own high availability. A hosted Studio is built with `NEXT_PUBLIC_HUB_URL` set to Hub's origin; the published
`ghcr.io/aoudadb/aouda-studio` image is built without it, in direct mode.

### 6.5 Reference

Every `/api` route takes a `hubauth` session as `Authorization: Bearer …` from an MFA principal, and nothing else (Hub's own identity token
is refused). A refusal is `{ "error": "HUB_…", "message", "requestId", "remedy"? }`. A non-member gets `404` for an organisation and
everything in it.

| Route | Who |
|---|---|
| `GET /health`, `GET /ready` | anyone |
| `GET /.well-known/openid-configuration`, `GET /.well-known/jwks.json` | anyone |
| `GET /api/me`, `DELETE /api/me` | the caller |
| `GET /api/organizations`, `POST /api/organizations` | any user (the creator is `owner`) |
| `GET`, `PATCH`, `DELETE /api/organizations/{org}` | a member; an owner; an owner |
| `GET /api/organizations/{org}/members`, `PATCH`, `DELETE …/members/{principalId}` | a member; owner or admin (an admin over members and viewers); anyone removes themselves |
| `GET`, `POST /api/organizations/{org}/invitations`, `DELETE …/invitations/{id}` | owner or admin (an admin invites members and viewers) |
| `POST /api/invitations/accept` `{ "code" }` | any user |
| `GET /api/organizations/{org}/audit` | a member (an owner or admin sees every row; a member or viewer only its own) |
| `GET`, `POST /api/organizations/{org}/servers`; `GET`, `PATCH`, `DELETE …/servers/{id}` | members read; owner or admin write |
| `POST /api/organizations/{org}/servers/{id}/identity-token` | a member. Answers `{ token, expiresAt, url, dataPlaneUrl }` with `Cache-Control: no-store` |
| `/api/projects…`, `/api/projects/{id}/clusters…` | members read; owner or admin write ([§7](#7-managed-cloud)) |

| Code | Status | Meaning |
|---|---|---|
| `HUB_CREDENTIAL_MISSING`, `HUB_CREDENTIAL_INVALID` | 401 | no bearer, or a session Hub's server refuses (signed out, revoked, expired) or that is not the account's own |
| `HUB_MFA_REQUIRED` | 403 | the session is not MFA; `remedy` is `{ kind: "enroll-mfa", enroll, verify }`, the routes on Hub's server |
| `HUB_ACCOUNT_DISABLED` | 403 | the account is disabled |
| `HUB_FORBIDDEN` | 403 | your role does not allow the action |
| `HUB_NOT_FOUND` | 404 | not found, or you are not a member |
| `HUB_REQUEST_INVALID`, `HUB_SLUG_INVALID`, `HUB_NAME_REQUIRED`, `HUB_ROLE_INVALID`, `HUB_URL_INVALID`, `HUB_REGISTRATION_ADDRESS_FIXED` | 400 | the body is not what the route takes |
| `HUB_SLUG_TAKEN`, `HUB_LAST_OWNER`, `HUB_ALREADY_MEMBER`, `HUB_CONFLICT` | 409 | a slug in use; the last owner; already a member (the invitation stays unused); a project or cluster whose state refuses the change ([§7](#7-managed-cloud)) |
| `HUB_INVITATION_INVALID` | 404 | a code that is unknown, used, revoked or expired |
| `HUB_RATE_LIMITED` | 429 | too many mints; `Retry-After` says how long |
| `HUB_SERVER_UNAVAILABLE` | 503 | Hub cannot reach its own server |

### 6.6 What changed from the earlier Hub

The earlier Hub signed in to its own server with a key of a format the server removed, so it did not run against a current server;
this one is a clean cut, with nothing to migrate.

| Earlier Hub | Now |
|---|---|
| a credential vault: servers' keys and passwords stored (encrypted) in Hub, handed to any member; `GET`/`PUT /api/servers/{id}/credential` | **none.** A registration is an address and an audience; the server decides who comes in, by a trust |
| `POST /api/auth/register`, `/login`, `/refresh`, `/logout`: Hub relayed sign-in | sign-up, sign-in, MFA and refresh are Hub's *server's* routes, called by Studio directly; Hub's backend has no auth routes |
| `AOUDA_HUB_AOUDA_SERVICE_KEY`, `AOUDA_HUB_AOUDA_ANON_KEY`, `AOUDA_HUB_*` | the `Hub` section ([6.4](#64-hosting-hub)); one key, `hubauth/hub-api`'s, derived from the key root |
| `AOUDA_STUDIO_HUB_URL` at run time | `NEXT_PUBLIC_HUB_URL` when Studio is **built**; nothing reads it at run time |
| `hub.aouda.dev` | `hub.aouda.com`, the hosted Hub's issuer |
| an invitation claimed by matching the session's e-mail address | a single-use code |

### Offline and air-gapped operation

- Aouda servers function fully when Hub is unreachable; Hub is a management plane, never a data path.
- A Studio built without `NEXT_PUBLIC_HUB_URL` works fully offline; `aouda-studio.config.json` sets its default server and theme
  ([Studio](studio.md#11-deployment)).
- Studio's Docker image loads no external resource.

---

## 7) Managed Cloud

**Managed clusters are not available.** Aouda does not yet run servers for anyone: the earlier sections of this page describe servers you
run yourself, and Hub ([§6](#aouda-hub)) lists them, it does not start them. The next phase of Hub's work (Hub-2) plans
the part where Aouda runs a customer's cluster and Hub holds its own operator credentials for the infrastructure it uses; nothing on this
page promises its shape or its date.

What exists in the `aouda-hub` repository is a **preview of that control plane**, off by default and not a supported feature:

- **Projects and cluster records** under `/api/projects` and `/api/projects/{id}/clusters` ([6.5](#65-reference)), kept in Hub's tables.
  With the default, the **stub** provisioner, a cluster is a record that moves through its states with nothing behind it: `pending`,
  `provisioning`, `running`, `scaling`, `upgrading`, `failed`, `deprovisioning`, `deleted`. Mutating calls answer `202`.
- **A Kubernetes provisioner**, behind `Hub:Cloud:KubernetesEnabled=true`, that creates `AoudaCluster` objects for the operator in
  `aouda-hub`'s `operator/` directory. Nothing in this phase tested it against a live cluster, and a replica set is not supported in any
  release of Aouda ([the note at the top](#aouda-cloud-hub-and-deployment)), so a cluster of more than one node is not a thing to run.

Do not build on either.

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

Every `/admin/*` route needs the permission its row of [Route actions](../reference/http-api.md#route-actions) names on the server auth database (the backup routes need `admin`). Send a key or a session as `Authorization: Bearer`; `GET /api/auth/whoami` shows which principal the server took the caller for.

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
     -H "Authorization: Bearer $AOUDA_KEY" \
     -H "Content-Type: application/json" \
     -d '{"incremental":true}'
# → 202 + { "backupId": "...", "totalBytes": 1048576, "newBytes": 65536, ... }

# List available backups
curl -s http://localhost:5000/admin/backup/list \
     -H "Authorization: Bearer $AOUDA_KEY"
# → 200 + { "backups": [ { "backupId": "...", "createdUtc": "...", ... } ] }

# Restore from a backup
curl -s -X POST http://localhost:5000/admin/backup/restore/<backupId> \
     -H "Authorization: Bearer $AOUDA_KEY"
# → 200 + { "backupId": "...", "filesRestored": 42, "integrityVerified": true, ... }

# Get backup schedule
curl -s http://localhost:5000/admin/backup/schedule \
     -H "Authorization: Bearer $AOUDA_KEY"
# → 200 + { "cronExpression": null, "incremental": true }

# Set backup schedule (daily at 02:00)
curl -s -X PUT http://localhost:5000/admin/backup/schedule \
     -H "Authorization: Bearer $AOUDA_KEY" \
     -H "Content-Type: application/json" \
     -d '{"cronExpression":"0 2 * * *","incremental":true}'
```

TypeScript client examples:

```typescript
import { createAoudaClient } from "@aouda/client";

const client = createAoudaClient({
  serverUrl: "http://localhost:5000",
  database: "appdb",
  apiKey: process.env.AOUDA_KEY, // an aouda_ key; a session is the other credential, never both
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
    Credential = AoudaCredential.Key(Environment.GetEnvironmentVariable("AOUDA_KEY")!),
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
| P16 Epic B | Hub backend, auth, orgs, server registry, Studio Hub integration, Docker images, deployment (the Hub part reworked by Hub-1) | `aouda-hub/docs/tasks/P16-SB1-Hub-Backend-And-Auth.md` through `P16-SB5-Deploy-Hub-And-License-Tracking.md`; `aouda-studio/docs/tasks/P16-SB3-Studio-Hub-Integration.md`, `P16-SB4-Studio-Docker-Config-Offline.md` |
| P16 Epic E | Helm chart, probes, Studio Helm, K8s docs, witness in Helm | `docs/tasks/P16/P16-SE1-Helm-Chart-And-Probes.md`, `P16-SE2-Helm-Studio-Docs-And-Witness.md` |
| P16 Epic F | Control plane, CRD, operator, K8s provisioner (a preview; managed cloud is not available, §7) | `aouda-hub/docs/tasks/P16-SF1-Control-Plane-Service.md`, `P16-SF2-CRD-And-Operator.md`, `P16-SF3-Provider-Studio-Backup-And-Upgrade.md` |
| Hub-1 | Hub on the principals model (ADR 0078): sign-up and MFA on Hub's own server, organisations, a registry of addresses and audiences with no secret, an OIDC issuer for identity tokens, `signup.oidc`, Studio's Hub mode, the compose profile | `aouda/docs/tasks/Hub-1/` (`H03`–`H08`), `aouda-hub/deploy/hub/` |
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
