---
title: "Server configuration"
parent: Guides
nav_order: 2
---

# Server configuration

This page is the **canonical reference** for how the Aouda server loads settings, what overrides what, and what survives a process restart.

{: .important }
**End users installing via `Aouda.Setup` or `install-aouda.ps1` do not need `appsettings.json`.** Install tools register the Windows Service or systemd unit with `--data-path` and `--port` on the command line. Operational tuning is done in Studio or via the `/admin/config` API.

---

## 1) Configuration layers

Aouda settings come from several layers. Think of them as separate concerns:

| Layer | Purpose | Typical audience | Shipped in release zip? |
| --- | --- | --- | --- |
| **Code defaults** | Safe baseline when nothing else is set (`AoudaServerOptions` in source) | Everyone (implicit) | N/A (compiled in) |
| **Install bootstrap** | Where data lives and which port to listen on | Setup / install scripts | Written into the **service command line**, not a config file |
| **Optional operator config** | `appsettings.json`, `appsettings.{Environment}.json` | Developers, Docker/K8s operators | **No** — not included in Windows release publish |
| **Environment variables** | `AOUDA_*` overrides for containers and CI | DevOps | Set on the service, container, or pod |
| **CLI flags** | `--data-path`, `--port`, `--bind`, etc. | Install scripts, manual starts, service `binPath` | Highest precedence at startup |
| **Data-directory files** | `cluster-state.json` | Runtime / API / Studio | Created under `{DataPath}` when changed. The backup schedule, destination and retention policy are not files: they live in the server's `_settings` database |
| **Runtime API** (`PATCH /admin/config`) | Memory budgets, backup schedule, log level | Studio, automation | See §4 — not all fields persist |
| **Declaration file** (`aouda.json`; **BL-1463, 0.16.0**) | The databases, their schema files and their roles: what exists | Developers, DevOps | **No** — you write it and name it with `Aouda:Declaration` |

**A declaration is not a setting (**BL-1463, 0.16.0**).** *What exists* — databases, their kinds, links, schema files and roles — is written in one file, `aouda.json`, and *how the server runs* — the port, the memory budget, the data directory, and the path of that file — stays in settings. Two settings belong to the file: **`Aouda:Declaration`** (`--declaration`, `AOUDA_DECLARATION`) names it, with **no default path**, and **`Aouda:Environment`** (`--env`, `AOUDA_ENVIRONMENT`) selects the overlay `aouda.<env>.json` merged over it. The old `Aouda:Databases` settings are **refused** at start (`SETTING_REMOVED`, naming the member of `aouda.json` that replaces each); they are not read from `appsettings.json`, the environment or a switch. See [Declare a server in one file](declaration.md) and the [reference](../reference/declaration.md).

**Install directory vs data directory:** users may copy binaries to any folder (`C:\Program Files\Aouda`, `D:\Apps\Aouda`, `/opt/aouda`, …). That choice does **not** determine where databases live. The **data directory** (chosen at install) holds all persistent engine state.

The default memory budget is a **fraction of detected RAM**, not a fixed 2 GiB: **70%** of host or cgroup memory when detection found a real cgroup isolation boundary, **40%** when it fell back to physical RAM. You can resize it without a restart from Studio (Settings → Server), `PATCH /admin/config`, or `aouda budget`. Runtime PATCH values do not persist across restart unless you also set env, CLI, or appsettings. See the [Defaults Reference](defaults-reference.md) for the full derivation, worked at several host sizes.

---

## 2) Startup binding priority (lowest → highest)

When the server process starts, `AoudaServerOptions` and related host settings are built from ASP.NET Core configuration sources in this order. **Later sources override earlier ones:**

```
1. C# property defaults (AoudaServerOptions)
2. appsettings.json          (optional; content root — see §3)
3. appsettings.{Environment}.json   (optional; e.g. Production)
4. User secrets                (Development only)
5. Environment variables       (unprefixed ASP.NET / hosting vars)
6. Command-line arguments      (generic host args from CreateBuilder)
7. AOUDA_* environment variables   (mapped into Aouda: section — see §2.1)
8. Mapped CLI flags              (--data-path, --port, --bind, …)
```

**Practical rule:** for production service installs, bootstrap values come from the **service command line** (layer 8). For Docker/Kubernetes, use **`AOUDA_*` env vars** (layer 7) — see §2.1 for naming rules. For local `dotnet run` / `aouda start` from a dev tree, an optional **`appsettings.json` beside the project** (layers 2–3) is convenient.

Default listen port in **code** is `5000`. **Install tools default to `5433`** to avoid clashing with other local dev servers — that value is passed via `--port` on the registered service, not via a shipped config file.

---

## 2.1) Environment variable naming (`AOUDA_*`)

All server settings exposed through `AoudaServerOptions` can be set with environment variables prefixed **`AOUDA_`**. The server maps them into the `Aouda:` configuration section (same keys as `appsettings.json` and CLI flags).

### Rules

| Rule | Example |
| --- | --- |
| **Prefix** | Every server config var starts with `AOUDA_` |
| **Top-level keys** | Flat name after the prefix — no extra underscores in the property name | `AOUDA_PORT`, `AOUDA_DATAPATH`, `AOUDA_BIND` |
| **Nested keys** | Use **`__` (double underscore)** between each level | `AOUDA_MEMORY__MAXTOTALRAMBYTES`, `AOUDA_ARCHIVE__DESTINATION` |
| **Single `_` is not nesting** | `AOUDA_MEMORY_MAXHOTBYTES` does **not** map to `Memory:MaxHotBytes` — use `AOUDA_MEMORY__MAXHOTBYTES` | |
| **Case** | Names are case-insensitive; values bind case-insensitively | `AOUDA_port=5433` works |
| **CLI wins** | Env vars override appsettings; CLI flags override env vars | |

### Mapping examples

| Environment variable | Config key | Notes |
| --- | --- | --- |
| `AOUDA_PORT` | `Aouda:Port` | |
| `AOUDA_DATAPATH` | `Aouda:DataPath` | The one name: the image sets it, and the embedded client reads it too. `AOUDA_DATA_PATH` is not a setting — it maps to a key nothing reads (**Freeze-1, next train**) |
| `AOUDA_BIND` | `Aouda:Bind` | e.g. `0.0.0.0:5433` |
| `AOUDA_CORSORIGINS` | `Aouda:CorsOrigins` | Replaces the default CORS origin list; comma-separated (**Freeze-1, next train**: was also read as `AOUDA_CORS_ORIGINS`) |
| `AOUDA_STUDIOORIGIN` | `Aouda:StudioOrigin` | Appends one origin to the defaults (was `AOUDA_STUDIO_ORIGIN`) |
| `AOUDA_LISTENERS__DATAPLANE__CORSORIGINS` | `Aouda:Listeners:DataPlane:CorsOrigins` | The data-plane listener's origins (was `AOUDA_LISTENERS_DATAPLANE_CORSORIGINS`) |
| `AOUDA_SCHEMA__INFERENCEMODE` | `Aouda:Schema:InferenceMode` | `Off`, `Inferred` or `Open` (was `AOUDA_SCHEMA_INFERENCE_MODE`) |
| `AOUDA_MEMORY__MAXTOTALRAMBYTES` | `Aouda:Memory:MaxTotalRamBytes` | |
| `AOUDA_MEMORY__MAXHOTBYTES` | `Aouda:Memory:MaxHotBytes` | |
| `AOUDA_ARCHIVE__ENABLED` | `Aouda:Archive:Enabled` | |
| `AOUDA_ARCHIVE__DESTINATION` | `Aouda:Archive:Destination` | |
| `AOUDA_REPLICASET__NAME` | `Aouda:ReplicaSet:Name` | |
| `AOUDA_REPLICASET__MEMBERS__0` | `Aouda:ReplicaSet:Members:0` | Array index |
| `AOUDA_AUTH__EMAIL__PROVIDER` | `Aouda:Auth:Email:Provider` | e.g. `sendgrid`, `console` |
| `AOUDA_FORWARDEDHEADERS__ENABLED` | `Aouda:ForwardedHeaders:Enabled` | Required to honour `X-Forwarded-For`; `--trusted-proxies-enabled` |
| `AOUDA_FORWARDEDHEADERS__KNOWNPROXIES` | `Aouda:ForwardedHeaders:KnownProxies` | Comma-separated IPs; `--trusted-proxies` |
| `AOUDA_FORWARDEDHEADERS__KNOWNNETWORKS` | `Aouda:ForwardedHeaders:KnownNetworks` | Comma-separated CIDRs; `--trusted-proxy-networks` |
| `AOUDA_SHUTDOWNTIMEOUT` | `Aouda:ShutdownTimeout` | Default `00:02:00` (120 s). See §8 |
| `AOUDA_DATABASEOPENTIMEOUT` | `Aouda:DatabaseOpenTimeout` | Default `00:00:00` (disabled). See §8 |
| `AOUDA_DATABASEOPENSLOWWARNING` | `Aouda:DatabaseOpenSlowWarning` | Default `00:00:30`. See §8 |

```bash
# Docker / Kubernetes — typical bootstrap
AOUDA_DATAPATH=/data
AOUDA_PORT=5433

# Nested settings — note double underscore between levels
AOUDA_MEMORY__MAXTOTALRAMBYTES=8589934592
AOUDA_ARCHIVE__DESTINATION=s3://bucket/backups
```

**One spelling per setting (**Freeze-1, next train**).** Every server setting has exactly the spelling above: `AOUDA_` and the key, `__` for a level. A variable that matches no setting is **ignored** — the server maps it to a key nothing reads — so `AOUDA_DATA_PATH`, `AOUDA_CORS_ORIGINS`, `AOUDA_STUDIO_ORIGIN` and `AOUDA_SCHEMA_INFERENCE_MODE`, the second spellings earlier releases also read, now change nothing. When such a variable spells a setting with other underscores (one of those, or `AOUDA_MEMORY_MAXHOTBYTES` for `AOUDA_MEMORY__MAXHOTBYTES`), the start logs one warning naming it and the spelling that works, never its value: `AOUDA_DATA_PATH is not read: it names no setting (it would be Aouda:DATA_PATH). The setting Aouda:DataPath is spelled AOUDA_DATAPATH: …`. A variable that resembles no setting at all (`AOUDA_TOKEN`, which the CLI reads, or a typo such as `AOUDA_DATAPAHT`) gets no warning.

**The host's own listen settings are refused.** The server listens where `Aouda:Port` (`AOUDA_PORT`, `--port`) and `Aouda:Bind` (`AOUDA_BIND`, `--bind`) say, and reads none of ASP.NET's. A start with `ASPNETCORE_URLS` (or `DOTNET_URLS`, or `--urls`), `ASPNETCORE_HTTP_PORTS` or `ASPNETCORE_HTTPS_PORTS` set to anything is refused with `CONFIGURATION_INVALID`, naming the setting and what replaces it (never its value) and exit `78`: before, the address it named was ignored and the server listened on port 5000 on every interface (BL-2212). An empty value is not a setting. Some environments set one for every ASP.NET program they run, and a server started there is refused until it is cleared: an image built from the `aspnet` or the `sdk` base image (`ASPNETCORE_HTTP_PORTS=8080`: `ENV ASPNETCORE_HTTP_PORTS=`), a debugger's launch profile with an `applicationUrl`, and a host that assigns the port through `ASPNETCORE_URLS` (set `AOUDA_PORT` from the port it assigns instead).

**`Kestrel:Endpoints` is refused too (**Freeze-1, next train**).** ASP.NET's own `Kestrel` section can name listeners (`Kestrel__Endpoints__<name>__Url`, a `--Kestrel:Endpoints:<name>:Url` switch, a `Kestrel` section of an `appsettings.json`), and Kestrel binds them *in addition to* the listener `Aouda:Port` and `Aouda:Bind` name. Aouda tags a connection with its [listener profile](direct-client-access.md) only on the listeners it opens itself, so a connection on a Kestrel endpoint carried no profile and was served the **Admin** profile, even on a deployment that splits the data plane off with `Aouda:Listeners:DataPlane:Bind`: an admin listener on an address no `Aouda:` setting names, and every interface for `0.0.0.0`. A start with any `Kestrel:Endpoints` entry, whatever its value, is refused with `CONFIGURATION_INVALID` at `Kestrel:Endpoints` (exit `78`, and `aouda plan` reports it), naming the section and what replaces it, never the address. Aouda does not terminate TLS ([behind a reverse proxy](../deployment/reverse-proxy.md)), so the section had no documented use. The rest of the `Kestrel` section (`Certificates`, `EndpointDefaults`, `Limits`) is not refused. The start reads the configuration once, and Kestrel watches its section while the server runs: an entry an `appsettings.json` gains after the start opens its listener without a restart. Every connection on a listener the server did not open is answered an empty `404` and never served, and the server logs one warning that names no address.

### Variables handled outside `AoudaServerOptions`

Some `AOUDA_*` variables are read by **custom code**, not through the main options binder:

| Variable | Purpose | Read by |
| --- | --- | --- |
| `AOUDA_DECLARATION` | Path of `aouda.json` (`Aouda:Declaration`). Unset: nothing is declared. Not a default path | the options binder |

### Variables for other components (not server config)

These use the `AOUDA_` prefix but are **not** `AoudaServerOptions`:

| Variable | Component |
| --- | --- |
| `AOUDA_SERVER`, `AOUDA_URL`, `AOUDA_DATABASE`, `AOUDA_ENVIRONMENT` | `aouda` CLI |
| `AOUDA_DATAPATH`, `AOUDA_DATABASE` | Embedded client (`AoudaEmbedded`) — `AOUDA_DATAPATH` is the server's variable too (**Freeze-1, next train**) |
| `Hub__*` (the `Hub` section) | Aouda Hub's own configuration, not the server's ([Cloud and Hub §6.4](cloud-hub.md#64-hosting-hub)) |
| `AOUDA_STUDIO_*` | Aouda Studio |
| `AOUDA_TEST_*` | Integration tests only |

CLI flag mappings include:

| Flag | Config key |
| --- | --- |
| `--data-path` | `Aouda:DataPath` |
| `--port` / `-p` | `Aouda:Port` |
| `--bind` | `Aouda:Bind` |
| `--join` | `Aouda:Join` Removed: refused at start, `SETTING_REMOVED` (membership is static; so is `--role`, `Aouda:Role`) |
| `--max-memory` / `-m` | `Aouda:Memory:MaxTotalRamBytes` |
| `--trusted-proxies-enabled` | `Aouda:ForwardedHeaders:Enabled` |
| `--trusted-proxies` | `Aouda:ForwardedHeaders:KnownProxies` |
| `--trusted-proxy-networks` | `Aouda:ForwardedHeaders:KnownNetworks` |
| `--declaration` | `Aouda:Declaration` — the path of `aouda.json` (`aouda start`, `aouda plan`). There is no default path |

`Aouda:ForwardedHeaders:Enabled` (`AOUDA_FORWARDEDHEADERS__ENABLED` or `--trusted-proxies-enabled`) is required in addition to the trust list. Off by default. A CLI-only start is `aouda start --trusted-proxies-enabled --trusted-proxies 10.0.0.1`. See [Behind a reverse proxy](../deployment/reverse-proxy.md) — without it, per-IP rate limits, lockout attribution, and audit-log client IPs are the TCP peer (the proxy, in a typical public deployment).

---

## 3) Install bootstrap (Setup and install scripts)

`Aouda.Setup` and `scripts/install-aouda.ps1` / `install-aouda.sh` do **not** write `appsettings.json`.

They:

1. Copy **binaries only** to the install directory (any path the operator chooses).
2. Create the **data directory** (default `C:\ProgramData\Aouda\data` on Windows, `/var/lib/aouda` on Linux).
3. Write the declaration file (`aouda.json`) with the first operator in `server.principals`, or plan to run `aouda init` once the service is up.
4. Register the OS service with bootstrap flags embedded in the service definition.

**Windows Service** (`binPath` / `BinaryPathName`):

```text
"C:\Program Files\Aouda\Aouda.Server.exe" --data-path "C:\ProgramData\Aouda\data" --port 5433
```

**Linux systemd** (`ExecStart`):

```text
/opt/aouda/Aouda.Server --data-path /var/lib/aouda --port 5433
```

**Manual / on-demand mode** (Setup option `[2]`): the completion banner prints the same flags for a foreground start — no config file required.

To change data path or port after install, update the **service command line** (Services.msc, `sc.exe config`, or edit the systemd unit) and restart the service. You do not need to edit a JSON file.

---

## 4) What survives a restart?

| Setting | How it is set | Survives process restart? | Survives binary upgrade? |
| --- | --- | --- | --- |
| **Data path** | Service CLI / env / optional appsettings | Yes (service definition or env) | Yes (data dir unchanged) |
| **Listen port** | Service CLI / env / optional appsettings | Yes | Yes |
| **Memory budgets** (`memory.*`) | `PATCH /admin/config` | **Yes** — saved in the server's `_settings` database (`server.memory`) before it is applied (**BL-1016, 0.4.0**) and applied again at start. A saved `0` cap is "not set": the startup configuration's value stands | Yes |
| **Log levels** (`logging.level`, `logging.categories`) | `PATCH /admin/config`, Studio | **Yes** — saved in `_settings` (`server.logging`) before they are applied, and applied again at start (before, a saved level was restored and echoed but reached no logger, and a level saved then is not applied: set it again). Remove them with `null` to return to the startup levels | Yes |
| **Backup schedule, destination and retention policy** | `PUT /admin/backup/schedule`, `PUT /admin/backup/retention`, `aouda backup retention`, `PATCH /admin/config`, Studio | **Yes** — saved in the server's `_settings` database (`server.backup`) before it is applied (**BL-1016, 0.4.0**) and restored by a backup of that database. **No retention policy is set by default: nothing is pruned** | Yes |
| **Cluster topology** | `POST /admin/cluster/join` etc. Removed: `Aouda:ReplicaSet` only, identical on every member | **Yes** — `{DataPath}/cluster-state.json` Not read: a saved cluster record is ignored (`CLUSTER_RECORD_IGNORED`) | Yes |
| **Drain flags** | `PATCH /admin/cluster/...` Removed (`POST /admin/cluster/drain/…` answers `404`) | **No** — in-memory only | Lost on restart |
| **Database data, WAL, catalogs** | Engine | Yes (under `{DataPath}`) | Yes |
| **Auth users, API keys** | Engine (in data dir) | Yes | Yes |
| **Env vars / CLI on service** | OS service, container, K8s manifest | Yes | Yes until manifest changed |
| **Optional appsettings.json** | Operator-placed file | Yes (re-read each start) | Yes if file kept outside binary folder |
| **`aouda.json`** (`Aouda:Declaration`) | Operator-mounted file, named by the setting | Yes (re-read each start) **and by every `aouda reload`** | Yes |

{: .note }
Runtime config from `PATCH /admin/config` is **not** written back to `appsettings.json` or environment variables. What it sets — memory budgets, log levels, the backup schedule — is saved in the server's `_settings` database and applied again at every start, over the startup configuration.

---

## 4a) The declaration file, and what a reload can change {#declaration-file}

What exists — databases, schema files, roles, principals and credentials — is one file, `aouda.json`, named by **`Aouda:Declaration`** (`--declaration`, `AOUDA_DECLARATION`). There is **no default path** and no `AOUDA_CONFIG_FILE`. A server started without the setting declares nothing (`declaration: none`). The file's shape is `{ "version": 1, "databases": { ... } }`. `Aouda:Databases`, the identities file and the bootstrap key settings are refused (`SETTING_REMOVED`). The whole file is [Declare a server in one file](declaration.md) (**BL-1463, 0.16.0**).

| To name the file | |
|---|---|
| `AOUDA_DECLARATION=/etc/aouda/aouda.json` or `Aouda__Declaration=...` | The variable |
| `aouda start --declaration /etc/aouda/aouda.json` | The switch. `aouda plan --declaration` reads the same file |

- A path that is set and cannot be read refuses the start (`DECLARATION_UNREADABLE`: exit **1** when the file cannot be read yet, so a supervisor retries a volume that is not mounted; exit **78** otherwise).
- `{ "version": 1 }` declares nothing. A file that is not that version is `DECLARATION_VERSION_UNSUPPORTED`. A file that is not JSON is `DECLARATION_INVALID_JSON`.
- **A reload re-reads the file from the path the process started with.** A changed `Aouda:Declaration` or `Aouda:Environment` is `restartRequired` and is not followed. A file that has vanished or cannot be read refuses the reload and changes nothing. In Docker, mount the **directory** (`./aouda:/etc/aouda:ro`), not one file: a single-file bind mount keeps the original inode, so a replaced file is never seen.
- `Aouda:Environment` (`--env`, `AOUDA_ENVIRONMENT`) merges `aouda.<env>.json` over the file.

### Reload or restart: one table {#reload-or-restart}

What `aouda reload` applies, and what takes a restart. A setting a reload cannot apply is listed under `restartRequired` (`setting`, `from`, `to`; a value that could hold a secret is `(changed)`), and the rest of the reload proceeds. The caller needs `manage` on `server`. One reload at a time: a reload or plan that finds another running waits for it (up to 120 s) and then runs, and `409 RELOAD_IN_PROGRESS` with `Retry-After` is the answer only when that wait runs out. There is no rate limit. `POST /api/admin/reload?dryRun=true` and `aouda plan --server` write nothing.

| What you change | Where it is set | Takes effect by | Notes |
|---|---|---|---|
| A **new** `databases` entry | `aouda.json` | **Reload** | Created, and linked when it names `authDatabase` |
| An existing database's `schema` (and its overlay) | The file | **Reload** | Applied **non-destructively**; a drop is the warning `SCHEMA_DESTRUCTIVE_REFUSED` |
| Roles, `signup`, principals and their credentials | The file's access section | **Reload** | The file is the one writer of what it declares (`409 DECLARED_IN_CONFIGURATION` on the API) |
| `authDatabase` of a database with **no link yet** | The file | **Reload** | Changing an existing link, or `kind`, is an **error**: the reload changes nothing |
| A database's operational fields (`durability`, `maxMemoryShareBytes`, `memoryWeight`, `replicationMode`, `writeConcern`, `writeConcernTimeoutMs`, `onWriteConcernTimeout`) | The file | **Restart** | Re-applied at every start; a reload lists them under `restartRequired` |
| `maxMemoryShareBytes`, `memoryWeight` of a database the file does **not** declare | [`PATCH /api/databases/{db}`](../reference/http-api.md#patch-apidatabasesdb) | **Immediately**, not a reload | Persisted; in force at once while the database is open. On a declared database the call refuses a changed member (`409 DECLARED_IN_CONFIGURATION`) |
| `schemaAllowDestructive` | The file | **Restart** | A reload never applies a destructive change |
| A database **removed** from the file | The file | Nothing | Reported as `orphaned` and left alone |
| A `{ "file": path }` secret (`keyRoot`, a password seed) | The file the declaration names | **Reload** | The file is re-read. A `{ "env": NAME }` secret is the process environment: changing it takes a **restart** |
| `Aouda:Declaration` or `Aouda:Environment` | Settings | **Restart** | The reload keeps reading the file the process started with |
| Port, bind address, listeners, memory budget, `Aouda:SkipDatabases`, every other `Aouda:` setting | Any | **Restart** | Listed under `restartRequired` |
| Memory budgets, log levels, backup schedule | `PATCH /admin/config` | **Immediately**, not a reload | Saved, and applied again after a restart ([§4](#4-what-survives-a-restart)) |

A reload refuses as a whole, changing nothing, when any finding is an error (`422 RELOAD_REFUSED`). On a node that does not accept writes, phase 1 runs and `writes` is `skipped`.

---

## 5) Cluster configuration overlay

**Membership is static.** A replica set is `Aouda:ReplicaSet` in the startup configuration (appsettings / env / CLI), configured
identically on every member; a change of members or timings is a configuration change and a restart of every member. The overlay chain
below is removed with the join, leave, drain and config-patch routes and `--join`: a server started with `--join` / `--role`
(`Aouda:Join`, `Aouda:Role`) is refused (`SETTING_REMOVED`), and a cluster record an older build saved is not read
(`CLUSTER_RECORD_IGNORED` at start). Before this train:

```
1. In-memory ActiveConfig     (same process — restart API)
2. {DataPath}/cluster-state.json   (API join / cluster lifecycle — wins over static config)
3. --join CLI flag            (first boot; may write cluster-state.json)
4. Aouda:ReplicaSet in startup config (appsettings / env / CLI — static operator config)
5. Standalone mode            (no replica set)
```

---

## 6) Backup destination resolution

When a backup runs, destination resolution order is:

```
1. Explicit destination on the backup request
2. The saved destination in the `_settings` database  (from API / Studio / PATCH /admin/config)
3. Aouda:Archive:Destination from startup config (env / appsettings / CLI)
4. {DataPath}/backups             (implicit local fallback for on-demand triggers)
```

---

## 7) When to use `appsettings.json`

| Scenario | Recommendation |
| --- | --- |
| **Windows release install (Setup / PS1)** | Do not use — service CLI flags only |
| **Local development (`aouda start`, `dotnet run`)** | Optional `appsettings.json` in the working directory is fine |
| **Docker / Kubernetes** | Prefer `AOUDA_*` env vars in the manifest |
| **Replication static config** | Env vars or operator-managed `appsettings.json` mounted beside the binary |
| **Auth notification providers (SendGrid, etc.)** | Env vars or appsettings on the **server** host |
| **Your ASP.NET application's JWT settings** | Your app's `appsettings.Development.json` — **not** the Aouda server config |

The Windows **release publish output does not include** `appsettings.json`. Defaults are in code; install tools pass bootstrap flags on the service command line.

---

## 8) Startup, shutdown, and slow opens

These three knobs are chosen together. The Derive incident that produced them had a 10 s compose `stop_grace_period` against an implicit 30 s host shutdown timeout, and an operator who restarted three times during a silent 50-minute open quarantined their own store.

| Setting | Default | Meaning |
| --- | --- | --- |
| `Aouda:ShutdownTimeout` | **120 s** | Bound to `HostOptions.ShutdownTimeout`. `IHostedService.StopAsync` is cancelled when this elapses. |
| `Aouda:DatabaseOpenTimeout` | **disabled** (`00:00:00`) | A wall-clock cancel around each database `OpenAsync`. Leave it disabled: a genuinely slow open should finish, not quarantine. |
| `Aouda:DatabaseOpenSlowWarning` | **30 s** | After this long, a Warning names the database and says not to restart. `00:00:00` disables the warning. |

**Orchestrator grace must outlive the host timeout.** Set `stop_grace_period` (Compose) or `terminationGracePeriodSeconds` (Kubernetes) to `ShutdownTimeout` **plus a margin**. This repository's reference compose files use **130 s** (120 s + 10 s). If grace is *shorter* than the host timeout, the orchestrator SIGKILLs before the host has finished waiting — checkpoints and snapshots are abandoned, and the next open pays crash recovery.

Worked Compose example (the 120 s default can be omitted; shown here so the two numbers are visible together):

```yaml
services:
  aouda:
    image: ghcr.io/aoudadb/aouda-server
    stop_grace_period: 130s
    environment:
      AOUDA_DATAPATH: /data
      AOUDA_SHUTDOWNTIMEOUT: "00:02:00"
```

When the server is ready it logs `Start timings: …` — each start step's duration, the schema files and the slowest one's database
(**BL-1467, 0.15.0**).

**Slow opens.** A Warning at 30 s means the open is still running — watch `docker logs -f`, do not restart to "unstick" it. Three process deaths *after* the open has chosen a path (`OpenPathDecided`) quarantine the database as `OpenKilled`. Recover with one command:

```bash
aouda databases unquarantine --name <db>
```

or `POST /api/databases/{db}/unquarantine`. Inspect first with `aouda databases inspect --name <db>`.

---

## 9) Quick reference by role

| Role | What to configure | Where |
| --- | --- | --- |
| **End user (Setup installer)** | Port, data folder, admin account | Interactive prompts only |
| **App developer** | API URL, API keys, auth DB | Your application config + Studio |
| **Operator** | Memory, backups, cluster | Studio or `/admin/*` APIs |
| **DevOps / CI** | Image env vars, Helm values, service `binPath` | `AOUDA_*`, CLI flags, K8s manifests |
| **Engine contributor** | Full surface while hacking | Repo `src/Aouda.Server/appsettings.json` (dev only) |

---

## 10) Resource governance settings

Every key below was read out of `src/Aouda.Server/Configuration/`; the defaults are the shipped values.

| Key | Default | What it does |
|---|---|---|
| `Aouda:Cpu:ConfiguredCores` | unset | Overrides CPU detection. Set it when the process is co-tenanted and no cgroup quota is available — see [Sizing](sizing.md#sizing-cpu). |
| `Aouda:Cpu:OversubscriptionFactor` | `2.0` | Ceiling on total granted parallelism as a multiple of schedulable cores. |
| `Aouda:Memory:ForegroundQuiescenceWindow` | see `MemoryBudgetSection` | How long after the last foreground unit finishes before background work returns to full rate. |
| `Aouda:Memory:PageCacheEnabled` | unset | Unset: **on**, within its `MaxPageCacheBytes` (`T12`) share (**ColumnarRead, 0.3.0** — it was off in `Constrained`, the resource mode every database started in; the modes are deleted, **WorkloadCore S17, 0.3.0**). `false` turns it off; `true` is the default said out loud. |
| ~~`Aouda:Memory:ResourceMode`~~ | — | **Removed (WorkloadCore S17, 0.3.0)** with the resource mode: the engine no longer classifies itself `Constrained` / `Balanced` / `Abundant`, and its buffering thresholds are one formula on every host (see [Sizing](sizing.md#the-buffering-thresholds-are-one-formula-in-every-deployment-workloadcore-s17-030)). A server still configured with it logs a warning at boot. Was: pinned the resource state instead of measuring it. |
| `Aouda:Query:MaxResultRows` | `1000000` | The most rows a read may reach: a `/query` whose `offset + limit` passes it is refused `400 QUERY_LIMIT_OUT_OF_RANGE` at `/offset`, and a server set below `1000` refuses a `/query` with no `limit` (the default page is 1 000 rows). (**MemExact, next train**) The whole-result read of a materialized query it also bounded (`POST …/materialized-queries/{name}/query`, `400 RESULT_TOO_LARGE`) is retired: a result is read through `/query`, a page at a time. A table read whole as frames goes through `POST …/tables/{name}/export`, which streams and is not held to it. It does not hold the server's own reads of who is asking — a credential, a principal's standing, the principal store — so a value below the number of principals or roles locks no one out. See [Query limits](defaults-reference.md#query-limits). |
| `Aouda:Query:MaxBatchBytes` | `4194304` (4 MiB) | The upper bound of the variable-width bytes (strings) one batch of a query's stage may hold. See [Query limits](defaults-reference.md#query-limits). |
| `Aouda:Query:MaxSpillBytes` | `17179869184` (16 GiB) | The bytes one query's joins may write to spill files; past it `400 QUERY_SPILL_LIMIT_EXCEEDED`. See [Sizing](sizing.md#query-memory). |
| `Aouda:Spill:Directories` (**MemExact, next train**) | the database's `tmp/spill` | Where a query's and a rebuild's spill files are written, a file at a time in turn over the list. A full directory refuses that one query `507 DISK_FULL`; the server goes on. See [Defaults reference](defaults-reference.md) and [Sizing](sizing.md#query-memory). |
| `Aouda:Spill:FloorBytes` (**MemExact, next train**) | the larger of `1 GiB` and 5 % of the volume | What a spill leaves free on a spill directory that shares a database's data volume, for the database's own writes; a spill below it is refused `507 DISK_FULL`. A directory that reaches the data volume through a symlink or a bind mount shares it (Linux: compared by the filesystem's device, not by the path). |
| `Aouda:Query:CursorLifetime` | `24:00:00` | How long a `nextCursor` stays valid; an older one is `400 QUERY_CURSOR_INVALID`. |
| `residency.hotOnlyBackstop` | `RefuseWrites` | **Per table, not server config.** What a `HotOnly` pin does when honouring it would breach the ceiling — see [Hot/Cold](hot-cold.md#when-a-pin-cannot-be-honoured). |

## 11) Auth maintenance

| Key | Default | What it does |
|---|---|---|
| `Aouda:Auth:ExpirySweepIntervalMinutes` | `5` | How often expired rows are deleted from the auth tables that carry a deadline: `_sessions`, `_revoked_tokens`, `_refresh_tokens`, `_mfa_challenges`, `_password_reset_tokens` (**BL-616, 0.1.37**). Zero or negative **disables** the sweep. |

⚠️ **Leave the sweep on unless you have a reason.** All five of those tables are pinned
`HotOnly` (auth storage is a system tier — an authenticated request must never wait on disk for a
credential), and the default `hotOnlyBackstop` of `RefuseWrites` means that when a pin's budget runs
out, **auth writes are refused**: no sign-ins, no token refresh, no key minting. The growth is
proportional to login volume, so the busiest deployment hits it first. Disabling the sweep is
supported — a deployment that keeps expired rows for forensics may want it — but it is an explicit
trade, and the server logs a warning at startup when it is off.

ℹ️ **Every auth database is swept, including the server auth database.** The sweep covers each
application auth database *and* the server auth database (`_serverauth` by default), which carries
the same five tables for server-admin sessions, refresh tokens and MFA challenges. Databases are
enumerated on every pass, so one created at runtime is swept without a restart, and one that fails
does not stop the others.

ℹ️ **In a replica set, only the primary sweeps.** A secondary does not delete rows from a database
it is replicating — the deletions reach it through replication, like any other write. Nothing needs
configuring for this; the sweep reads the node's role.

ℹ️ **`_api_keys` is deliberately not swept**, though it also has an `expires_at`. That column is
nullable there (`null` means *never expires*), and a key's row is an administrative record: an
expired key is *refused* at validation time, but the row stays so it still appears in the admin
listing as expired rather than vanishing. `_audit_log` is not swept either — it is the one auth
table left demotable on purpose, so unbounded growth pages to disk instead of exhausting a pin.

## Related docs

- [Defaults Reference](defaults-reference.md) — every derived default (memory, bulk load, partitioning), worked at several host sizes
- [Server multi-database](server-multi-database.md) — per-database config keys and API surface
- [Studio guide — Aouda.Setup](studio.md#12-aoudasetup-installer) — interactive install sequence
- [Deployment](../deployment/index.md) — Docker, Kubernetes, Windows Service
- [Replication](replication.md) — replica set and archive settings
- [Backup](backup.md) — archive and scheduled backup configuration
- [Direct client access](direct-client-access.md) — `Aouda:Listeners:DataPlane:Bind`, per-listener CORS, identity quotas, named-query cost caps
