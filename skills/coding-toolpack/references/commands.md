# Commands

## Context
- `toolpack ctx budget --root <repo> --token-limit 64000 --reserve 8000`
- `toolpack ctx pack --root <repo> --query "auth flow" --max-files 30`

## Repo Intelligence
- `toolpack repo index --root <repo> --output state/repo_index.json`
- `toolpack repo delta --root <repo> --index state/repo_index.json`
- `toolpack repo slice --root <repo> --target service --target auth --depth 2`
- `toolpack repo hotspots --root <repo> --index state/repo_index.json --top 20 --min-lines 80`
- `toolpack repo hotspots --root <repo> --index state/repo_index.json --changed-only --baseline-index state/repo_index_prev.json`

## Search + Refactor
- `toolpack code grep-plus --root <repo> --pattern "TODO|FIXME"`
- `toolpack ast rewrite --root <repo> --pattern "old" --replacement "new"`
- `toolpack ast refactor --root <repo> --rename old_symbol:new_symbol`

## Evidence + Prompt + Plan
- `toolpack evidence trace --root <repo> --claim "retry logic exists"`
- `toolpack prompt compose --goal "implement cache" --template coding`
- `toolpack run plancheck --plan docs/plan.md`

## I/O helpers
- `toolpack fetch --url https://example.com/a.json --output-dir state/fetch`
- `toolpack upload --glob "dist/**/*.zip" --url-map presigned_urls.json`
