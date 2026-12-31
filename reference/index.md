---
title: "Reference"
nav_order: 7
has_children: true
---

# Reference

Low-level reference material for the Aouda wire protocol, type system, and error contracts.

| Document | Contents |
|---|---|
| [HTTP API](http-api.md) | Full wire protocol — every REST endpoint, request/response shapes, error codes; in parts, one page for each area |
| [OpenAPI document](openapi.json) | The wire surface as OpenAPI 3.1 (routes, parameters, statuses, body types), generated from the engine's wire snapshot of the release; the HTTP API reference is the canonical contract |
| [CLI](cli.md) | `aouda` commands: `plan`, `keys`, `whoami`, `login --oidc`, `policy explain` (**BL-1464, 0.16.0**) |
| [Timestamp Type](timestamp.md) | Timestamp semantics, storage format, query and comparison behavior |
| [Declaration Finding Codes](plan-codes.md) | Every code a refused start reports for its configuration: severity, stage, exit status, what to do (**BL-1463, 0.14.0**) |

Browser-tier closed list (guide, not wire): [What a browser-tier read cannot do](../guides/browser-tier-read-limits.md).

For auth-specific error codes and endpoint reference, see [Auth Reference](../auth/reference.md).
