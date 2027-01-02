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
| After 1.0 | Upgrades in place within 1.x are the aim, **not in force**; the policy is not published and 1.0 has no date ([what 1.0 is meant to change](#what-10-is-meant-to-change)) |
| High availability | Replication with automatic failover is supported; its failure drills were measured for 0.19.0 ([high availability](#high-availability)) |
| Supported platform | Linux. Windows is built and not supported for production ([platforms](#platforms)) |
| Licence | {{ p.licence }} ([by artefact](#licence)) |
| Access | {{ p.early_access.status }} ([early access](#early-access)) |

## Versions
{: #versions }

Aouda ships as **release trains**. One version number covers the server (the archives and the image), the `aouda` command-line tool and the
.NET packages `Aouda.Client`, `Aouda.Client.Extensions.DependencyInjection`, `Aouda.Abstractions`, `Aouda.Embedded` and `Aouda.Testing`. The TypeScript client `@aouda/client` and Studio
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
- **Patches.** Since 0.2.0 there have been five patch releases (0.7.1, 0.9.1, 0.13.1, 0.17.1, 0.20.1), each made while its own minor
  release was the newest. No older release has been patched after a newer minor existed, so plan to move to the newest release rather than stay on one.

## Before 1.0
{: #before-10 }

Aouda is 0.x and keeps **no backward compatibility between releases**. A release may rename or remove a field, a route, a setting or a
command, and change a file format, with no alias for the old name and no migration. The [changelog](CHANGELOG.md) says what changed and what
the old form now gets. Concretely:

- **A data directory belongs to one format version.** A server that reads another version refuses the whole directory when it starts, older
  or newer, with `DATA_DIRECTORY_FORMAT_REFUSED: found=<n> expected=<m>`, and nothing is read. [Upgrading](guides/upgrading.md) lists every
  version and the line each one prints. Releases of the same format do open each other's: 0.20.1 starts on a 0.20.0 directory.
- **A dump and a load cross a release, with a limit.** `aouda dump` writes a directory of the data and `aouda load` reads it into a new, empty data directory ([Dump and load](guides/dump-load.md); a dump is not a backup, so take
  [backups](guides/backup.md) too). **But `aouda load` in 0.20.x reads dump version 2 only**, which is what 0.20.x writes. A dump written by
  0.19.0 or earlier is version 1 and is refused with `DUMP_VERSION_REFUSED`, and the 0.20.x `aouda dump` is refused by a 0.19.0 server's protocol
  version. So there is no dump and load from 0.19.0 to 0.20.x: read the rows out of the old server through its own API or SDK and insert
  them into the new one. Before you upgrade across a format change, try the move on a copy.
- **An SDK and a server of different protocol versions do not talk.** The request is refused `400 PROTOCOL_VERSION_UNSUPPORTED` and both
  SDKs stop for good. There is no window: use the SDK published with the server ([SDK compatibility](clients/compatibility.md#the-protocol-version-one-rule)).
- **A replica set runs one build on every member** ([Replication](guides/replication.md#one-build-on-every-member)), so a rolling upgrade
  across releases is not offered.

If you cannot take that, do not start on 0.x yet.

## What 1.0 is meant to change
{: #what-10-is-meant-to-change }

**Nothing in this section is in force.** The aim for 1.x is that an upgrade within it is made in place, with no dump and load. What
exactly stays compatible, and between which versions, will be a written policy; it is not published yet, and 1.0 has no date. Until both
exist, [before 1.0](#before-10) is all the compatibility you have.

## High availability
{: #high-availability }

**Replication is supported.** A replica set elects its primary and fails over without losing an acknowledged `w:majority` write. It is
three data members (or more), or two data members with a tie-breaker (an arbiter or a lease in an S3-compatible store). Two data members with
no tie-breaker fail over by hand. Every table at durability `strict` or `os` replicates, those without a primary key included; the rows of a
table at `unlogged` or `memory` stay on the member that took them. The members authenticate each other with
mutual TLS, and a member refuses to start without its certificate. How to set one up: [Replication and failover](guides/replication.md).

**What was measured.** The test gate for **0.19.0** ran each failure drill (a member killed, paused, cut off, wiped, its disk full) under write
load and compared every member's rows afterwards. In its 421 counted runs no acknowledged `w:majority` write was lost and no term had
two writers. 24 of the gate's 25 rows met their target; the other only records numbers. Every lost `w:1` write that was probed (750) read `TOKEN_EPOCH_SUPERSEDED`: see
[what the gate measured](guides/replication.md#what-the-gate-measured).

**Limits.**

- The gate's numbers are 0.19.0's. This page makes no claim that 0.20.x was run through the same gate.
- **0.19.0 had a defect that 0.20.0 fixed:** a replica that applied a bulk load could deadlock against its own background compaction, stop
  applying for good and report nothing.
- **The default write concern is `w:1`, and a `w:1` write can be lost in a failover**; a read by its token then answers `TOKEN_EPOCH_SUPERSEDED`.
  Use `w:majority` for a write that must survive one. It needs durability `strict`: an `os` database takes `w:1` only
  ([write concern](guides/replication.md#write-concern-and-failover)).
- One primary takes every write of a database, and every data member holds all of it: replication is for availability, not for scale-out.
- Membership changes at runtime, mixed builds in one set, and AWS S3 for the lease (tested against an S3-compatible store only) are not
  covered: [what is not included](guides/replication.md#what-is-not-included).

## Platforms
{: #platforms }

**Linux is the supported platform for a pilot**: the server in a container (the image is `linux/amd64` and `linux/arm64`) or under
systemd through `aouda service install`. **Windows is built but not supported for production**: no part of the release gate runs on Windows,
and three Windows items are open, wrong values in a storage test among them. Use Windows to develop against a server, not to hold data you need. The SDKs run wherever their runtime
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
| `Aouda.Client`, `Aouda.Client.Extensions.DependencyInjection`, `Aouda.Abstractions`, `Aouda.Testing` (NuGet) | MIT |
| `@aouda/client` (npm) | MIT |

The BSL 1.1 text is inside the `Aouda.Cli` and `Aouda.Embedded` packages. The server's archives and image do not carry it in 0.20.1, so read it
in one of those packages. This page does not summarise what the text permits or restricts: take any question about your use of it to your own
counsel. [Distribution and licensing](clients/distribution.md) lists the packages and how each is obtained.

## Early access
{: #early-access }

{{ p.early_access.status }} {% if site.early_access_contact and site.early_access_contact != "" %}{{ p.early_access.ask }} {% if site.early_access_contact contains "@" %}[{{ site.early_access_contact }}](mailto:{{ site.early_access_contact }}){% else %}<{{ site.early_access_contact }}>{% endif %}.{% else %}{{ p.early_access.no_contact }}{% endif %}

The documentation you are reading is public and describes the product as built. Nothing on this site is a commitment to support terms, a price or
a date: none is published.

## What Aouda does not do today
{: #not-today }

{% for l in p.not_today %}- {{ l }}
{% endfor %}- {{ p.mcp }}

The [comparison](compare.md) says where to choose something else. [Why Aouda](why-aouda.md#not-for-you) begins with who should not choose it, and gives each claim its evidence and its limit.

## Where to check what this page says

- [Changelog](CHANGELOG.md): every release, and what each changed.
- [Upgrading](guides/upgrading.md): every data-directory format and the refusal each prints.
- [SDK compatibility](clients/compatibility.md): the protocol version and what a client of another release gets.
- [Replication and failover](guides/replication.md) and [Deployment](deployment/index.md): high availability and the supported platform.
- [Distribution and licensing](clients/distribution.md): the packages and their licence files.
- [llms.txt]({{ "/llms.txt" | relative_url }}): the same facts as a short index for an agent.
