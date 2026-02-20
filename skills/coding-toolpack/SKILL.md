---
name: coding-toolpack
description: Codex-focused toolkit for long-context coding and large-codebase workflows. Use when tasks need context budgeting, repository indexing/delta/slicing, richer search/edit workflows, mission graph compile/run, multiagent prompt generation/check, skill self-improvement while coding, memory/replay/router automation, glyph-based codebase mapping, context snapshot reuse, structured AST refactors, evidence tracing/emit, prompt composition, plan completeness checks, advanced HTTP fetch, or presigned URL uploads while coding.
---

# Coding Toolpack

Use this skill to keep coding sessions efficient on large repos with bounded context.

## Workflow

1. Run context budgeting before deep analysis:
   - `python3 -m toolpack.toolpack.cli ctx budget --root <repo>`
2. Build or refresh repository intelligence:
   - `python3 -m toolpack.toolpack.cli repo index --root <repo>`
   - `python3 -m toolpack.toolpack.cli repo delta --root <repo>`
3. Locate targets with mixed search:
   - `python3 -m toolpack.toolpack.cli code grep-plus --root <repo> --pattern "..." --symbol <name>`
4. Perform safe refactors with dry-run first:
   - `python3 -m toolpack.toolpack.cli ast rewrite --root <repo> --pattern "..." --replacement "..."`
   - `python3 -m toolpack.toolpack.cli ast refactor --root <repo> --rename old:new`
5. Emit evidence-based summaries:
   - `python3 -m toolpack.toolpack.cli evidence trace --root <repo> --claim "..."`

## Key Commands

- `ctx budget`: estimate context token usage and loading mode.
- `ctx pack`: build JSONL context bundle for a focused query.
- `repo index|delta|slice|hotspots`: large-codebase indexing, incremental updates, and hotspot prioritization.
- `code grep-plus`: regex + symbol search.
- `search hybrid|symbol|refs`: richer multi-language search with symbol/reference context.
- `ast rewrite|refactor`: dry-run/apply structural edits.
- `edit plan|apply`: rule-driven multi-language edit planning and controlled apply.
- `file write|write-lines|render`: safe file generation without fragile heredoc.
- `file read`: smart file reading with encoding fallback and optional outline extraction.
- `mission compile|run|status`: compile goals into mission DAG and execute with budget/policy.
- `agent prompts|check`: generate subagent prompts and perform multiagent consensus checks.
- `agent skill-improve`: update skill guidance while coding (self-improvement loop).
- `memory store|query`: persist and recall successful/failed workflows.
- `replay save|run`: preserve deterministic traces and replay task steps.
- `router suggest|train|stats`: adaptive toolchain routing for repeated tasks.
- `glyph map`: map codebase hotspots into glyph-based situational view.
- `context save|list|load`: store and reuse compact run context snapshots.
- `prompt compose`: generate high-density coding prompts.
- `run plancheck|plan-cmd|exec-plan`: verify plans and split/execute long commands safely.
- `log tail|stats|failures`: structured operation logs and failure analysis.
- `evidence emit`: build machine-readable claim bundles from mission results.
- `fetch`: advanced HTTP fetch (httpx when available; urllib fallback).
- `upload`: locate files and upload with presigned URL mappings.
- `skill sync`: regenerate `agents/openai.yaml` from SKILL frontmatter.

## References

- Command reference: `references/commands.md`
- Config and defaults: `references/config.md`
- Failure handling: `references/troubleshooting.md`

## Scripts

Use wrappers in `scripts/` for common operations:
- `scripts/index_repo.sh`
- `scripts/context_pack.sh`
- `scripts/refactor_rename.sh`
