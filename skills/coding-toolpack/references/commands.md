# Commands

## Broker Protocol
- `toolpack --root <repo> --json --emit-protocol ctx budget`
- `toolpack --root <repo> --json --emit-protocol --allow-llm agent check --goal "cross-module redesign"`
- `toolpack --root <repo> --json --session-id sprint42 --emit-protocol mission run --plan state/missions/demo.json --dry-run`

## Context
- `toolpack ctx budget --root <repo> --token-limit 64000 --reserve 8000`
- `toolpack ctx pack --root <repo> --query "auth flow" --max-files 30`
- `toolpack ctx summarize --root <repo> --index state/repo_index.json --output state/context_summaries.json --cache state/context_summary_cache.json`

## Safe File Ops
- `toolpack file write --root <repo> --path scripts/build.sh --stdin --apply`
- `toolpack file render --root <repo> --path out.txt --template-file templates/prompts/coding.md --var goal=ship --apply`
- `toolpack file read --root <repo> --path src/main.py --outline`

## Rich Search
- `toolpack search hybrid --root <repo> --query "retry timeout" --languages python,typescript --index state/repo_index.json`
- `toolpack search symbol --root <repo> --name RunState --kind class --languages python,rust`
- `toolpack search refs --root <repo> --symbol run_stepwise --languages python`

## Edit Workflow
- `toolpack edit plan --root <repo> --rule-file rules/rename.json --languages python --output state/edit_plan.json`
- `toolpack edit apply --root <repo> --plan state/edit_plan.json --apply --backup`

## Agent Runtime
- `toolpack mission compile --root <repo> --goal "implement feature X" --output state/missions/featx.json`
- `toolpack mission run --root <repo> --plan state/missions/featx.json --dry-run`
- `toolpack mission run --root <repo> --plan state/missions/featx.json --dry-run --checkpoint state/missions/featx.ckpt.json --max-nodes-per-run 2`
- `toolpack mission run --root <repo> --plan state/missions/featx.json --dry-run --checkpoint state/missions/featx.ckpt.json --resume`
- `toolpack mission status --root <repo> --run-id <run_id>`

## Multiagent Power
- `toolpack agent prompts --root <repo> --goal "optimize scoring engine" --num-agents 4 --creative --brave-mode`
- `toolpack agent check --root <repo> --goal "optimize scoring engine" --num-agents 4 --creative --output state/multiagent/check.json`
- `toolpack agent skill-improve --root <repo> --skill-dir skills/coding-toolpack --objective "self improve while coding"`

## Memory / Replay / Router
- `toolpack memory store --root <repo> --kind pattern --input '{"goal":"...","workflow":"...","outcome":"..."}'`
- `toolpack memory query --root <repo> --goal "similar task" --top-k 5`
- `toolpack replay save --root <repo> --run-id <run_id>`
- `toolpack replay run --root <repo> --trace state/replay/<run_id>.jsonl --dry-run`
- `toolpack router suggest --root <repo> --task-type "refactor runtime"`
- `toolpack router train --root <repo> --run-id <run_id>`

## Glyph + Context Store
- `toolpack glyph map --root <repo> --index state/repo_index.json --top 30 --render-lines`
- `toolpack context save --root <repo> --name sprintA --input '{"focus":"search","budget":"tight"}'`
- `toolpack context list --root <repo>`
- `toolpack context load --root <repo> --name sprintA`

## Repo Intelligence
- `toolpack repo index --root <repo> --output state/repo_index.json`
- `toolpack repo refresh --root <repo> --index state/repo_index.json --state state/repo_index.state.json`
- `toolpack repo delta --root <repo> --index state/repo_index.json`
- `toolpack repo slice --root <repo> --target service --target auth --depth 2`
- `toolpack repo hotspots --root <repo> --index state/repo_index.json --top 20 --min-lines 80`
- `toolpack repo hotspots --root <repo> --index state/repo_index.json --changed-only --baseline-index state/repo_index_prev.json`

## Command Cost Guard
- `toolpack run plan-cmd --root <repo> --cmd "<long command>" --strict --output state/cmd_plan.json`
- `toolpack run exec-plan --root <repo> --plan state/cmd_plan.json --log state/cmd_exec.jsonl`
- `toolpack run exec-plan --root <repo> --plan state/cmd_plan.json --checkpoint state/cmd_ckpt.json --resume --max-retries 2`

## Operation Logs
- `toolpack log tail --root <repo> --n 50`
- `toolpack log stats --root <repo> --since-hours 24`
- `toolpack log failures --root <repo> --since-hours 24`

## Search + Refactor
- `toolpack code grep-plus --root <repo> --pattern "TODO|FIXME"`
- `toolpack ast rewrite --root <repo> --pattern "old" --replacement "new"`
- `toolpack ast refactor --root <repo> --rename old_symbol:new_symbol`

## Evidence + Prompt + Plan
- `toolpack evidence trace --root <repo> --claim "retry logic exists"`
- `toolpack evidence emit --root <repo> --run-id <run_id>`
- `toolpack prompt compose --goal "implement cache" --template coding`
- `toolpack run plancheck --plan docs/plan.md`

## I/O helpers
- `toolpack fetch --url https://example.com/a.json --output-dir state/fetch`
- `toolpack upload --glob "dist/**/*.zip" --url-map presigned_urls.json`
