# Troubleshooting

- Missing PyYAML:
  - Use `toolpack.json` config, or install `PyYAML`.
- Missing httpx:
  - `fetch` falls back to urllib automatically.
- AST backend warning:
  - `tree-sitter` is optional; Python files still support token-safe rename.
- Slow scan on huge repo:
  - expand ignore list in config and run `repo delta` for incremental checks.
