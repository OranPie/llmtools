from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

from . import __version__
from .ast_ops import load_rule_file, refactor_rename, rewrite
from .broker.orchestrator import run_with_broker
from .agent_runtime import load_mission_result, run_mission, save_mission_result
from .code_search import grep_plus
from .command_plan import load_plan, plan_command
from .config import load_config
from .context_store import list_contexts, load_context, save_context
from .ctx import build_budget, pack_context
from .edit_engine import apply_edit_plan, build_edit_plan, load_rules
from .evidence import trace_claims
from .evidence_contract import claims_from_run_result, emit_bundle
from .file_ops import parse_kv_pairs, render_template_atomic, write_lines_atomic, write_text_atomic
from .glyph_map import build_glyph_map, render_glyph_lines
from .memory_vault import query_records, store_record
from .mission_graph import compile_mission, load_mission, mission_status, save_mission
from .multiagent import build_subagent_prompts, multiagent_check, save_multiagent_result, simulate_multiagent_run
from .oplog import log_event, log_failures, log_stats, new_run_id, resolve_oplog_config, tail_logs
from .output import dump_json, glyph_status
from .prompts import compose_prompt
from .policy_guard import merge_policy
from .read_engine import extract_outline, language_for_path, normalize_languages, read_file_smart
from .replay import replay_trace, save_trace
from .repo import build_index, build_slice, compute_delta, find_hotspots, load_changed_paths_from_delta, refresh_index
from .rich_search import hybrid_search, refs_search, symbol_search
from .runner import run_stepwise
from .run_checks import plancheck
from .scheduler import explain_budget
from .skill_self_improve import apply_skill_improvements, load_proposal, propose_skill_improvements, save_proposal
from .skill_sync import generate_openai_yaml
from .summary_cache import build_context_summaries
from .tool_router import suggest_route, summarize_stats, train_from_run_result
from .uploader import load_url_map, locate_files, upload_with_presigned_urls
from .webfetch import fetch_urls, load_urls_from_file, parse_headers


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="toolpack", description="llmtools codex toolpack")
    parser.add_argument("--root", default=".", help="项目根目录")
    parser.add_argument("--config", default=None, help="配置文件路径")
    parser.add_argument("--json", action="store_true", help="仅输出 JSON")
    parser.add_argument("--session-id", default=None, help="协议会话 ID（可选）")
    parser.add_argument("--emit-protocol", action="store_true", help="输出 TPX-1 协议封装结果")
    parser.add_argument("--allow-llm", action="store_true", help="允许 broker 生成 LLM 升级请求")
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

    ctx_summary = ctx_sub.add_parser("summarize", help="构建可复用上下文摘要缓存")
    ctx_summary.add_argument("--index", default="state/repo_index.json")
    ctx_summary.add_argument("--output", default="state/context_summaries.json")
    ctx_summary.add_argument("--max-files", type=int, default=None)
    ctx_summary.add_argument("--stale-after-hours", type=int, default=None)
    ctx_summary.add_argument("--cache", default="state/context_summary_cache.json")

    repo_parser = subparsers.add_parser("repo", help="代码库索引与增量")
    repo_sub = repo_parser.add_subparsers(dest="repo_cmd", required=True)

    repo_index = repo_sub.add_parser("index", help="建立索引")
    repo_index.add_argument("--output", default="state/repo_index.json")
    repo_index.add_argument("--state", default="state/repo_index.state.json")

    repo_refresh = repo_sub.add_parser("refresh", help="增量刷新索引（mtime/size/hash）")
    repo_refresh.add_argument("--index", default="state/repo_index.json")
    repo_refresh.add_argument("--output", default=None)
    repo_refresh.add_argument("--state", default="state/repo_index.state.json")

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
    evidence_emit = evidence_sub.add_parser("emit")
    evidence_emit.add_argument("--run-id", required=True)
    evidence_emit.add_argument("--output", default=None)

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

    mission_parser = subparsers.add_parser("mission", help="任务图编译与执行")
    mission_sub = mission_parser.add_subparsers(dest="mission_cmd", required=True)
    mission_compile = mission_sub.add_parser("compile")
    mission_compile.add_argument("--goal", required=True)
    mission_compile.add_argument("--constraint", action="append", default=[])
    mission_compile.add_argument("--success", action="append", default=[])
    mission_compile.add_argument("--output", default=None)

    mission_run = mission_sub.add_parser("run")
    mission_run.add_argument("--plan", required=True)
    mission_run.add_argument("--budget-token", type=int, default=8000)
    mission_run.add_argument("--budget-sec", type=int, default=120)
    mission_run.add_argument("--budget-cmd", type=int, default=25)
    mission_run.add_argument("--dry-run", action="store_true")
    mission_run.add_argument("--checkpoint", default=None, help="mission checkpoint 文件路径")
    mission_run.add_argument("--resume", action="store_true", help="从 checkpoint 继续执行")
    mission_run.add_argument("--max-retries", type=int, default=None)
    mission_run.add_argument("--retry-delay-ms", type=int, default=None)
    mission_run.add_argument("--max-nodes-per-run", type=int, default=None, help="单次最多执行的节点数")

    mission_status_parser = mission_sub.add_parser("status")
    mission_status_parser.add_argument("--run-id", required=True)

    memory_parser = subparsers.add_parser("memory", help="记忆仓库")
    memory_sub = memory_parser.add_subparsers(dest="memory_cmd", required=True)
    memory_store = memory_sub.add_parser("store")
    memory_store.add_argument("--kind", choices=["pattern", "failure"], required=True)
    memory_store.add_argument("--input", required=True, help="JSON 字符串或 JSON 文件路径")
    memory_query = memory_sub.add_parser("query")
    memory_query.add_argument("--goal", required=True)
    memory_query.add_argument("--top-k", type=int, default=5)

    replay_parser = subparsers.add_parser("replay", help="可重放执行")
    replay_sub = replay_parser.add_subparsers(dest="replay_cmd", required=True)
    replay_save = replay_sub.add_parser("save")
    replay_save.add_argument("--run-id", required=True)
    replay_run = replay_sub.add_parser("run")
    replay_run.add_argument("--trace", required=True)
    replay_run.add_argument("--dry-run", action="store_true")

    router_parser = subparsers.add_parser("router", help="路由器统计与训练")
    router_sub = router_parser.add_subparsers(dest="router_cmd", required=True)
    router_stats = router_sub.add_parser("stats")
    router_stats.add_argument("--since-hours", type=int, default=24)
    router_suggest = router_sub.add_parser("suggest")
    router_suggest.add_argument("--task-type", required=True)
    router_train = router_sub.add_parser("train")
    router_train.add_argument("--run-id", required=True)

    agent_parser = subparsers.add_parser("agent", help="多智能体协作与自进化")
    agent_sub = agent_parser.add_subparsers(dest="agent_cmd", required=True)
    agent_prompts = agent_sub.add_parser("prompts")
    agent_prompts.add_argument("--goal", required=True)
    agent_prompts.add_argument("--num-agents", type=int, default=4)
    agent_prompts.add_argument("--creative", action="store_true")
    agent_prompts.add_argument("--brave-mode", action="store_true")
    agent_prompts.add_argument("--output", default=None)

    agent_check = agent_sub.add_parser("check")
    agent_check.add_argument("--goal", required=True)
    agent_check.add_argument("--num-agents", type=int, default=4)
    agent_check.add_argument("--creative", action="store_true")
    agent_check.add_argument("--brave-mode", action="store_true")
    agent_check.add_argument("--output", default=None)

    agent_skill = agent_sub.add_parser("skill-improve")
    agent_skill.add_argument("--skill-dir", required=True)
    agent_skill.add_argument("--objective", required=True)
    agent_skill.add_argument("--proposal", default=None)
    agent_skill.add_argument("--apply", action="store_true")

    glyph_parser = subparsers.add_parser("glyph", help="Glyph 连接代码库视图")
    glyph_sub = glyph_parser.add_subparsers(dest="glyph_cmd", required=True)
    glyph_map = glyph_sub.add_parser("map")
    glyph_map.add_argument("--index", default="state/repo_index.json")
    glyph_map.add_argument("--top", type=int, default=30)
    glyph_map.add_argument("--render-lines", action="store_true")

    context_parser = subparsers.add_parser("context", help="上下文快照存储")
    context_sub = context_parser.add_subparsers(dest="context_cmd", required=True)
    context_save = context_sub.add_parser("save")
    context_save.add_argument("--name", required=True)
    context_save.add_argument("--input", required=True, help="JSON 字符串或 JSON 文件路径")
    context_load = context_sub.add_parser("load")
    context_load.add_argument("--name", required=True)
    context_list = context_sub.add_parser("list")

    search_parser = subparsers.add_parser("search", help="多语言增强检索")
    search_sub = search_parser.add_subparsers(dest="search_cmd", required=True)

    search_hybrid = search_sub.add_parser("hybrid")
    search_hybrid.add_argument("--query", required=True)
    search_hybrid.add_argument("--languages", default=None, help="逗号分隔: python,typescript,javascript,rust")
    search_hybrid.add_argument("--max-hits", type=int, default=100)
    search_hybrid.add_argument("--index", default="state/repo_index.json")

    search_symbol = search_sub.add_parser("symbol")
    search_symbol.add_argument("--name", required=True)
    search_symbol.add_argument("--kind", default=None)
    search_symbol.add_argument("--languages", default=None)
    search_symbol.add_argument("--max-hits", type=int, default=100)

    search_refs = search_sub.add_parser("refs")
    search_refs.add_argument("--symbol", required=True)
    search_refs.add_argument("--languages", default=None)
    search_refs.add_argument("--max-hits", type=int, default=100)

    edit_parser = subparsers.add_parser("edit", help="多语言编辑计划与应用")
    edit_sub = edit_parser.add_subparsers(dest="edit_cmd", required=True)

    edit_plan = edit_sub.add_parser("plan")
    edit_plan.add_argument("--rule-file", required=True)
    edit_plan.add_argument("--languages", default=None)
    edit_plan.add_argument("--max-files", type=int, default=500)
    edit_plan.add_argument("--output", default="state/edit_plan.json")

    edit_apply = edit_sub.add_parser("apply")
    edit_apply.add_argument("--plan", required=True)
    edit_apply.add_argument("--apply", action="store_true")
    edit_apply.add_argument("--backup", action="store_true")
    edit_apply.add_argument("--max-files", type=int, default=None)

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

    file_read_parser = file_sub.add_parser("read")
    file_read_parser.add_argument("--path", required=True)
    file_read_parser.add_argument("--max-bytes", type=int, default=1024 * 1024)
    file_read_parser.add_argument("--chunk-size", type=int, default=32768)
    file_read_parser.add_argument("--outline", action="store_true")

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
    run_exec_plan.add_argument("--checkpoint", default=None, help="checkpoint JSON 路径")
    run_exec_plan.add_argument("--resume", action="store_true", help="从 checkpoint 恢复已完成步骤")
    run_exec_plan.add_argument("--max-retries", type=int, default=None)
    run_exec_plan.add_argument("--retry-delay-ms", type=int, default=None)

    log_parser = subparsers.add_parser("log", help="操作日志")
    log_sub = log_parser.add_subparsers(dest="log_cmd", required=True)
    log_tail = log_sub.add_parser("tail")
    log_tail.add_argument("--n", type=int, default=100)
    log_stats_parser = log_sub.add_parser("stats")
    log_stats_parser.add_argument("--since-hours", type=int, default=24)
    log_failures_parser = log_sub.add_parser("failures")
    log_failures_parser.add_argument("--since-hours", type=int, default=24)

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
    oplog_cfg = resolve_oplog_config(config)
    run_id = new_run_id()
    started = time.time()
    command_group = str(getattr(args, "command", "unknown"))
    subcommand = _infer_subcommand(args, command_group)

    try:
        result = dispatch(args, root, config, ignore_dirs)
        elapsed_ms = int((time.time() - started) * 1000)
        log_event(
            root=root,
            config=oplog_cfg,
            run_id=run_id,
            command_group=command_group,
            subcommand=subcommand,
            status="ok",
            duration_ms=elapsed_ms,
            summary=_summarize_result(result),
            error=None,
        )
    except Exception as exc:  # noqa: BLE001
        error_payload = {"error": str(exc), "timestamp": datetime.utcnow().isoformat()}
        print(dump_json(error_payload))
        elapsed_ms = int((time.time() - started) * 1000)
        log_event(
            root=root,
            config=oplog_cfg,
            run_id=run_id,
            command_group=command_group,
            subcommand=subcommand,
            status="fail",
            duration_ms=elapsed_ms,
            summary=None,
            error=str(exc),
        )
        if not args.json:
            print(glyph_status({"执行": "fail", "诊断": "warn"}))
        return 1

    print(dump_json(result))
    if not args.json:
        print(glyph_status({"执行": "ok", "输出": "ok"}))
    return 0


def _infer_subcommand(args: argparse.Namespace, command_group: str) -> str | None:
    lookup = {
        "ctx": "ctx_cmd",
        "repo": "repo_cmd",
        "code": "code_cmd",
        "ast": "ast_cmd",
        "evidence": "evidence_cmd",
        "prompt": "prompt_cmd",
        "mission": "mission_cmd",
        "memory": "memory_cmd",
        "replay": "replay_cmd",
        "router": "router_cmd",
        "agent": "agent_cmd",
        "glyph": "glyph_cmd",
        "context": "context_cmd",
        "search": "search_cmd",
        "edit": "edit_cmd",
        "file": "file_cmd",
        "run": "run_cmd",
        "skill": "skill_cmd",
        "log": "log_cmd",
    }
    key = lookup.get(command_group)
    if key is None:
        return None
    value = getattr(args, key, None)
    return str(value) if value is not None else None


def _summarize_result(result: dict) -> dict:
    summary: dict = {}
    if not isinstance(result, dict):
        return summary
    for key in ["count", "files_changed", "files_scanned", "summary", "status", "applied", "failed"]:
        if key in result:
            summary[key] = result[key]
    if "hits" in result and isinstance(result["hits"], list):
        summary["hits"] = len(result["hits"])
    if "changes" in result and isinstance(result["changes"], list):
        summary["changes"] = len(result["changes"])
    return summary


def _json_from_text(raw: str) -> dict:
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("input 必须是 JSON 对象")
    return data


def _json_from_file(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"文件不是 JSON 对象: {path}")
    return data


def dispatch_local(args: argparse.Namespace, root: Path, config: dict, ignore_dirs: list[str]) -> dict:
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
        if args.ctx_cmd == "summarize":
            summary_cfg = config.get("summary", {}) if isinstance(config.get("summary", {}), dict) else {}
            max_files = int(args.max_files if args.max_files is not None else summary_cfg.get("max_files", 80))
            stale_after = int(
                args.stale_after_hours
                if args.stale_after_hours is not None
                else summary_cfg.get("stale_after_hours", 48)
            )
            return build_context_summaries(
                root=root,
                index_path=root / args.index,
                output_path=root / args.output,
                max_files=max_files,
                cache_path=root / args.cache,
                stale_after_hours=stale_after,
            )

    if args.command == "repo":
        if args.repo_cmd == "index":
            output_path = root / args.output
            return build_index(
                root=root,
                ignore_dirs=ignore_dirs,
                output_path=output_path,
                state_path=root / args.state,
            )
        if args.repo_cmd == "refresh":
            output_path = root / args.output if args.output else None
            return refresh_index(
                root=root,
                ignore_dirs=ignore_dirs,
                index_path=root / args.index,
                output_path=output_path,
                state_path=root / args.state,
            )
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

    if args.command == "evidence":
        if args.evidence_cmd == "trace":
            return trace_claims(
                root=root,
                claims=args.claim,
                ignore_dirs=ignore_dirs,
                max_evidence_per_claim=args.max_evidence,
            )
        if args.evidence_cmd == "emit":
            run_result = load_mission_result(root, args.run_id)
            claims = claims_from_run_result(run_result)
            output = root / args.output if args.output else None
            emitted = emit_bundle(root=root, run_id=args.run_id, claims=claims, output_path=output)
            return emitted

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

    if args.command == "mission":
        if args.mission_cmd == "compile":
            plan = compile_mission(
                goal=args.goal,
                constraints=args.constraint,
                success_criteria=args.success,
            )
            output_path = root / args.output if args.output else (root / "state" / "missions" / f"{plan['mission_id']}.json")
            save_mission(plan, output_path)
            plan["output_path"] = output_path.as_posix()
            return plan
        if args.mission_cmd == "run":
            plan = load_mission(root / args.plan)
            policy = merge_policy(config)
            run_cfg = config.get("run", {}) if isinstance(config.get("run", {}), dict) else {}
            max_retries = int(args.max_retries if args.max_retries is not None else run_cfg.get("max_retries", 0))
            retry_delay_ms = int(
                args.retry_delay_ms if args.retry_delay_ms is not None else run_cfg.get("retry_delay_ms", 200)
            )
            checkpoint_path = root / args.checkpoint if args.checkpoint else None
            result = run_mission(
                root=root,
                plan=plan,
                token_limit=args.budget_token,
                sec_limit=args.budget_sec,
                cmd_limit=args.budget_cmd,
                policy=policy,
                dry_run=args.dry_run,
                checkpoint_path=checkpoint_path,
                resume=args.resume,
                max_retries=max_retries,
                retry_delay_ms=retry_delay_ms,
                max_nodes_per_run=args.max_nodes_per_run,
            )
            result_path = save_mission_result(root, result)
            result["result_path"] = result_path.as_posix()
            result["budget_explain"] = explain_budget(result.get("budget", {}))
            return result
        if args.mission_cmd == "status":
            return mission_status(root / "state" / "missions" / f"{args.run_id}-result.json")

    if args.command == "memory":
        if args.memory_cmd == "store":
            raw = args.input
            candidate = root / raw
            if candidate.exists():
                payload = _json_from_file(candidate)
            else:
                payload = _json_from_text(raw)
            record = store_record(root=root, kind=args.kind, payload=payload)
            return {"stored": True, "record": record}
        if args.memory_cmd == "query":
            return query_records(root=root, goal=args.goal, top_k=args.top_k)

    if args.command == "replay":
        if args.replay_cmd == "save":
            return save_trace(root=root, run_id=args.run_id)
        if args.replay_cmd == "run":
            return replay_trace(root=root, trace_file=root / args.trace, dry_run=args.dry_run)

    if args.command == "router":
        if args.router_cmd == "stats":
            return summarize_stats(root=root, since_hours=args.since_hours)
        if args.router_cmd == "suggest":
            return suggest_route(root=root, task_type=args.task_type)
        if args.router_cmd == "train":
            run_result = load_mission_result(root, args.run_id)
            trained = train_from_run_result(root=root, run_result=run_result)
            return {"trained": True, "suggestion": trained}

    if args.command == "agent":
        agent_cfg = config.get("agent", {}) if isinstance(config.get("agent", {}), dict) else {}
        policy_cfg = config.get("policy", {}) if isinstance(config.get("policy", {}), dict) else {}
        creative_flag = bool(getattr(args, "creative", False))
        brave_flag = bool(getattr(args, "brave_mode", False))
        effective_creative = bool(creative_flag or agent_cfg.get("creative", False))
        effective_brave = bool(brave_flag or agent_cfg.get("brave_mode", False) or policy_cfg.get("brave_mode", False))
        if args.agent_cmd == "prompts":
            prompt_pack = build_subagent_prompts(
                goal=args.goal,
                repo_summary={"root": root.as_posix()},
                num_agents=args.num_agents,
                creative=effective_creative,
                brave_mode=effective_brave,
            )
            if args.output:
                output_path = root / args.output
                save_multiagent_result(prompt_pack, output_path)
                prompt_pack["output_path"] = output_path.as_posix()
            return prompt_pack
        if args.agent_cmd == "check":
            result = simulate_multiagent_run(
                goal=args.goal,
                repo_summary={"root": root.as_posix()},
                num_agents=args.num_agents,
                creative=effective_creative,
                brave_mode=effective_brave,
            )
            check = multiagent_check(result.get("reports", []))
            result["check"] = check
            if args.output:
                output_path = root / args.output
                save_multiagent_result(result, output_path)
                result["output_path"] = output_path.as_posix()
            return result
        if args.agent_cmd == "skill-improve":
            skill_dir = root / args.skill_dir
            if args.proposal:
                proposal = load_proposal(root / args.proposal)
            else:
                proposal = propose_skill_improvements(skill_dir=skill_dir, objective=args.objective)
            if args.apply:
                return apply_skill_improvements(skill_dir=skill_dir, proposal=proposal, apply=True)
            if args.proposal:
                return {"proposal_loaded": True, "proposal": proposal}
            preview_path = root / "state" / "skills" / f"{Path(args.skill_dir).name}-proposal.json"
            save_proposal(preview_path, proposal)
            proposal["proposal_path"] = preview_path.as_posix()
            return proposal

    if args.command == "glyph":
        if args.glyph_cmd == "map":
            mapped = build_glyph_map(index_path=root / args.index, top=args.top)
            if args.render_lines:
                mapped["glyph_lines"] = render_glyph_lines(mapped)
            return mapped

    if args.command == "context":
        if args.context_cmd == "save":
            source = root / args.input
            if source.exists():
                payload = _json_from_file(source)
            else:
                payload = _json_from_text(args.input)
            return save_context(root=root, name=args.name, payload=payload)
        if args.context_cmd == "load":
            return load_context(root=root, name=args.name)
        if args.context_cmd == "list":
            return list_contexts(root=root)

    if args.command == "search":
        if args.search_cmd == "hybrid":
            index_path = root / args.index if args.index else None
            if index_path is not None and not index_path.exists():
                index_path = None
            return hybrid_search(
                root=root,
                query=args.query,
                ignore_dirs=ignore_dirs,
                languages=args.languages,
                max_hits=args.max_hits,
                index_path=index_path,
            )
        if args.search_cmd == "symbol":
            return symbol_search(
                root=root,
                symbol=args.name,
                ignore_dirs=ignore_dirs,
                languages=args.languages,
                kind=args.kind,
                max_hits=args.max_hits,
            )
        if args.search_cmd == "refs":
            return refs_search(
                root=root,
                symbol=args.symbol,
                ignore_dirs=ignore_dirs,
                languages=args.languages,
                max_hits=args.max_hits,
            )

    if args.command == "edit":
        if args.edit_cmd == "plan":
            rules = load_rules(root / args.rule_file)
            plan = build_edit_plan(
                root=root,
                rules=rules,
                ignore_dirs=ignore_dirs,
                languages=args.languages,
                max_files=args.max_files,
                include_content=True,
            )
            output_path = root / args.output
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(dump_json(plan), encoding="utf-8")
            plan["output_path"] = output_path.as_posix()
            return plan
        if args.edit_cmd == "apply":
            return apply_edit_plan(
                root=root,
                plan_path=root / args.plan,
                apply=args.apply,
                backup=args.backup,
                max_files=args.max_files,
            )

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
        if args.file_cmd == "read":
            target = (root / args.path).resolve()
            if not target.exists():
                raise FileNotFoundError(f"文件不存在: {target}")
            read = read_file_smart(path=target, max_bytes=args.max_bytes, chunk_size=args.chunk_size)
            if args.outline and not read["is_binary"]:
                text = read["text"] if read["text"] is not None else "\n".join(chunk["text"] for chunk in read["chunks"])
                read["outline"] = extract_outline(target, text)
                read["language"] = language_for_path(target)
            return read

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
            checkpoint_path = root / args.checkpoint if args.checkpoint else None
            if args.resume and checkpoint_path is None:
                raise ValueError("run exec-plan 使用 --resume 时必须提供 --checkpoint。")
            run_cfg = config.get("run", {}) if isinstance(config.get("run", {}), dict) else {}
            max_retries = int(args.max_retries if args.max_retries is not None else run_cfg.get("max_retries", 0))
            retry_delay_ms = int(
                args.retry_delay_ms if args.retry_delay_ms is not None else run_cfg.get("retry_delay_ms", 200)
            )
            return run_stepwise(
                steps=plan_data.get("steps", []),
                root=root,
                stop_on_fail=not args.continue_on_fail,
                dry_run=args.dry_run,
                log_path=log_path,
                checkpoint_path=checkpoint_path,
                resume=args.resume,
                max_retries=max_retries,
                retry_delay_ms=retry_delay_ms,
            )

    if args.command == "log":
        cfg = resolve_oplog_config(config)
        if args.log_cmd == "tail":
            return tail_logs(root=root, config=cfg, n=args.n)
        if args.log_cmd == "stats":
            return log_stats(root=root, config=cfg, since_hours=args.since_hours)
        if args.log_cmd == "failures":
            return log_failures(root=root, config=cfg, since_hours=args.since_hours)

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


def dispatch(args: argparse.Namespace, root: Path, config: dict, ignore_dirs: list[str]) -> dict:
    return run_with_broker(
        args=args,
        root=root,
        config=config,
        ignore_dirs=ignore_dirs,
        executor=dispatch_local,
    )


if __name__ == "__main__":
    sys.exit(main())
