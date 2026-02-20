# Config

`toolpack` loads config from:
1. `--config <path>`
2. `<root>/toolpack.yaml` or `<root>/toolpack.yml`
3. `<root>/toolpack.json`

Minimal JSON config:

```json
{
  "scan": {"ignore": [".git", "node_modules", "target", "state"]},
  "output": {"language": "zh-CN", "glyph_style": "detailed"},
  "state_dir": "state"
}
```

Set `TOOLPACK_STATE_DIR` to override state output folder.
