# Toolpack Design Enhancements (Codex-first)

This document captures next-level upgrades focused on long-context and very large codebases.

## Added now

- `repo hotspots` command to rank high-risk/high-complexity files from the index.
- Improved default ignore list to exclude `state/` from scans to avoid self-noise.

## Phase A: Context quality

1. **Context shard cache**
   - Cache per-file summaries keyed by `sha256`.
   - Reuse summaries across sessions and only refresh changed files.
2. **Budget-aware loader**
   - Reserve token buckets for: requirements, critical code, supporting evidence, and response.
   - Fail fast when query is too broad and suggest narrowing terms.
3. **Module-level distilled views**
   - Generate API-level summaries (public functions/classes + contracts) per module.

## Phase B: Large repo performance

1. **Parallel indexer workers**
   - Process file partitions in parallel, merge metrics and dependency graph.
2. **Delta-first operations**
   - `ctx pack`, `grep-plus`, and `hotspots` optionally consume only changed files first.
3. **Index compaction**
   - Keep full JSON index + compact binary/NDJSON form for faster repeated queries.

## Phase C: Safer refactors

1. **Rule packs for AST edits**
   - Versioned JSON rule bundles and deterministic application order.
2. **Pre-flight risk gate**
   - Block apply when diff blast radius exceeds threshold (files changed/lines changed).
3. **Auto verification hooks**
   - Optionally run targeted tests/linters after apply and attach results to edit report.

## Phase D: Evidence-first outputs

1. **Claim confidence score**
   - Score by evidence count, diversity of files, and recency (delta proximity).
2. **Conflict detector**
   - Flag contradictory evidence across files and output disagreement summary.
3. **Traceable answer bundle**
   - Emit machine-readable `claim -> evidence[path:line]` bundle for downstream tools.
