---
title: "Replication and Clustering"
nav_order: 9
parent: "Guides"
---

# Replication and failover

{: .warning }
**Replication is not supported in any release of Aouda yet.** A replica cannot catch up after a disconnect, keeps streamed rows only in memory, and a primary's election and failover are not proven; run one node per database and protect data with [backups](backup.md). This page describes the code as it stands.

The rest of this page describes replication as the current release ships it: a replica set that
elects its primary, fails over without losing an acknowledged `w:majority` write, and replicates every table of a replicated database —
**tables without a primary key included, which are the default Aouda offers**. Every number on this page was measured in the HA lab gate
of that train (three to five members in containers over mutual TLS, a fault injected under write load, every member's rows compared
afterwards).

- [The shapes a set can take](#the-shapes-a-set-can-take) — pick one first
- [Set up a replica set](#set-up-a-replica-set) — certificates, configuration, start, check
- [What replicates](#what-replicates) and [keyless tables](#tables-without-a-primary-key-replicate)
- [Write concern and failover](#write-concern-and-failover) — what an acknowledgement promises
- [Reading from a replica](#reading-from-a-replica)
- [Automatic failover](#automatic-failover) — who may win, how long it takes
- [Failover by hand, the switchover, restoring a set](#failover-by-hand-the-switchover-restoring-a-set)
- [The tie-breaker](#the-tie-breaker) — the arbiter and the lease
- [Membership is static](#membership-is-static) and [one build on every member](#one-build-on-every-member)
- [What a member reports](#what-a-member-reports)
- [Configuration reference](#configuration-reference)
- [What the gate measured](#what-the-gate-measured) and [what is not in this train](#what-is-not-in-this-train)
- [Troubleshooting](#troubleshooting)

## The shapes a set can take

A replica set has **D data-bearing members and at most one tie-breaker** — a voting member that holds no data. One member is the
**primary**: it takes every write. The others are **replicas** (`Secondary`): each holds a copy of every replicated database, follows the
primary's log, and serves reads. Every voter — a data member, the arbiter, the lease — answers through one interface with one rule: **one
vote per term, written to its own disk before it is sent**. The shape is checked at start on every member (`SETTING_INVALID` at
`Aouda:ReplicaSet:TieBreaker` otherwise):

| Shape | Failover | What it survives | What it cannot survive |
|---|---|---|---|
| One data member | none (a standalone, or a one-member set); a tie-breaker is refused | — | the member |
| **Three data members** (or more) | automatic | any one member lost, killed, paused or cut off (any minority, with more) | a majority of the voters lost together |
| Two data members **and an arbiter** | automatic: the survivor wins with the arbiter's vote | either data member, or the arbiter | the arbiter lost together with one data member ([a tie-breaker lost for good](#a-tie-breaker-lost-for-good)) |
| Two data members **and a lease** in an S3-compatible store | automatic: the survivor wins with the lease's vote | either data member; the store, while both data members are up | the store unreachable from the survivor when the primary dies; a store that breaks conditional writes |
| Two data members, no tie-breaker | **by hand**: the replica never promotes itself; you promote it once the primary is stopped | either member, with your promote | — automatic failover is not offered |

A tie-breaker is refused when D is odd (it makes the voters even: the majority grows and no extra failure is tolerated). A `w:majority`
write is acknowledged by a majority of the **voters**, counted among the **data** members only: the tie-breaker never acknowledges a
write, never holds one and never becomes primary.

**Recommended:** three data members, each in its own failure domain. Choose two members and a tie-breaker when a third copy of the data
costs too much; choose two members by hand when you want no third anything and accept a person in the failover.

## Set up a replica set

### Step 1: mint the certificates

The members authenticate each other with **mutual TLS 1.3** on both replication ports (the stream port and the election port,
`ReplicationPort + 1`). A member refuses to start without its certificate, its key, the set's CA and a listen address; there is no
unauthenticated mode. Each member is on its own host (two members on one host are refused at start, `SETTING_INVALID`: a certificate
names a host). Mint a CA and one certificate per member, each naming its member's host:

```bash
aouda replication certs --member db-a.example.net:5433 --member db-b.example.net:5433 --member db-c.example.net:5433 --out ./replication-tls
```

This writes `replication-tls/ca.crt` (every node), `replication-tls/<host>/node.crt` and `node.key` (that node only) and
`replication-tls/ca-private/ca.key` (keep it off the nodes). The certificates are valid 90 days (`--days`); `/health` degrades 14 days
before they expire, and a renewed file is used without a restart (re-read every 60 s). Bring your own PKI if you have one: TLS 1.3, both the
server and client authentication key usages, a SAN naming the member's host and no other member's, no wildcard, an ECDSA P-256 / P-384
or RSA ≥ 2048 key. A peer without a valid certificate gets a TLS alert and nothing else, and the member logs
`replication peer refused: <REASON> from <endpoint>`.

### Step 2: configure every member

A set is `Aouda:ReplicaSet`, **identical on every member** — its `Name`, its `Members` and the timings — plus each member's own
`ThisNode:Address`, `Tls` and `ListenAddress`. As environment variables, on the first of three members:

```bash
# On every member: the set, named the same way everywhere.
export AOUDA_REPLICASET__NAME=orders-set
export AOUDA_REPLICASET__MEMBERS__0=db-a.example.net:5433
export AOUDA_REPLICASET__MEMBERS__1=db-b.example.net:5433
export AOUDA_REPLICASET__MEMBERS__2=db-c.example.net:5433

# On each member: itself, its certificate, the interface the replication ports bind.
export AOUDA_REPLICASET__THISNODE__ADDRESS=db-a.example.net:5433     # db-b… on the second, db-c… on the third
export AOUDA_REPLICASET__THISNODE__PRIORITY=10                         # optional: the preferred primary
export AOUDA_REPLICASET__LISTENADDRESS=10.0.0.5
export AOUDA_REPLICASET__TLS__CERTFILE=/etc/aouda/tls/node.crt
export AOUDA_REPLICASET__TLS__PRIVATEKEYFILE=/etc/aouda/tls/node.key
export AOUDA_REPLICASET__TLS__CAFILE=/etc/aouda/tls/ca.crt
```

`ThisNode:Address` must be one of `Members`, written as `Members` writes it (case included). The [configuration
reference](#configuration-reference) lists every setting; [Cloud and Hub](cloud-hub.md) has the same set as two data members and an
arbiter, and the Helm chart and `docker-compose.cluster.yml` lay one out.

### Step 3: start every member

```bash
aouda start --data-path /var/lib/aouda --bind 0.0.0.0:5000
```

Each member on an empty data directory, or each on the directory it had as a member of this set — never two members on copies of one
directory. A member on a new or empty data directory starts **unseeded**: it votes and stands for election only once it has heard every other member's answer, so a member that lost its disk can never vote twice in one term. The set elects a primary within a few election
timeouts of the last member's start (6–8 s in the gate at a 5 s timeout).

### Step 4: check it

```bash
aouda cluster status --server https://db-a.example.net:5000
```

prints this member's role, term, primary, the `w:majority` line and each database. `GET /admin/replication/status` is the same as JSON
([what a member reports](#what-a-member-reports)); ask the primary to see every member's lag. `GET /admin/replication/topology` lists the
members, their roles and the read candidates, without credentials.

Then write to the primary and read from a replica. The examples on this page use a **table without a primary key** — the shape most of
Aouda's tables have: append-heavy, read by partition and a time range, deleted by retention. The declaration (`aouda.json`) names the
database and its schema file:

```json
{
  "version": 1,
  "databases": {
    "market": { "kind": "data", "schema": "market.aouda.schema.json" }
  }
}
```

and the schema file, `market.aouda.schema.json` beside it, declares the table — no primary key, a partition and a time cluster column:

```json
{
  "$schema": "https://aoudadb.github.io/schemas/aouda-schema.v1.json",
  "database": "market",
  "tables": {
    "quotes": {
      "columns": {
        "ticker": { "type": "String" },
        "time":   { "type": "Timestamp" },
        "bid":    { "type": "Double" },
        "ask":    { "type": "Double" }
      },
      "partitionKey":   [{ "column": "ticker" }],
      "clusterColumns": ["time"]
    }
  }
}
```

```http
POST https://db-a.example.net:5000/api/databases/market/tables/quotes/rows
Content-Type: application/json

{
  "database": "market",
  "table": "quotes",
  "columns": ["ticker", "time", "bid", "ask"],
  "data": [["ACME", "ACME"], ["2026-12-08T09:00:00Z", "2026-12-08T09:00:00Z"], [101.5, 101.5], [101.7, 101.7]],
  "writeConcern": "majority"
}
```

The two rows are identical, and both are kept — on every member. The answer carries a consistency `token`; present it on a replica's read
(`X-Aouda-Token`) and the replica answers once it holds the write — or, if it does not reach it within the read's wait, answers
`TOKEN_FETCH_PRIMARY` and serves nothing older ([Freshness](freshness.md)):

```http
POST https://db-b.example.net:5000/api/databases/market/query?readPreference=Secondary
X-Aouda-Token: <the insert's token>
Content-Type: application/json

{ "database": "market", "from": { "table": "quotes" },
  "select": [ { "expr": { "type": "colRef", "col": "ticker" } }, { "expr": { "type": "colRef", "col": "time" } },
              { "expr": { "type": "colRef", "col": "bid" } }, { "expr": { "type": "colRef", "col": "ask" } } ],
  "where": { "type": "call", "fn": "eq", "args": [ { "type": "colRef", "col": "ticker" }, { "type": "literal", "value": "ACME" } ] } }
```

Common setup mistakes, each refused at start or by the peers: `ThisNode:Address` not written as in `Members`; a certificate whose SAN is not
the member's host, or issued by another CA (`PEER_NOT_A_MEMBER` / `CERT_NOT_TRUSTED` on the peers); two members on one host; `Name`,
`Members` or the tie-breaker different on one member (`REPLICA_SET_MISMATCH`: its messages are dropped); a reused data directory.

## What replicates

- **Replication is per database.** A database's `replicationMode` (`aouda.json`, `databases.<db>.replicationMode`) is `Replicate` (the
  default) or `DoNotReplicate`. A `Replicate` database is on every data member, whole — every table, every row; a `DoNotReplicate` database
  is node-local: each member has its own, or none. There is no per-table or per-member selection. A database's mode cannot change on a
  member (`409 REPLICATION_MODE_CHANGE_REFUSED`): drop it and create it again in the mode you want.
- **`_settings` is node-local** on every member: a member's saved memory budgets, log levels and backup schedule are its own.
- **Every table of a replicated database replicates** — a table without a primary key, one with a `Recent` or `BestEffort` key, an edge
  table, a keyed table alike. Nothing is refused for its key, and nothing asks you to add one.
- **Durability levels**: a table at `strict` or `os` replicates; one at `unlogged` or `memory` writes no log, so its rows stay on the
  member that took them ([durability levels](write-durability.md)).
- **What is in the log reaches every member at its place in it**: inserts, updates, deletes, MERGE and upserts, DDL (a table's create,
  alter and drop), a database's create and drop, bulk loads (their files reach a replica before the load's closing frame), and a
  materialized query's create and drop — a replica maintains the query's result itself, from the rows it replicates.
- **A replica writes nothing.** Every write goes to the primary; one sent to a replica is refused (`503 READ_ONLY`, or `421 NOT_PRIMARY`
  when the member's copy became a replica while the write was on its way) and nothing of it is written. A member far behind — its position no longer in the primary's retained log — is sent an **image** of the database and
  continues from it (`REPLICA_IMAGE_INSTALLED`).

### Tables without a primary key replicate

A table without a primary key is the default Aouda offers, and it replicates like any other: appends, deletes by predicate, retention
deletes, updates. Each row of such a table — no key, a `Recent` or `BestEffort` key, or an edge table — keeps an **identity**, the id its
write logged, stored with the row in its segments wherever a flush, a merge or a bulk load puts it; a delete, an update, a MERGE or an upsert
names the rows it changes by that identity, so every member removes exactly the rows the primary removed — identical twins included, in
any tier. There is no in-memory key map or row-id index: the cost is **8 bytes per hot row** of such a table and about **1 % on disk**.
The same identity makes a [point-in-time restore](backup.md) of such a table exact past any flush.

In the gate, every row's workload held a keyless table — appends of 2–4 rows with one row written twice, and retention deletes by
partition and time — judged **as a multiset** (every row by its values, with its multiplicity) on every member after every fault: **no
acknowledged keyless write lost and no member different, in every counted run** (447 262 keyless appends and 75 782 retention deletes
acknowledged in the main gate alone). The kill-primary drill with a keyless, a `Recent`-keyed and an edge table, a replica killed in the
middle of its catch-up, met its row 10 / 10.

## Write concern and failover

A write's **write concern** says how many members hold it before it is acknowledged:

- **`w:1`** (`one`, the default): durable on the primary. A failover can lose it — the new primary never had it. A lost `w:1` write's
  token then reads `TOKEN_EPOCH_SUPERSEDED` on the new primary (every one of the 750 the gate lost and probed did), so a client can tell
  "lost in a failover" from "not yet replicated".
- **`w:majority`**: durable in the logs of ⌊N/2⌋ + 1 of the set's voting members, counted among the data-bearing ones, the primary included
  — fixed by the configuration, never by which replicas happen to be connected. **No acknowledged `w:majority` write was lost in any run of
  the gate**: kills, cuts, pauses, a restart storm, by-hand promotes on both sides of a partition, a wiped member, every row.
- **`w:all`**: every data-bearing member.
- **An `os` database takes `w:1` only.** At durability `os` a member's write is durable in the page cache only, so `majority` and `all` —
  asked by a write, or set as a database's or table's default — are refused, `400 WRITE_CONCERN_UNSUPPORTED_FOR_DURABILITY`.
- **A degraded `w:majority` write is a `w:1` write.** When the members do not acknowledge in time (`writeConcernTimeoutMs`, default 5 000 ms),
  `onWriteConcernTimeout` decides: `Fail` (unset, on a replica-set member) answers `504 WRITE_CONCERN_TIMEOUT` — the write is on the
  primary, not known to be on a majority; `Degrade` / `DegradeAndLog` answer success with `writeConcernStatus.wasDegraded: true`. Either
  way the write has only `w:1`'s promise: a failover can lose it.

Set the concern per database (`databases.<db>.writeConcern`), per table, or per request (`"writeConcern": "majority"` in the body);
[write durability](write-durability.md) has the precedence. The primary's status says whether a `w:majority` write can be achieved now
(`writeMajority`).

## Reading from a replica

A query goes to the node you send it to; `readPreference` (query parameter, or the `X-Read-Preference` header) says which roles may answer
it: `Primary` (the default), `PrimaryPreferred`, `Secondary`, `SecondaryPreferred`, `Nearest`, `Hidden`, `SecondaryWithMaxLag`. A node that
cannot serve the preference answers `421 Misdirected Request`. (**Freeze-1, next train**) Any other value is refused `400 INVALID_REQUEST` (it was read as
`Primary`), and each value has one spelling, matched exactly (`secondary` is refused; send `Secondary`). A replica serves what it has applied: present the write's consistency token (or a lag budget)
to read your own writes — [Freshness and replica consistency](freshness.md) has the tokens, `maxLagBytes` / `maxLagSeconds` and
`TOKEN_UNSATISFIED` / `TOKEN_FETCH_PRIMARY`. A **hidden** member (`ThisNode:Hidden`) holds the data, never becomes primary and serves only
`readPreference=Hidden` — an analytics copy. A member whose apply stopped refuses the database's reads (`503 REPLICA_APPLY_STOPPED`).

## Automatic failover

When the primary stops sending heartbeats for `ElectionTimeoutMs` (default 10 s), a replica stands for the next term. It wins only with a
majority of the voters, and a voter grants it only when:

- the voter has not voted in that term (one vote per term, on its disk before the answer);
- the candidate's log **dominates** the voter's on every replicated database — it holds the same root, at a `(last term, end)` at least the
  voter's, compared term first (a longer log of an older term is behind) — so the winner holds every write a majority acknowledged;
- the voter is **seeded and recovered** itself (a member restarted, or on a new disk, catches up before it votes or stands);
- the candidate's priority is not lower than the voter's own when the voter could stand and dominates it (`ThisNode:Priority`, 0–100,
  default 5; `0`, a hidden and a backup member never stand).

A candidate first asks a **pre-vote** (no term moves), so a member that was cut off and comes back does not depose a healthy primary.

**A primary that is cut off steps down by itself** (check-quorum): when it has not heard a majority within `ElectionTimeoutMs`, on its own
clock, it stops taking writes (`CHECK_QUORUM_STEP_DOWN`). The gate measured 5.28–5.95 s after the cut against a bound of
`ElectionTimeoutMs` + one heartbeat (6.0 s at 5 s / 1 s), in 40 of 40 runs. A paused primary that resumes acknowledges nothing it was sent
after its first contact with the new term.

**A deposed primary re-images.** When the old primary comes back it adopts the new term and follows. If its log has a tail past the point
where the new primary's history branched — writes it took that never reached a majority — it discards that tail
(`EPOCH_TAIL_DISCARDED`, logged) and installs an image of the database from a member that has the branch (`REPLICA_IMAGE_INSTALLED`).
The discarded writes are `w:1` writes (or degraded ones) and read `TOKEN_EPOCH_SUPERSEDED`. In the gate a deposed primary re-imaged in
2–10 runs of 10 depending on the drill (most often after a cut); re-imaging did not change the failover time.

**How long it takes** — from the primary's kill to the first write the new primary acknowledged:

| Timings | Runs | Median | Max |
|---|---|---|---|
| Election timeout 5 s, heartbeat 1 s (three members, or two and an arbiter) | 20 | **7.0 s** | **9.4 s** |
| The same, two members and an arbiter | 10 | 6.7 s | 7.6 s |
| The same, two members and the lease | 10 | 7.5 s | 12.7 s |
| **The defaults** (10 s / 2 s) | 3 | 13.4 s | 15.1 s |

A shorter `ElectionTimeoutMs` fails over sooner and steps down sooner on a slow link; the gate's slow-link drill (+200 ms, 1 % loss on the
primary) at 5 s / 1 s saw no election and no step-down. An election whose candidate must catch up first took longer: a primary lost right
after a database's drop, 6.1–14.2 s after the kill; a member that was cut off while the set wrote on and is the only one left that may
stand, 4.6–12.1 s after the cut healed — its stale tail discarded and re-imaged from the member ahead of it first, also when it had fallen
336 MB behind, past what that member's log still retained.

## Failover by hand, the switchover, restoring a set

A set of **two data-bearing members and no tie-breaker** never fails over by itself: an election needs
both votes, so while one member is silent the other moves no term and logs, once per outage,
`PRIMARY_UNREACHABLE set=<name> primary=<address> failover=by-hand: run 'aouda cluster promote --down <address>' on <self> once <address> is stopped`.
The primary keeps taking writes while its replica is gone (a `w:majority` write waits for both members, and then does what
`OnWriteConcernTimeout` says).

**Failover by hand** (the primary is lost):
1. Make sure the old primary is **stopped, or cut off from its clients**. A wrong `--down` — the old primary alive and serving clients —
   loses every `w:1` write it takes until it hears the new term; no `w:majority` write is lost either way.
2. On the replica: `aouda cluster promote --down <old primary's address>` (`POST /admin/cluster/promote` with `{"down"}`). If the old
   primary answers after all, the promote is an ordinary election (or `PROMOTE_REFUSED reason=primary alive`: step it down first). The answer
   names the new term and, per database, the replica's end and the old primary's end it last heard — the replication lag the promote gave
   up. A database listed with `"end": null` is one the replica does not hold: **the old primary drops it when it rejoins**, so copy what you
   need from it before you start it again.
3. Move the clients to the new primary.
4. Start the old primary: it adopts the new term, follows, and re-images a tail past the branch point (`EPOCH_TAIL_DISCARDED`); its
   unreplicated `w:1` writes read `TOKEN_EPOCH_SUPERSEDED`.

The two members' by-hand terms never collide (each takes a term of its own parity), so promotes on both sides of a partition give two
terms, and the set converges on the higher when it heals. A member promoted by hand that **restarts while the other is still down needs
the promote again**. A set with a tie-breaker, or with three or more data members, refuses `--down` (`no by-hand in this shape`): there the
promote is an election started on the member, and failover is automatic.

**The planned switchover** (maintenance on the primary): `aouda cluster step-down` on the primary (`POST /admin/cluster/failover`). It stops
taking writes (`NOT_PRIMARY`), waits — at most `ElectionTimeoutMs` — for the replica to hold every database's end, steps down, and the replica
is elected in the next term. Nothing acknowledged is lost, `w:1` included. `STEP_DOWN_REFUSED reason=replica behind` (naming the databases)
when the replica did not catch up in time, `reason=check failed` when the primary could not read its own logs' ends: the primary is the writer
of its term again (`details.writable: true`) — retry once the replica has caught up — unless a higher term, another demotion or a failure to reopen its logs
made it a replica meanwhile (`details.writable: false`, `details.demotedBy` says which); then the set elects a primary as after any step-down.

**Restoring a set** (a backup or a point-in-time recovery): run the restore **on the primary**. It replaces each replicated database with a
new root and answers once a majority holds it; the other members follow the new root. On any other member a restore is refused
(`503 READ_ONLY`).

The gate ran both by-hand drills (the primary killed, the primary cut off) 10 / 10: the replica held its term for twice the election
timeout, the promote made it the primary, and nothing acknowledged at `w:majority` was lost; promotes on both sides of a partition gave two
terms of two parities and the set converged on the higher, the lower side's tail discarded and re-imaged (10 / 10).

## The tie-breaker

Two data members fail over automatically only with a third voter that holds no data: **an arbiter** (an `aouda` server) or **a lease** (one
object in an S3-compatible store). The shapes and what each survives are in [the table above](#the-shapes-a-set-can-take).

### The arbiter (form 1)

An `aouda` server whose `ThisNode:Address` is the set's `Aouda:ReplicaSet:TieBreaker:Arbiter` — named identically on every member, and one of
`Members`. It votes and sends heartbeats over the election port, keeps its election state (`replication/election.state`, 72 bytes) in its
data directory, subscribes to no stream, serves none and never stands. Members configured with a different tie-breaker (or none) do not
vote together (`REPLICA_SET_MISMATCH`).

- **Configure it** like any member: the set's settings, its own `ThisNode:Address`, its certificate (minted with the others by
  `aouda replication certs`) and listen address. It needs a few MB and no disk beyond its data directory.
- **Run exactly one, on a host of its own.** Two processes answering as the arbiter — a clone, a copy of its data directory, a container
  platform's rolling update that starts the new one before the old is gone — can grant two candidates the same term. Never start one from a
  copy or a backup of an arbiter's directory. An arbiter that lost its directory is safe: it starts unseeded and votes again only after every
  other member answered it. The Helm chart runs it as a one-replica `StatefulSet` on a small persistent volume, never a `Deployment`.
- **It cannot survive** sharing a failure domain with a data member: losing that domain loses two of the three voters, and with them
  automatic failover.

### The Hub as the arbiter (form 2; contract only)

The Hub (after 1.0) is the tie-breaker of the sets it manages **by running form 1**: one `aouda` arbiter process per set, never a
re-implementation of the vote. Its contract:

- **H-1** One arbiter process per set, with its own data directory; its address is a member of that set and its `TieBreaker:Arbiter`, with a
  certificate for that address; the Hub's host is distinct from every data member's in each set.
- **H-2** **At most one instance per set, anywhere, ever running at once.** A Hub that moves an arbiter stops the old process (or proves it is
  gone) before it starts the new one, and moves its data directory with it or starts it empty. It never starts one from a copy or a backup of
  an arbiter's directory.
- **H-3** The Hub's own state (which sets it serves) never decides a vote; only the arbiter's election state does.

It cannot survive the Hub down at the same time as one data member of a set, nor a split Hub that runs a set's arbiter twice. Aouda ships
nothing Hub-specific: form 1 is the whole of its side.

### The lease in an S3-compatible store (form 3)

A single object in a bucket **is the third vote** of a set of two data members — no third machine. It
holds the highest term the lease has voted or abstained in and the member it voted for; a vote is one **conditional write** (`If-Match` on the
version just read), so of two members asking in one term at most one wins, whatever their timing. Nothing in it is a time: no clock decides a
vote, and no member compares its clock with another's or the store's.

```bash
export AOUDA_REPLICASET__TIEBREAKER__LEASE__URI=s3://aouda-ha/prod/orders-set.lease
export AOUDA_REPLICASET__TIEBREAKER__LEASE__S3__REGION=eu-west-1
# a store that is not AWS S3: an https endpoint, path style
# export AOUDA_REPLICASET__TIEBREAKER__LEASE__S3__SERVICEURL=https://s3.internal.example:9000
# export AOUDA_REPLICASET__TIEBREAKER__LEASE__S3__FORCEPATHSTYLE=true
```

- **What it does.** The primary renews the object every `HeartbeatIntervalMs` (one conditional write); the other member reads it (one
  read). A renewal that succeeded within `ElectionTimeoutMs` counts as hearing the tie-breaker, so a primary that loses its replica keeps
  writing while it renews, and one that hears neither steps down. When the primary is gone its renewals stop: after `ElectionTimeoutMs` the
  survivor's pre-vote and vote are granted by the lease and it becomes primary. A primary whose renewal finds a higher term steps down.
- **Generations.** The lease of generation `g` lives at `<key>.g<g>`; each member keeps the generation it uses in its election state, and the
  two learn each other's from every heartbeat. Generation `g` is created once, by one member (they take turns), after the other has
  recorded it. When a generation's object is missing for `ElectionTimeoutMs` — deleted, or its create lost — the next generation is created at
  the highest term either member holds, abstained (`TIEBREAKER_LEASE_GENERATION from=… to=… reason=absent`, then
  `TIEBREAKER_LEASE_RESEEDED generation=… term=…`): a deleted lease never lets a term be voted twice, and a delayed request lands on a key
  nobody reads. Objects of older generations stay in the bucket: you may delete every `<key>.g<n>` below the current one, which each data member's
  `GET /admin/replication/status` shows as `leaseGeneration`. When the two members show different
  generations, a generation round is under way or not yet heard by one of them: delete only below the lower of the two.
- **At start** each member probes the store on `<key>.probe-<node id>`: a second create with `If-None-Match: *` and a write with an `If-Match`
  no object has must both be refused (412). A store that accepts either **refuses the start**: `TIEBREAKER_LEASE_REFUSED reason=no conditional
  write`. A store that does not answer does not refuse the start; the lease counts as down until it answers.
- **One request per write.** Every lease write is sent once — SDK retries off, no connection reused — and a write whose answer was lost is
  read back and decided from what is read, never sent again.
- **Refusals** (`TIEBREAKER_LEASE_REFUSED reason=…`, the tie-breaker counts as down, the object is **never overwritten** — delete it, and the
  next generation replaces it): `truncated`, `length mismatch`, `bad magic`, `version <v> expected 1`, `flags <hex>`, `checksum mismatch`,
  `other set` (another set's object: its members, `Uri` or `ServiceUrl` differ), `generation`, and `term went back` (the object holds a lower
  term than this member wrote: it was rolled back).
- **What it assumes of the store**, and the probe checks only in part: (R-1) a conditional `PutObject` on one key is atomic — of two writes with
  the same `If-Match` at most one succeeds; (R-2) a read returns the last successful write. **Tested:** the lab's store (LocalStack 4.4) — the
  probe, the held-request cases (a create released after its object was used and deleted, a renewal held across a vote and across a delete)
  and 1 000 rounds of two members racing one term, with writes cut off after the store applied them: never two winners. AWS S3 documents
  both properties (strong read-after-write consistency, conditional writes) but was not tested by us; any other store is your assumption.
- **Costs:** one conditional write by the primary and one read by the replica per `HeartbeatIntervalMs` — about 2.6 million requests a month
  at the 2 s default — and a store round trip in each election; credentials on both data members.
- **It cannot survive:** a store without R-1 / R-2; an object **rolled back** (bucket versioning restoring an old version) or written by
  anything else holding the credentials; the store unreachable from the survivor when the primary dies (no automatic failover, and no
  by-hand promote in a set with a tie-breaker — see below). Do not let a lifecycle rule expire the key (an expired generation is replaced, but
  the tie-breaker is down until it is). Changing the `Uri` or the `ServiceUrl` makes it another set's lease: change it on both members.

### A tie-breaker lost for good

In a set of two data members and a tie-breaker, the primary and the tie-breaker lost **together** leave the survivor no automatic and no
by-hand path: it cannot win alone, and a by-hand promote is not offered in a set with a tie-breaker. The recourse is to reconfigure the
survivor to the two-member, by-hand shape. Two conditions make that safe, and both are needed:

1. **The old primary and the old tie-breaker never run again under the old configuration** — power the old primary off, stop the arbiter
   (or, for the lease, delete its object). While both can run, they can still elect each other.
2. **The survivor's first by-hand term is above every term the old pair used.** The old pair may have won terms with the tie-breaker's vote
   that the survivor never heard, and one of them may carry the term the survivor's promote would take: two writers of one term. The
   tie-breaker's state holds its last term.

The runbook, on the survivor:

1. Make sure of condition 1. Stop the survivor (`aouda stop`).
2. **If the arbiter's data directory can be read** (its disk, its volume, a copy made after it stopped): adopt its last term on the stopped
   survivor —
   ```bash
   aouda replication adopt-term --data-path /var/lib/aouda --from /mnt/old-arbiter/data
   ```
   It reads the arbiter's `replication/election.state` (a file of another version is refused by name, `FILE_FORMAT_REFUSED: kind=election-state …`),
   writes its term on the survivor with the vote cleared, never lowers a term, and is refused while a server holds the directory. An
   arbiter's file that is **not seeded** — it had lost its directory and not yet heard every member again — is refused too: its term is no
   bound on the terms the old pair won before the loss, so follow the branch below.
   For **the lease**, give `--from` the object of the set's **highest** generation (the higher `leaseGeneration` the two members' status
   last showed, or the highest `<key>.g<n>` in the bucket), downloaded from the store (for example
   `aws s3 cp s3://aouda-ha/prod/orders-set.lease.g7 lease.g7`); its term is adopted the same way, and an object the build cannot read is
   refused by name (`TIEBREAKER_LEASE_REFUSED reason=…`). Then delete the lease's objects, so the old pair can never vote with it again.
3. Reconfigure the survivor: `Members` the two data-bearing addresses (the old primary's stays named: it is the member that will be replaced),
   no `TieBreaker`. Start it; it opens as a replica.
4. Promote it by hand, naming the old primary down: `aouda cluster promote --down <old primary>`. Its term is above every term the old pair
   used.
5. Bring a new second member in on an **empty** data directory, under the two-member configuration (it bootstraps from the survivor). The old
   primary's directory must never rejoin as it is.

**If the tie-breaker's state cannot be read** (the arbiter's directory, or the lease's object), no term is known to be high enough. Promote by hand (steps 3–4) with no client writing, then make
every replicated database a new root before any client writes: take a backup of the survivor and restore it on the survivor — in a set, a
restore on the primary drops each database's old root and brings it back as a new one. Writes the old pair acknowledged that the survivor
never held then read `TOKEN_EPOCH_SUPERSEDED` by their root, and the old primary can rejoin only on an empty data directory.

## Membership is static

A replica set is its configuration: `Aouda:ReplicaSet`, identical on every member. There are no join, leave or drain calls
(`POST /admin/cluster/join`, `DELETE /admin/cluster/leave` and `POST /admin/cluster/drain/{nodeAddress}` answer `404`,
`PATCH /admin/cluster/config` `405`); `--join` and `--role` refuse the start (`SETTING_REMOVED`). (**Freeze-1, next train**: a cluster
record an older build saved in `_settings` can no longer be met — the data-directory format refuses every older directory — so nothing
looks for it and `CLUSTER_RECORD_IGNORED` is no longer logged.)

- **To change the members, the heartbeat interval or the election timeout**, change the configuration on every member and restart them.
- **To replace a member** (a lost disk, a new host): start the new one on an **empty** data directory under the set's configuration; it
  starts unseeded, bootstraps every replicated database from the primary, and votes once it has caught up (in the gate a wiped member was
  recovered 10.9–12.1 s after the wipe, and a set that lost its primary meanwhile elected only after it).
- **To take a node out of a set for good**: stop it, remove `Aouda:ReplicaSet`, and run
  `aouda replication clear-member --data-path <dir>` on its data directory. A member's data directory is marked a member's
  (`replication/election.state`): until it is cleared, every open that would write on it as a standalone — `aouda table backfill`, the
  embedded engine, a server started without the set's configuration — is refused, `MEMBER_DATA_DIRECTORY_REFUSED`. A cleared directory
  must never rejoin its set as it is: a member rejoins on an empty directory.

## One build on every member

The election protocol, the stream protocol and the data directory's format are each checked: a peer of another version is refused by
name (`ELECTION_PROTOCOL_REFUSED`, `STREAM_PROTOCOL_REFUSED found=… expected=…`) and a data directory of another format refuses the start
(`DATA_DIRECTORY_FORMAT_REFUSED`). **Before 1.0.0, every member runs the same build**: upgrade every member together, and an existing data
directory as [Upgrading](upgrading.md) says. **From 1.0.0** a set moves to the next minor release one member at a time, by the version
ranges below and the [compatibility policy](../clients/compatibility.md#replica-sets-one-member-at-a-time) (**Freeze-1, next train**).

**Version ranges (Freeze-1, next train).** From this release a member names, for every number the two replication ports compare, the
lowest and highest version it speaks: on the stream port (protocol 11) the stream protocol, the WAL segment header and the data-directory
format; on the election port (protocol 3) the election protocol. The other side answers with the highest version both speak, or refuses
naming both ranges as `<min>-<max>`:

```text
STREAM_PROTOCOL_REFUSED found=12-13 expected=11-11
ELECTION_PROTOCOL_REFUSED found=4 range=4-5 expected=3-3
```

In this release every range holds one value, so the behaviour is still exact match: **upgrade every member together**. What changes is
that a later release can tell this one which versions it speaks. From 1.0.0 each release's ranges include the previous minor's versions,
and while two versions run the set works at the highest one every member speaks; each release's notes say whether it can be rolled and in
which order ([compatibility policy](../clients/compatibility.md#replica-sets-one-member-at-a-time)). A member of 0.20.x is refused at its first
message on either port: `STREAM_PROTOCOL_REFUSED found=10 expected=11-11` here (`found=11 expected=10` on the 0.20.x side), and
`ELECTION_PROTOCOL_REFUSED found=2 expected=3-3`.

**The root budget is a 1.0 limit.** A member holds at most **256** replicated databases, live and dropped (the status route's
`rootBudget`): every election message carries each one, and the largest message at that budget fits the election port's frame. Raising
it needs a new election protocol version, which the version range lets a later release take one member at a time.

## What a member reports

`GET /admin/replication/status` (`Manage` on the server; `aouda cluster status`, `Aouda.Client`'s `GetReplicationStatusAsync`,
`@aouda/client`'s `admin.replication.status()`, Studio's `/cluster/replication` page) is this member's view, keyed by node id
([HTTP API](../reference/http-api.md#get-adminreplicationstatus)):

- `role`, `term` (the durable election term — the one counter writes are fenced with), the primary's address and node id, and on a primary
  `writeMajority` (`available` while it hears enough data members within `ElectionTimeoutMs` to achieve a `w:majority` write);
- `perDatabaseLag` — per database: the primary's position as this member knows it, this member's lag in bytes (`null` is *unknown*, never
  *no lag*), the applied position, `historyHead` (the log's last epoch: term, start and writer), `applyStopped` and `logIntakeStopped`;
- `members` — on the primary, every member with its node id, role, `recovering` flag and per-database position, lag and acknowledged
  position: **which replica is behind is read on the primary**;
- `leaseGeneration` when the tie-breaker is a lease.

Two stops are named, per database, while they last:

- **`applyStopped`**: a frame of the log could not be applied (an unknown tag, a stream that failed its integrity check twice). The
  member refuses the database's reads (`503 REPLICA_APPLY_STOPPED`), keeps appending its log, and logs
  `REPLICA_APPLY_STOPPED database=… position=… tag=… cause=…`. Remove the cause and restart the member, or re-bootstrap the database on it:
  `POST /admin/replication/bootstrap/{db}` (it receives an image from the primary and follows on from there).
- **`logIntakeStopped`** (`reason: disk-full`): the member's disk is full, so nothing more of the database is appended or acknowledged. It
  falls behind, counts toward no `w:majority` write and does not stand; free space and it resumes by itself (`LOG_INTAKE_STOPPED` /
  `LOG_INTAKE_RESUMED`). In the gate a replica whose 1 GiB volume filled under load resumed 10.5–11.5 s after the space was freed, with
  no restart and nothing lost.

`GET /health` reports a member unhealthy for a stopped apply, names a stopped log (`failStoppedDatabases`), and degrades it past `ReplicationLagDegradedBytes`
(default 10 MB of log) or its certificate's last 14 days. On `GET /api/admin/metrics`: `aouda.replication.role_state`,
`aouda.replication.lag_bytes`, `aouda.replication.connected_secondaries_count`, `aouda.replication.write_majority_available_state`,
`aouda.replication.apply_stops_total`, `aouda.replication.election_handshakes_total`. The log lines worth an alert: `ROLE_PROMOTED`,
`CHECK_QUORUM_STEP_DOWN`, `EPOCH_TAIL_DISCARDED`, `REPLICA_IMAGE_INSTALLED`, `PRIMARY_UNREACHABLE` (a two-member set waiting for your
promote), `VOTE_WITHHELD`, `PEER_IDENTITY_MISMATCH`, `TIEBREAKER_LEASE_REFUSED`.

## Configuration reference

All bind at start; a change is a restart of the member (and, for the set's own settings, of every member).

| Setting | Default | Notes |
|---|---|---|
| `Aouda:ReplicaSet:Name` | — | The set's name; unset means a standalone server. Identical on every member |
| `Aouda:ReplicaSet:Members` | — | Every member's `host:port` (its replication port), the arbiter included; each on its own host. Identical on every member |
| `Aouda:ReplicaSet:ThisNode:Address` | — | This member: one of `Members`, written as `Members` writes it (`SETTING_INVALID` otherwise) |
| `Aouda:ReplicaSet:ThisNode:Priority` | `5` | `0`–`100`; higher is preferred as primary; `0` never stands |
| `Aouda:ReplicaSet:ThisNode:Hidden` | `false` | Holds the data, never stands, serves only `readPreference=Hidden` |
| `Aouda:ReplicaSet:ThisNode:Backup` | `false` | Holds the data and never stands |
| `Aouda:ReplicaSet:ListenAddress` | — | **Required**: the IP literal both replication ports bind (a host name is refused) |
| `Aouda:ReplicaSet:ReplicationPort` | `5433` | The stream port; the election port is `ReplicationPort + 1` |
| `Aouda:ReplicaSet:Tls:CertFile`, `PrivateKeyFile`, `CAFile` | — | **Required**: this member's certificate and key, the set's CA (one or two during a rotation, never the system store); see [step 1](#step-1-mint-the-certificates) |
| `Aouda:ReplicaSet:HeartbeatIntervalMs` | `2000` | Identical on every member |
| `Aouda:ReplicaSet:ElectionTimeoutMs` | `10000` | Silence before a replica stands, and before a cut-off primary steps down. Identical on every member |
| `Aouda:ReplicaSet:TieBreaker:Arbiter` | — | The arbiter's member address, on every member ([form 1](#the-arbiter-form-1)) |
| `Aouda:ReplicaSet:TieBreaker:Lease:Uri`, `…:Lease:S3:*` | — | The lease object `s3://<bucket>/<key>` and its store ([form 3](#the-lease-in-an-s3-compatible-store-form-3)) |
| `databases.<db>.replicationMode` (`aouda.json`) | `Replicate` | `Replicate` or `DoNotReplicate`; cannot change on a member |
| `databases.<db>.writeConcern` | `One` | `One`, `Majority`, `All` (`Majority` / `All` refused at durability `os`) |
| `databases.<db>.writeConcernTimeoutMs` | `5000` | How long a `Majority` / `All` write waits |
| `databases.<db>.onWriteConcernTimeout` | `Fail` on a member | `Fail`, `Degrade`, `DegradeAndLog` — a degraded write has `w:1`'s promise |
| `Aouda:Health:Thresholds:ReplicationLagDegradedBytes` / `…UnhealthyBytes` | `10000000` / `60000000` | Health thresholds for a member's lag, in bytes of log |

Removed, and refused at start with `SETTING_REMOVED` naming the setting: `Aouda:ReplicaSet:KeyFile` (mutual TLS replaced it),
`ThisNode:Subscriptions` (replication is per database), `ThisNode:TemperatureProfile` and `ThisNode:HotTableHints` (nothing read them),
`Aouda:Join` / `--join` and `Aouda:Role` / `--role` (membership is static). The fencing token and its `X-Aouda-Fencing-Token` header are
gone: the term fences writes at each database's log.

## What the gate measured

The HA lab gate of Replication-Build-2 ran each drill under write load — `w:1` and `w:majority` writes mixed, a keyless table
in every run beside the keyed ones — then compared every member's rows (keyless tables as multisets) and probed every write. 10 runs a
row for the failover drills, 5 for the others, over mutual TLS, at a 5 s election timeout and a 1 s heartbeat.

- **Safety, every row:** no acknowledged `w:majority` write lost and no term with two writers in any counted run (421 runs across the
  gate's four rounds); every lost `w:1` write probed — 750 of them — read `TOKEN_EPOCH_SUPERSEDED`.
- **Met (24 of 25 rows; the 25th is a recorded row):** steady state on every shape; kill, cut (both directions and asymmetric) and pause
  of the primary on three members and on two members with an arbiter; a slow replica and a slow link (no false step-down); a replica killed; a restart storm; a wiped
  member and a wiped member while the set elects; by-hand failover (kill and partition) and promotes on both sides of a partition; the
  switchover on two and three members (a new primary 2.5–5.7 s after the answer); kill-primary with the lease and the lease's objects
  deleted, a store without conditional writes (refused at start), held and delayed lease requests; a tie-breaker lost for good; a bulk
  load, a catch-up, a full disk on a replica; a member without a certificate, with another member's certificate, with an expired one (both
  ports); a database dropped, or dropped and created again, before a failover; open transactions and bulk loads cut by a failover; a
  stale candidate — a member cut off while the set wrote on, then the only one left to stand with the member ahead of it — re-imaged and
  elected within the failover bound plus its image's time (20 / 20, cuts of 20–68 s), and the deposed primary, back past the branch point,
  re-imaged from that freshly imaged new primary 0.5–3.3 s after it asked (14 runs); keyless, `Recent`-keyed and edge tables across a
  failover.
- **Recorded:** re-images per failover, a replaced member's time without a vote, election handshakes during a storm (0.69–1.07 a second
  over the set, nothing after it while the members hear each other).

## What is not in this train

- **Membership changes at runtime** — a set is changed by configuration and restart.
- **Truncating a deposed primary's tail in place** — it re-images instead (measured above).
- **The Hub as the arbiter** — its contract is [form 2](#the-hub-as-the-arbiter-form-2-contract-only); the Hub ships after 1.0.
- **AWS S3 for the lease** — documented to keep both properties the lease needs, but tested only against the lab's S3-compatible store.
- **Mixed builds in one set** — see [one build on every member](#one-build-on-every-member).

## Troubleshooting

| Symptom | Cause | What to do |
|---|---|---|
| A write answers `503 READ_ONLY` or `421 NOT_PRIMARY` | It reached a replica, or a primary that has just been deposed | Send writes to the primary (`GET /admin/replication/topology`); retry once the set has one |
| A `w:majority` write answers `504 WRITE_CONCERN_TIMEOUT` | A majority did not hold it within `writeConcernTimeoutMs` — a member down or behind | The write is on the primary, not known to be on a majority. Read `members` on the primary's status; a failover may undo it |
| A token read answers `TOKEN_EPOCH_SUPERSEDED` | The write was `w:1` (or degraded) and lost in a failover | Write it again; use `w:majority` for writes that must survive a failover |
| A query answers `421 Misdirected Request` | The node cannot serve the read preference | Use the topology's read candidates, or another preference |
| No primary in a two-member set; `PRIMARY_UNREACHABLE … failover=by-hand` | Expected: that shape never fails over by itself | [Promote by hand](#failover-by-hand-the-switchover-restoring-a-set) once the old primary is stopped |
| `PROMOTE_REFUSED reason=…` / `STEP_DOWN_REFUSED reason=replica behind` or `check failed` | The promote or switchover was not safe now | The reason names why. A promote changed nothing; a refused step-down left the node the writer of its term (`details.writable: true`) or a replica (`false`, `details.demotedBy` says why). Retry when it no longer applies |
| A member never votes; `VOTE_WITHHELD`, `recovering: true` | It is unseeded or still recovering | Wait for it to hear every member and catch up; check its stream |
| `REPLICA_SET_MISMATCH`, `PEER_IDENTITY_MISMATCH`, `replication peer refused: …` | A member configured differently, or a certificate for another host | Make `Name`, `Members` and the tie-breaker identical everywhere; re-mint the certificate |
| `logIntakeStopped` with `disk-full` | The replica's disk is full | Free space; it resumes by itself |
| `applyStopped`, reads answer `REPLICA_APPLY_STOPPED` | A frame the member cannot apply | Fix the cause and restart, or `POST /admin/replication/bootstrap/{db}` on it |
| `MEMBER_DATA_DIRECTORY_REFUSED` | A member's data directory opened as a standalone's | Start it with the set's configuration, or `aouda replication clear-member` it for good |
| `TIEBREAKER_LEASE_REFUSED` | The lease store or its object (see the reasons in [form 3](#the-lease-in-an-s3-compatible-store-form-3)) | Fix the store; delete a refused object (the next generation replaces it) |

## See also

- [HTTP API](../reference/http-api.md): `GET /admin/replication/status`, `GET /admin/replication/topology`,
  `POST /admin/replication/bootstrap/{db}`, `POST /admin/cluster/promote`, `POST /admin/cluster/failover`, `GET /admin/cluster/config`.
- [CLI](../reference/cli.md): `aouda cluster promote | step-down | status`, `aouda replication certs | clear-member | adopt-term`.
- [Write durability](write-durability.md), [Freshness and replica consistency](freshness.md), [Backup and restore](backup.md),
  [Cloud and Hub](cloud-hub.md) (compose and Helm), [Kubernetes](../deployment/kubernetes.md), [Studio](studio.md).
