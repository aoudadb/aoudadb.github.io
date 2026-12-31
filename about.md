---
title: "About"
nav_order: 8
description: "How mature Aouda is: the latest release and the history of releases, what a release may break before 1.0, high availability, the supported platform, the licence of each artefact, and how to get access"
---
{% assign p = site.data.positioning %}
# About Aouda: maturity, versions, licence and access

{{ p.kind }}

This page says how mature it is, so that you can decide whether to depend on it: which version is current, what a release is allowed to break,
whether it runs as a high-availability set, which platform is supported, under what licence each artefact is released, and how to get it. It
was written against release **0.20.1** and says so wherever a fact depends on a release. What the product claims, and where each claim stops,
is on the [home page](index.md#what-aouda-claims-and-where-each-claim-stops).

## At a glance
{: #at-a-glance }

| | Today |
|---|---|
| Latest release | 0.20.1, tagged 2026-12-31 ([history](#versions)) |
| Stage | Early access, and pre-1.0: every version is 0.x ([what that allows](#before-10)) |
| Between releases | No backward compatibility: a data directory of another format is refused whole, and an SDK of another protocol version is refused ([before 1.0](#before-10)) |
| After 1.0 | A compatibility rule is decided and **not in force**; 1.0 has no date ([what 1.0 is meant to change](#what-10-is-meant-to-change)) |
| High availability | Replication is supported; its gate was measured on 0.19.0 ([high availability](#high-availability)) |
| Supported platform | Linux. Windows is built and not supported for production ([platforms](#platforms)) |
| Licence | {{ p.licence }} ([by artefact](#licence)) |
| Access | {{ p.early_access.status }} ([early access](#early-access)) |

## Versions
{: #versions }

Aouda ships as **release trains**. One version number covers the server (the archives and the image), the `aouda` command-line tool and the
.NET packages `Aouda.Client`, `Aouda.Abstractions`, `Aouda.Embedded` and `Aouda.Testing`. The TypeScript client `@aouda/client` and Studio
are separate repositories with their own version numbers, published after the server; [SDK compatibility](clients/compatibility.md#versioning-model)
says which go together. Two numbers decide whether two parts of a system can talk or read each other's files: the **protocol version** (one
number, `5` in 0.20.x, that a server and every SDK must share) and the **data-directory format** (`30` in 0.20.x).

| Release | Date | Protocol version | Data-directory format |
|---|---|---|---|
| 0.14.0 | 2026-11-15 | 2 | 18 |
| 0.15.0 | 2026-11-16 | 2 | 18 |
| 0.16.0 | 2026-11-18 | 2 | 19 |
| 0.17.0 | 2026-11-23 | 2 | 21 |
| 0.17.1 | 2026-11-23 | 2 | 21 |
| 0.18.0 | 2026-12-01 | 3 | 23 |
| 0.19.0 | 2026-12-14 | 4 | 28 |
| 0.20.0 | 2026-12-30 | 5 | 30 |
| 0.20.1 | 2026-12-31 | 5 | 30 |

Sources: dates are the [changelog](CHANGELOG.md)'s up to 0.19.0 and the release tags' for 0.20.0 and 0.20.1; the protocol versions are
[SDK compatibility](clients/compatibility.md#the-protocol-version-one-rule)'s; the formats are [Upgrading](guides/upgrading.md#the-bumps)'s.
Before 0.18.0 the protocol version was `2` and did not move when the wire contract did.

- **Cadence.** Nine releases between 2026-11-15 and 2026-12-31. In them the data-directory format changed five times and the protocol version three times. No
  release schedule is published: read the table as the record, not as a promise.
- **Patches.** The patch releases so far (0.7.1, 0.9.1, 0.13.1, 0.17.1, 0.20.1) each followed their own minor release directly. No older
  release line has been patched after a newer one existed, so plan to move to the newest release rather than stay on one.

## Before 1.0
{: #before-10 }

Aouda is 0.x and keeps **no backward compatibility between releases**. A release may rename or remove a field, a route, a setting or a
command, and change a file format, with no alias for the old name and no migration. The [changelog](CHANGELOG.md) says what changed and what
the old form now gets. Concretely:

- **A data directory belongs to one format version.** A server that reads another version refuses the whole directory when it starts, older
  or newer, with `DATA_DIRECTORY_FORMAT_REFUSED: found=<n> expected=<m>`, and nothing is read. [Upgrading](guides/upgrading.md) lists every
  version and the line each one prints.
- **A dump and a load cross a release, with a limit.** `aouda dump` writes a directory of the data and `aouda load` reads it into a new, empty data directory ([Dump and load](guides/dump-load.md); a dump is not a backup, so take
  [backups](guides/backup.md) too). **But `aouda load` in 0.20.x reads dump version 2 only**, which is what 0.20.x writes. A dump written by
  0.19.0 or earlier is version 1 and is refused with `DUMP_VERSION_REFUSED`, and the 0.20.x `aouda dump` is refused by a 0.19.0 server's protocol
  version. Today a 0.19.0 data directory therefore does not move into 0.20.x by dump and load; it is re-created from the system that fed it.
- **An SDK and a server of different protocol versions do not talk.** The request is refused `400 PROTOCOL_VERSION_UNSUPPORTED` and both
  SDKs stop for good. There is no window: use the SDK published with the server ([SDK compatibility](clients/compatibility.md#the-protocol-version-one-rule)).
- **A replica set runs one build on every member** ([Replication](guides/replication.md#one-build-on-every-member)), so a rolling upgrade
  across releases is not offered.

If you cannot take that, do not start on 0.x yet: the [limits](#not-today) and the next section say what changes and when.

## What 1.0 is meant to change
{: #what-10-is-meant-to-change }

**None of this is in force, and none of it is a promise yet.** It is the compatibility rule that has been decided for 1.x. The written
policy and its page are not published, 0.20.1 behaves as the section above says, and 1.0 has no date.

The decided rule is that an upgrade **within 1.x** is in place:

- a newer 1.x server opens the data directory of any older 1.x, either because the change is additive or because it upgrades the
  directory itself when it opens it;
- a newer 1.x server serves every client protocol version from 1.0's up;
- replicas speak a range of versions, so a replica set upgrades one member at a time;
- a dump made by a 1.x build loads into any later 1.x build.

The licence of 1.0 is announced when 1.0 is released ([licence](#licence)). Until the policy is published and 1.0 is released, treat
the section [before 1.0](#before-10) as the whole of the compatibility you have.

## High availability
{: #high-availability }

**Replication is supported.** A replica set elects its primary and fails over without losing an acknowledged `w:majority` write. It is
three data members (or more), or two data members with a tie-breaker (an arbiter or a lease in an S3-compatible store). Two data members with
no tie-breaker fail over by hand. Every table replicates, those without a primary key included. The members authenticate each other with
mutual TLS, and a member refuses to start without its certificate. How to set one up: [Replication and failover](guides/replication.md).

**What was measured.** The HA lab gate ran each failure drill under write load and compared every member's rows afterwards. In its four
rounds on **0.19.0** (421 counted runs) no acknowledged `w:majority` write was lost and no term had two writers. Of the 25 rows of the gate,
24 were met and the 25th is recorded. Every lost `w:1` write that was probed (750) read `TOKEN_EPOCH_SUPERSEDED`: see
[what the gate measured](guides/replication.md#what-the-gate-measured).

**Limits.**

- The gate's numbers are 0.19.0's. This page makes no claim that 0.20.x was run through the same gate.
- **0.19.0 had a defect that 0.20.0 fixed:** a replica that applied a bulk load could deadlock against its own background compaction, stop
  applying for good and report nothing.
- A `w:1` write can be lost in a failover, and a read by its token answers `TOKEN_EPOCH_SUPERSEDED`. Use `w:majority` for a write that must survive one.
- One primary takes every write of a database, and every member holds all of it: replication is for availability, not for scale-out.
- Membership changes at runtime, mixed builds in one set, and AWS S3 for the lease (tested against an S3-compatible store only) are not
  covered: [what is not included](guides/replication.md#what-is-not-included).

## Platforms
{: #platforms }

**Linux is the supported platform for a pilot**: the server in a container (the image is `linux/amd64` and `linux/arm64`) or under
systemd through `aouda service install`. **Windows is built but not supported for production**: no part of the release gate runs on Windows,
and three Windows defects are open. Use Windows to develop against a server, not to hold data you need. The SDKs run wherever their runtime
does: `@aouda/client` on Node and in browsers, `Aouda.Client` on .NET 10. [Deployment](deployment/index.md#supported-platform) has the full
statement.

## Licence
{: #licence }

{{ p.licence }}

What that means for each artefact in today's builds:

| Artefact | Licence |
|---|---|
| The server: its archives and image (`Aouda.Server`) | BSL 1.1 |
| The `aouda` command-line tool (the NuGet package `Aouda.Cli`), which carries the engine | BSL 1.1 |
| `Aouda.Embedded`, the engine inside your .NET process | BSL 1.1 |
| `Aouda.Client`, `Aouda.Abstractions`, `Aouda.Testing` (NuGet) | MIT |
| `@aouda/client` (npm) | MIT |

The text of the BSL 1.1 ships inside the packages that carry it. This page does not summarise what it permits or restricts: read the text
that came with the build you use, and take any question about your use of it to your own counsel. The licence of 1.0 is announced at launch;
this page changes then. [Distribution and licensing](clients/distribution.md) lists the packages and how each is obtained.

## Early access
{: #early-access }

{{ p.early_access.status }} {% if site.early_access_contact and site.early_access_contact != "" %}{{ p.early_access.ask }} {% if site.early_access_contact contains "@" %}[{{ site.early_access_contact }}](mailto:{{ site.early_access_contact }}){% else %}<{{ site.early_access_contact }}>{% endif %}.{% else %}{{ p.early_access.no_contact }}{% endif %}

The documentation you are reading is public and describes the product as built. Nothing on this site is a commitment to support terms, a price or
a date: none is published.

## What Aouda does not do today
{: #not-today }

{% for l in p.not_today %}- {{ l }}
{% endfor %}- {{ p.mcp }}

Each of the six claims on the [home page](index.md#what-aouda-claims-and-where-each-claim-stops) also carries its own limit.

## Where to check what this page says

- [Changelog](CHANGELOG.md): every release, and what each changed.
- [Upgrading](guides/upgrading.md): every data-directory format and the refusal each prints.
- [SDK compatibility](clients/compatibility.md): the protocol version and what a client of another release gets.
- [Replication and failover](guides/replication.md) and [Deployment](deployment/index.md): high availability and the supported platform.
- [Distribution and licensing](clients/distribution.md): the packages and their licence files.
- [llms.txt]({{ "/llms.txt" | relative_url }}): the same facts as a short index for an agent.
