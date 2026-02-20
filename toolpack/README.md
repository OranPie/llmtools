# llmtools toolpack

A Codex-oriented toolkit for context budgeting, large-codebase indexing, structured search, and safe refactors.

## Quick start

```bash
python3 -m toolpack.cli --help
```

## New workflows

- Rich search: `toolpack search hybrid|symbol|refs`
- Rule-based edit flow: `toolpack edit plan` then `toolpack edit apply --apply`
- Smart file read: `toolpack file read --outline`
- Operation logs: `toolpack log tail|stats|failures`
- Mission runtime: `toolpack mission compile|run|status`
- Memory/replay/router: `toolpack memory`, `toolpack replay`, `toolpack router`
- Multiagent creativity + check: `toolpack agent prompts|check`
- Skill self-improve loop: `toolpack agent skill-improve`
- Glyph map + context snapshots: `toolpack glyph map`, `toolpack context save|list|load`
