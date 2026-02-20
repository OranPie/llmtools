# Config

`toolpack` loads config from:
1. `--config <path>`
2. `<root>/toolpack.yaml` or `<root>/toolpack.yml`
3. `<root>/toolpack.json`

Minimal JSON config:

```json
{
  "scan": {"ignore": [".git", "node_modules", "target", "state"]},
  "read": {"max_bytes": 1048576, "encodings": ["utf-8", "utf-16", "latin-1"]},
  "search": {"max_hits": 100},
  "edit": {"default_dry_run": true, "max_files_per_apply": 500},
  "mission": {"default_budget_token": 8000, "default_budget_sec": 120, "default_budget_cmd": 25},
  "agent": {"default_num_agents": 4, "creative": true, "brave_mode": false},
  "broker": {
    "enabled": true,
    "protocol_version": "TPX-1",
    "llm_escalation": {"enabled": true, "confidence_threshold": 0.65, "max_local_files": 150, "stale_after_hours": 24}
  },
  "context": {"auto_save": true},
  "summary": {"max_files": 80, "stale_after_hours": 48},
  "run": {"max_retries": 0, "retry_delay_ms": 200},
  "policy": {"require_dry_run_before_edit": true, "block_destructive_commands": true, "confidence_floor": 0.6, "brave_mode": false},
  "logging": {"enabled": true, "path": "state/logs/toolpack-oplog.jsonl", "rotate_mb": 10, "retain_days": 7},
  "output": {"language": "zh-CN", "glyph_style": "detailed"},
  "state_dir": "state"
}
```

Set `TOOLPACK_STATE_DIR` to override state output folder.
