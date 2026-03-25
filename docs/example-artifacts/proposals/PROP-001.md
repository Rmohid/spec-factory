---
proposal_id: PROP-001
title: Add JSON Output to Status Command
status: accepted
date: 2025-02-01
author: Marcus Rivera
---

## Problem Statement

The `spec-factory status` command currently outputs a human-readable text dashboard
showing artifact counts per type. Downstream automation scripts (the nightly build
reporter, the Slack notification bot, and the Grafana metrics exporter) need to parse
this output to extract counts. They do so with fragile regex patterns that break
whenever the display format changes. The last formatting change in December caused
three scripts to silently report zero counts for two days before anyone noticed.

There is no machine-readable output option. Scripts that need structured data must
either parse the text output or reimplement the counting logic themselves, which
creates duplicated logic that drifts out of sync with the canonical implementation
in the CLI.

## Proposed Change

Add a `--json` flag to the `spec-factory status` subcommand. When present, the command
will output a single JSON object to stdout containing the repository root path, the
active domain name, and a dictionary mapping each artifact type name to its file count.

The JSON schema will be:

```json
{
  "repo_root": "/path/to/repo",
  "domain": "ADR Pipeline",
  "counts": {
    "adr": 12,
    "proposal": 5,
    "review": 8,
    "bundle": 3
  }
}
```

The implementation requires adding one `argparse` argument and a conditional branch
in `cmd_status()` that calls `json.dumps()` instead of the text formatter. No new
modules, no new dependencies. The existing text output remains the default when
`--json` is not specified.

## Impact

The three downstream scripts can replace their regex parsing with `json.loads()`,
eliminating the fragile coupling to the display format. Future formatting changes to
the text output will not break automation. The Grafana exporter specifically benefits
because it can ingest the JSON directly without a transformation step, reducing its
code from 45 lines to 8. The change is backward compatible -- existing scripts that
do not use `--json` are unaffected.
