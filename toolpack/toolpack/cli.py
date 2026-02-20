from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from . import __version__
from .ast_ops import load_rule_file, refactor_rename, rewrite
from .code_search import grep_plus
from .command_plan import load_plan, plan_command
from .config import load_config
from .ctx import build_budget, pack_context
from .evidence import trace_claims
from .file_ops import parse_kv_pairs, render_template_atomic, write_lines_atomic, write_text_atomic
from .output import dump_json, glyph_status
from .prompts import compose_prompt
from .repo import build_index, build_slice, compute_delta, find_hotspots, load_changed_paths_from_delta
from .runner import run_stepwise
from .run_checks import plancheck
from .skill_sync import generate_openai_yaml
from .uploader import load_url_map, locate_files, upload_with_presigned_urls
from .webfetch import fetch_urls, load_urls_from_file, parse_headers


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="toolpack", description="llmtools codex toolpack")
    parser.add_argument("--root", default=".", help="项目根目录")
    parser.add_argument("--config", default=None, help="配置文件路径")
    parser.add_argument("--json", action="store_true", help="仅输出 JSON")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True)

    ctx_parser = subparsers.add_parser("ctx", help="上下文预算与打包")
    ctx_sub = ctx_parser.add_subparsers(dest="ctx_cmd", required=True)

    ctx_budget = ctx_sub.add_parser("budget", help="估算上下文预算")
    ctx_budget.add_argument("--token-limit", type=int, default=64000)
    ctx_budget.add_argument("--reserve", type=int, default=8000)

    ctx_pack = ctx_sub.add_parser("pack", help="按查询打包上下文")
    ctx_pack.add_argument("--query", required=True)
    ctx_pack.add_argument("--max-files", type=int, default=30)
    ctx_pack.add_argument("--output", default="state/context_bundle.jsonl")

    repo_parser = subparsers.add_parser("repo", help="代码库索引与增量")
    repo_sub = repo_parser.add_subparsers(dest="repo_cmd", required=True)

    repo_index = repo_sub.add_parser("index", help="建立索引")
    repo_index.add_argument("--output", default="state/repo_index.json")

    repo_delta = repo_sub.add_parser("delta", help="计算增量")
    repo_delta.add_argument("--index", default="state/repo_index.json")
    repo_delta.add_argument("--output", default=None)

    repo_slice = repo_sub.add_parser("slice", help="生成目标子图")
    repo_slice.add_argument("--index", default="state/repo_index.json")
    repo_slice.add_argument("--target", action="append", required=True)
    repo_slice.add_argument("--depth", type=int, default=1)
    repo_slice.add_argument("--output", default=None)

    repo_hotspots = repo_sub.add_parser("hotspots", help="输出高复杂度热点文件")
    repo_hotspots.add_argument("--index", default="state/repo_index.json")
    repo_hotspots.add_argument("--top", type=int, default=20)
    repo_hotspots.add_argument("--min-lines", type=int, default=80)
    repo_hotspots.add_argument("--changed-only", action="store_true", help="只输出新增/修改文件中的热点")
    repo_hotspots.add_argument("--delta-file", default=None, help="delta JSON 文件（包含 added/modified）")
    repo_hotspots.add_argument("--baseline-index", default=None, help="基线索引路径，用于实时计算 changed-only")

    code_parser = subparsers.add_parser("code", help="混合检索")
    code_sub = code_parser.add_subparsers(dest="code_cmd", required=True)
    grep_plus_parser = code_sub.add_parser("grep-plus", help="文本+符号检索")
    grep_plus_parser.add_argument("--pattern", required=True)
    grep_plus_parser.add_argument("--symbol", default=None)
    grep_plus_parser.add_argument("--kind", choices=["function", "class"], default=None)
    grep_plus_parser.add_argument("--max-hits", type=int, default=200)

    ast_parser = subparsers.add_parser("ast", help="结构化改写")
    ast_sub = ast_parser.add_subparsers(dest="ast_cmd", required=True)

    ast_rewrite = ast_sub.add_parser("rewrite", help="规则改写")
    ast_rewrite.add_argument("--pattern", default=None)
    ast_rewrite.add_argument("--replacement", default=None)
    ast_rewrite.add_argument("--language", default=None)
    ast_rewrite.add_argument("--rule-file", default=None, help="JSON 规则文件")
    ast_rewrite.add_argument("--literal", action="store_true", help="按字面替换，非 regex")
    ast_rewrite.add_argument("--apply", action="store_true")

    ast_refactor = ast_sub.add_parser("refactor", help="重构操作")
    ast_refactor.add_argument("--rename", required=True, help="old:new")
    ast_refactor.add_argument("--language", default=None)
    ast_refactor.add_argument("--apply", action="store_true")

    evidence_parser = subparsers.add_parser("evidence", help="证据链追踪")
    evidence_sub = evidence_parser.add_subparsers(dest="evidence_cmd", required=True)
    evidence_trace = evidence_sub.add_parser("trace")
    evidence_trace.add_argument("--claim", action="append", required=True)
    evidence_trace.add_argument("--max-evidence", type=int, default=5)

    prompt_parser = subparsers.add_parser("prompt", help="提示词生成")
    prompt_sub = prompt_parser.add_subparsers(dest="prompt_cmd", required=True)
    prompt_compose_parser = prompt_sub.add_parser("compose")
    prompt_compose_parser.add_argument("--template", default="coding")
    prompt_compose_parser.add_argument("--goal", required=True)
    prompt_compose_parser.add_argument("--constraints", default="无")
    prompt_compose_parser.add_argument("--acceptance", default="功能正确并通过测试")
    prompt_compose_parser.add_argument("--context-budget", default="auto")
    prompt_compose_parser.add_argument("--template-dir", default="templates/prompts")
    prompt_compose_parser.add_argument("--output", default=None)

    file_parser = subparsers.add_parser("file", help="安全文件写入（替代 heredoc）")
    file_sub = file_parser.add_subparsers(dest="file_cmd", required=True)

    file_write_parser = file_sub.add_parser("write")
    file_write_parser.add_argument("--path", required=True)
    file_write_parser.add_argument("--content", default=None)
    file_write_parser.add_argument("--stdin", action="store_true")
    file_write_parser.add_argument("--apply", action="store_true")
    file_write_parser.add_argument("--backup", action="store_true")

    file_lines_parser = file_sub.add_parser("write-lines")
    file_lines_parser.add_argument("--path", required=True)
    file_lines_parser.add_argument("--line", action="append", required=True)
    file_lines_parser.add_argument("--apply", action="store_true")
    file_lines_parser.add_argument("--backup", action="store_true")

    file_render_parser = file_sub.add_parser("render")
    file_render_parser.add_argument("--path", required=True)
    file_render_parser.add_argument("--template-file", required=True)
    file_render_parser.add_argument("--var", action="append", default=[])
    file_render_parser.add_argument("--apply", action="store_true")
    file_render_parser.add_argument("--backup", action="store_true")

    run_parser = subparsers.add_parser("run", help="运行检查")
    run_sub = run_parser.add_subparsers(dest="run_cmd", required=True)
    plancheck_parser = run_sub.add_parser("plancheck")
    plancheck_parser.add_argument("--plan", required=True)
    run_plan_cmd = run_sub.add_parser("plan-cmd", help="拆分高风险长命令")
    run_plan_cmd.add_argument("--cmd", required=True)
    run_plan_cmd.add_argument("--max-chars", type=int, default=800)
    run_plan_cmd.add_argument("--max-lines", type=int, default=40)
    run_plan_cmd.add_argument("--strict", dest="strict", action="store_true", default=True)
    run_plan_cmd.add_argument("--no-strict", dest="strict", action="store_false")
    run_plan_cmd.add_argument("--output", default=None)

    run_exec_plan = run_sub.add_parser("exec-plan", help="按步骤执行命令计划")
    run_exec_plan.add_argument("--plan", required=True)
    run_exec_plan.add_argument("--dry-run", action="store_true")
    run_exec_plan.add_argument("--continue-on-fail", action="store_true")
    run_exec_plan.add_argument("--log", default="state/cmd_exec.jsonl")

    skill_parser = subparsers.add_parser("skill", help="skill 元数据同步")
    skill_sub = skill_parser.add_subparsers(dest="skill_cmd", required=True)
    skill_sync = skill_sub.add_parser("sync")
    skill_sync.add_argument("--skill-dir", required=True)
    skill_sync.add_argument("--display-name", default=None)
    skill_sync.add_argument("--default-prompt", default=None)

    fetch_parser = subparsers.add_parser("fetch", help="高级 HTTP 抓取")
    fetch_parser.add_argument("--url", action="append", default=[])
    fetch_parser.add_argument("--url-file", default=None)
    fetch_parser.add_argument("--header", action="append", default=[])
    fetch_parser.add_argument("--output-dir", default="state/fetch")
    fetch_parser.add_argument("--timeout", type=int, default=20)
    fetch_parser.add_argument("--retries", type=int, default=3)
    fetch_parser.add_argument("--concurrency", type=int, default=8)

    upload_parser = subparsers.add_parser("upload", help="文件定位与预签名上传")
    upload_parser.add_argument("--glob", action="append", required=True, dest="globs")
    upload_parser.add_argument("--url-map", required=True, help="JSON 文件，键为文件名或路径")
    upload_parser.add_argument("--method", default="PUT")
    upload_parser.add_argument("--retry", type=int, default=3)
    upload_parser.add_argument("--header", action="append", default=[])

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    config = load_config(root, args.config)
    ignore_dirs = config.get("scan", {}).get("ignore", [])

    try:
        result = dispatch(args, root, config, ignore_dirs)
    except Exception as exc:  # noqa: BLE001
        error_payload = {"error": str(exc), "timestamp": datetime.utcnow().isoformat()}
        print(dump_json(error_payload))
        if not args.json:
            print(glyph_status({"执行": "fail", "诊断": "warn"}))
        return 1

    print(dump_json(result))
    if not args.json:
        print(glyph_status({"执行": "ok", "输出": "ok"}))
    return 0


def dispatch(args: argparse.Namespace, root: Path, config: dict, ignore_dirs: list[str]) -> dict:
    if args.command == "ctx":
        if args.ctx_cmd == "budget":
            return build_budget(root=root, token_limit=args.token_limit, reserve_tokens=args.reserve, ignore_dirs=ignore_dirs)
        if args.ctx_cmd == "pack":
            output_path = root / args.output
            return pack_context(
                root=root,
                query=args.query,
                max_files=args.max_files,
                ignore_dirs=ignore_dirs,
                output_path=output_path,
            )

    if args.command == "repo":
        if args.repo_cmd == "index":
            output_path = root / args.output
            return build_index(root=root, ignore_dirs=ignore_dirs, output_path=output_path)
        if args.repo_cmd == "delta":
            output_path = root / args.output if args.output else None
            return compute_delta(
                root=root,
                index_path=root / args.index,
                ignore_dirs=ignore_dirs,
                output_path=output_path,
            )
        if args.repo_cmd == "slice":
            output_path = root / args.output if args.output else None
            return build_slice(
                index_path=root / args.index,
                targets=args.target,
                depth=args.depth,
                output_path=output_path,
            )
        if args.repo_cmd == "hotspots":
            include_paths = None
            delta_payload = None
            if args.changed_only:
                if args.delta_file:
                    delta_path = root / args.delta_file
                    include_paths = load_changed_paths_from_delta(delta_path)
                elif args.baseline_index:
                    baseline_index = root / args.baseline_index
                    delta_payload = compute_delta(
                        root=root,
                        index_path=baseline_index,
                        ignore_dirs=ignore_dirs,
                    )
                    include_paths = set(delta_payload.get("added", []) + delta_payload.get("modified", []))
                else:
                    raise ValueError("启用 --changed-only 时必须提供 --delta-file 或 --baseline-index")

            result = find_hotspots(
                index_path=root / args.index,
                top_n=args.top,
                min_lines=args.min_lines,
                include_paths=include_paths,
            )
            if delta_payload is not None:
                result["delta_summary"] = delta_payload.get("summary", {})
            return result

    if args.command == "code" and args.code_cmd == "grep-plus":
        return grep_plus(
            root=root,
            pattern=args.pattern,
            ignore_dirs=ignore_dirs,
            symbol=args.symbol,
            symbol_kind=args.kind,
            max_hits=args.max_hits,
        )

    if args.command == "ast":
        dry_run = not args.apply
        if args.ast_cmd == "rewrite":
            pattern = args.pattern
            replacement = args.replacement
            language = args.language
            regex_mode = not args.literal

            if args.rule_file:
                rule = load_rule_file(root / args.rule_file)
                pattern = rule.get("target", pattern)
                replacement = rule.get("replacement", replacement)
                language = rule.get("language", language)
                regex_mode = rule.get("regex", regex_mode)

            if pattern is None or replacement is None:
                raise ValueError("rewrite 需要 --pattern 与 --replacement，或提供 --rule-file")

            return rewrite(
                root=root,
                ignore_dirs=ignore_dirs,
                pattern=pattern,
                replacement=replacement,
                language=language,
                dry_run=dry_run,
                regex_mode=regex_mode,
            )

        if args.ast_cmd == "refactor":
            if ":" not in args.rename:
                raise ValueError("--rename 需采用 old:new 形式")
            old_name, new_name = args.rename.split(":", 1)
            return refactor_rename(
                root=root,
                ignore_dirs=ignore_dirs,
                old_name=old_name,
                new_name=new_name,
                dry_run=dry_run,
                language=args.language,
            )

    if args.command == "evidence" and args.evidence_cmd == "trace":
        return trace_claims(
            root=root,
            claims=args.claim,
            ignore_dirs=ignore_dirs,
            max_evidence_per_claim=args.max_evidence,
        )

    if args.command == "prompt" and args.prompt_cmd == "compose":
        template_dir = root / args.template_dir if args.template_dir else None
        result = compose_prompt(
            template_name=args.template,
            goal=args.goal,
            constraints=args.constraints,
            acceptance=args.acceptance,
            context_budget=args.context_budget,
            template_dir=template_dir,
        )
        if args.output:
            output_path = root / args.output
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(result["rendered"], encoding="utf-8")
            result["output_path"] = output_path.as_posix()
        return result

    if args.command == "file":
        if args.file_cmd == "write":
            if args.stdin:
                content = sys.stdin.read()
            else:
                content = args.content
            if content is None:
                raise ValueError("write 需要 --content 或 --stdin。")
            return write_text_atomic(
                root=root,
                relative_path=args.path,
                content=content,
                apply=args.apply,
                backup=args.backup,
            )
        if args.file_cmd == "write-lines":
            return write_lines_atomic(
                root=root,
                relative_path=args.path,
                lines=args.line,
                apply=args.apply,
                backup=args.backup,
            )
        if args.file_cmd == "render":
            return render_template_atomic(
                root=root,
                relative_path=args.path,
                template_file=args.template_file,
                variables=parse_kv_pairs(args.var),
                apply=args.apply,
                backup=args.backup,
            )

    if args.command == "run":
        if args.run_cmd == "plancheck":
            return plancheck(root / args.plan)
        if args.run_cmd == "plan-cmd":
            plan = plan_command(
                command=args.cmd,
                max_chars=args.max_chars,
                max_lines=args.max_lines,
                strict=args.strict,
            )
            if args.output:
                output_path = root / args.output
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_text(dump_json(plan), encoding="utf-8")
                plan["output_path"] = output_path.as_posix()
            return plan
        if args.run_cmd == "exec-plan":
            plan_data = load_plan(root / args.plan)
            if plan_data.get("blocked") and not args.dry_run:
                raise ValueError("计划被 strict 模式阻断，请先修复风险或改为 dry-run。")
            log_path = root / args.log if args.log else None
            return run_stepwise(
                steps=plan_data.get("steps", []),
                root=root,
                stop_on_fail=not args.continue_on_fail,
                dry_run=args.dry_run,
                log_path=log_path,
            )

    if args.command == "skill" and args.skill_cmd == "sync":
        path = generate_openai_yaml(
            skill_dir=root / args.skill_dir,
            display_name=args.display_name,
            default_prompt=args.default_prompt,
        )
        return {"skill_dir": (root / args.skill_dir).as_posix(), "openai_yaml": path.as_posix()}

    if args.command == "fetch":
        urls = list(args.url)
        if args.url_file:
            urls.extend(load_urls_from_file(root / args.url_file))
        if not urls:
            raise ValueError("fetch 至少需要 --url 或 --url-file")
        return fetch_urls(
            urls=urls,
            output_dir=root / args.output_dir,
            timeout_seconds=args.timeout,
            retries=args.retries,
            concurrency=args.concurrency,
            headers=parse_headers(args.header),
        )

    if args.command == "upload":
        files = locate_files(root=root, patterns=args.globs)
        if not files:
            return {"count": 0, "success": 0, "failed": 0, "results": []}
        url_map = load_url_map(root / args.url_map)
        return upload_with_presigned_urls(
            files=files,
            url_map=url_map,
            method=args.method,
            retries=args.retry,
            headers=parse_headers(args.header),
        )

    raise RuntimeError(f"未知命令: {args.command}")


if __name__ == "__main__":
    sys.exit(main())
