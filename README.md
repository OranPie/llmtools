# llmtools

Codex-oriented tooling pack for low-cost coding in long-context, large-codebase environments.

## Run without installation

```bash
python3 -m toolpack.toolpack.cli --help
```

## Main capabilities

- Context budgeting and packing (`ctx budget`, `ctx pack`)
- Repository intelligence for large codebases (`repo index`, `repo delta`, `repo slice`, `repo hotspots`)
- Delta-aware hotspot mode: `repo hotspots --changed-only --baseline-index <old-index>`
- Incremental index refresh with change detection: `repo refresh --index ... --state ...`
- Hybrid code search (`code grep-plus`)
- Structured refactors with dry-run first (`ast rewrite`, `ast refactor`)
- Large-command risk control (`run plan-cmd`, `run exec-plan`)
- Safe file creation without fragile heredoc (`file write`, `file render`)
- Advanced multi-language search (`search hybrid`, `search symbol`, `search refs`)
- Edit planning/apply workflow (`edit plan`, `edit apply`)
- Agent-native mission runtime (`mission compile`, `mission run`, `mission status`)
- Mission checkpoint/resume for long runs (`mission run --checkpoint ... --resume --max-nodes-per-run`)
- Persistent memory/replay/router (`memory`, `replay`, `router`)
- Multiagent prompt + cross-check + creative strategy (`agent prompts`, `agent check`)
- Skill self-improvement while coding (`agent skill-improve`)
- Glyph-codebase connection map (`glyph map`)
- Efficient context snapshots (`context save`, `context list`, `context load`)
- Stale-aware context summary cache (`ctx summarize`)
- Unified operation logging (`log tail`, `log stats`, `log failures`)
- Evidence outputs (`evidence trace`, `evidence emit`)
- Prompt composition (`prompt compose`)
- Plan completeness checks (`run plancheck`)
- Advanced fetch and presigned-url uploads (`fetch`, `upload`)
- TPX-1 broker protocol between caller and LLM (`--emit-protocol`, `--allow-llm`, `--session-id`)
- Long-run command resilience (`run exec-plan --checkpoint --resume --max-retries`)
