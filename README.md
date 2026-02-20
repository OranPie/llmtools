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
- Hybrid code search (`code grep-plus`)
- Structured refactors with dry-run first (`ast rewrite`, `ast refactor`)
- Large-command risk control (`run plan-cmd`, `run exec-plan`)
- Safe file creation without fragile heredoc (`file write`, `file render`)
- Evidence-trace outputs (`evidence trace`)
- Prompt composition (`prompt compose`)
- Plan completeness checks (`run plancheck`)
- Advanced fetch and presigned-url uploads (`fetch`, `upload`)
