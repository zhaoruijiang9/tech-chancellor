import argparse
import json
from pathlib import Path


from pti.cli import record_feedback, run_once
from pti.stage_b import run_stage_b
from pti.packet_lifecycle import active_pending_count
from pti.health import health_report
from pti.capability_library import build_library
from pti.capability_search import search_capabilities
from pti.human_toolbox import build_human_toolbox
from pti.bootstrap import initialize_project
from pti.dashboard_server import serve_dashboard
from pti.windows_shortcut import install_desktop_shortcut
from pti.capability_intelligence import CapabilityStore
from pti.storage import Database
from pti.upstream_intelligence import GitHubFingerprintProvider, check_upstream
from pti.upstream_review import CodexDeltaReviewer, review_pending_deltas
from pti.activation_worker import enqueue_selected_pilots, run_activation_worker, search_active_index
from pti.activation_readiness import audit_current_library, second_pilot_candidates
from pti import __version__


ACTION_GROUPS = {
    "Inspect": ("personal-profile", "health", "trial-check", "needs", "opportunities", "pending-count", "my-capabilities",
                "search-capabilities", "dashboard", "prune"),
    "Observe": ("needs-refresh", "local-inventory", "official-release-watch", "official-skill-catalog", "official-skill-preview", "official-skill-package"),
    "Discover and review": ("scan", "autonomous-cycle", "stage-b", "host-review", "check-upstream",
                            "review-upstream", "review-delta", "opportunity-record", "repair-stranded-candidates"),
    "Work with tasks": ("route-task", "use-task", "record-use", "transform-text", "extract-code",
                        "method-use", "feedback"),
    "Capability gaps": ("gap-detect", "gap-list", "gap-observe", "gap-confirm", "gap-intent",
                        "gap-discover", "gap-select", "gap-activate"),
    "Activation": ("activation-status", "activation-search", "activation-readiness", "risk-readiness",
                   "activation-run", "prepare-runtime"),
    "Setup and maintenance": ("init", "build-library", "install-shortcut", "migrate-capabilities"),
}


def _action_help():
    from textwrap import fill
    lines = ["Actions (the default scan can contact remote sources)"]
    for title, actions in ACTION_GROUPS.items():
        lines.append("  " + title)
        lines.append(fill(", ".join(actions), width=78, initial_indent="    ",
                          subsequent_indent="    ", break_on_hyphens=False))
    lines += ["", "Host review",
              "  host-review --pending [--limit N]           Check current requests offline",
              "  host-review KEY                             Read one request",
              "  host-review                                 List the full history",
              "", "Official skills",
              "  In config/local_inventory.json set enabled and official_skill_catalog to true.",
              "  official-skill-catalog                       Refresh from GitHub and save",
              "  official-skill-catalog --cached --query cli  Search saved names offline",
              "  official-skill-preview NAME                  Fetch a pinned description",
              "  official-skill-preview NAME --cached         Read a saved match offline",
              "  official-skill-package NAME                 Inspect pinned package metadata",
              "  official-skill-package NAME --cached        Compare saved package offline",
              "  Use --root DIR outside your project. Cached reads never fall back to a fetch."]
    return "\n".join(lines)


def _skill_observer(args, parser, root):
    from pti.official_skill_catalog import NAME, cached_catalog, preview, refresh
    from pti.official_release_watch import _reason
    is_named_skill = args.action in {"official-skill-preview", "official-skill-package"}
    if args.label is not None or (not is_named_skill and args.repo is not None):
        parser.error("unexpected official skill argument")
    if is_named_skill and (not args.repo or not NAME.fullmatch(args.repo)):
        parser.error(f"{args.action} requires one catalogue name, e.g. cli-creator")
    if is_named_skill or not args.cached:
        if args.query or args.limit is not None:
            parser.error("filter with official-skill-catalog --cached --query TEXT --limit N")
    elif args.limit is not None and not 1 <= args.limit <= 200:
        parser.error("catalogue --limit must be between 1 and 200")
    try:
        if args.action == "official-skill-package":
            from pti.official_skill_package import inspect_package
            result = inspect_package(root, args.repo, cached=args.cached)
        elif is_named_skill:
            result = preview(root, args.repo, cached=args.cached)
        elif args.cached:
            result = cached_catalog(root, queries=args.query, limit=args.limit or 200)
        else:
            result = refresh(root, force=True)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        result = {"status": "OBSERVATION_UNAVAILABLE", "reason": _reason(error)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] in {"VERIFIED_ENTRY_DESCRIPTION", "VERIFIED_PACKAGE_METADATA", "OBSERVED"} else 1


def main(project_root: Path | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="TechChancellor local technical intelligence",
        usage="%(prog)s [ACTION] [ARG ...] [options]",
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog=_action_help())
    parser.add_argument("--version", action="version", version=__version__)
    actions = [item for group in ACTION_GROUPS.values() for item in group]
    parser.add_argument("action", nargs="?", choices=actions, metavar="ACTION", default="scan")
    parser.add_argument("--pending", action="store_true", help="list current HOST requests only")
    parser.add_argument("--cached", action="store_true",
                        help="read the saved official skills catalogue, preview or package metadata offline")
    parser.add_argument("repo", nargs="?")
    parser.add_argument("label", nargs="?")
    parser.add_argument("note", nargs="?", default="")
    parser.add_argument("--config", default="config/discovery.json")
    parser.add_argument("--capability-profile", default="config/local_capability_profile.json")
    parser.add_argument("--root", type=Path, help="local project and runtime directory (default: current directory)")
    parser.add_argument("--apply", action="store_true", help="apply a bounded single-candidate repair after dry-run inspection")
    parser.add_argument("--problem", default="")
    parser.add_argument("--task-context", default="")
    parser.add_argument("--project-context", default="")
    parser.add_argument("--current-capability", action="append", default=[])
    parser.add_argument("--constraint", action="append", default=[])
    parser.add_argument("--project-label", default="")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--format", choices=["json"], default="json")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--browser", action="store_true", help="use a normal browser window instead of app mode")
    parser.add_argument("--open-obsidian", action="store_true")
    parser.add_argument("--force-upstream", action="store_true")
    parser.add_argument("--review-id", type=int)
    parser.add_argument("--review-digest", help="digest of the local upstream review packet")
    parser.add_argument("--review-outcome", default="")
    parser.add_argument("--review-evidence", default="")
    parser.add_argument('--gap-id')
    parser.add_argument('--query', action='append', default=[])
    parser.add_argument('--evidence-file', type=Path)
    args = parser.parse_args()
    root = (args.root or project_root or Path.cwd()).resolve()
    from pti.cli import validate_output_root
    guard = validate_output_root(root)
    if not guard.allowed:
        parser.error(guard.reason)
    if args.pending:
        if args.action != "host-review" or args.repo is not None or args.cached or args.apply:
            parser.error("--pending requires host-review without a key")
        if args.limit is not None and args.limit < 1:
            parser.error("--limit must be positive")
        from pti.host_review import pending_reviews
        result = pending_reviews(root, limit=args.limit)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["status"] in {"OK", "ATTENTION_REQUIRED"} else 1
    if args.action in {"official-skill-catalog", "official-skill-preview", "official-skill-package"}:
        return _skill_observer(args, parser, root)
    if args.cached:
        parser.error("--cached requires official-skill-catalog, official-skill-preview or official-skill-package")
    if args.limit is None and args.action != 'autonomous-cycle':
        args.limit = 3
    if args.action == 'official-release-watch':
        from pti.official_release_watch import refresh
        result = refresh(root, force=True)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result['status'] == 'OBSERVED' else 1
    if args.action == 'local-inventory':
        from pti.local_inventory import refresh
        result = refresh(root, force=True)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result['status'] == 'OBSERVED' else 1
    if args.action in {"needs", "needs-refresh"}:
        from pti.recent_needs import needs_summary, refresh_needs
        from pti.need_search import search_progress
        result = (refresh_needs if args.action == "needs-refresh" else needs_summary)(root)
        print(json.dumps(search_progress(root, result), ensure_ascii=False, indent=2))
        return int(result["status"] == "UNAVAILABLE")
    if args.action == "trial-check":
        from pti.trial_readiness import check_trials
        result = check_trials(root)
        print(json.dumps(result, indent=2))
        return 0 if result["status"] == "READY" and not result["control"].get("reason") else 1
    if args.action in {"activation-run", "gap-activate"}:
        from pti.trial_control import paused_report, trial_policy
        policy = trial_policy(root)
        if policy["mode"] == "CHECK_ONLY":
            print(json.dumps({**paused_report(policy), "selected": [], "results": []}, indent=2))
            return 0 if "reason" not in policy else 1
    if args.action in {'route-task','use-task','record-use'}:
        from pti.capability_routing import read_task, route_task, execute_task, record_consumption
        if not args.evidence_file:
            if args.action != 'route-task' or not args.problem:
                parser.error('task use requires a bounded --evidence-file; route-task also accepts --problem')
            task = {'problem':args.problem}
        elif args.action != 'record-use':
            task = read_task(root,args.evidence_file)
        result = (record_consumption(root,args.evidence_file) if args.action == 'record-use' else
                  execute_task(root,task) if args.action == 'use-task' else route_task(root,task))
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0
    if args.action == 'prepare-runtime':
        from pti.common_runtime import prepare_python
        if args.repo != 'python':
            parser.error('prepare-runtime currently supports python')
        runtime = prepare_python(root)
        print(json.dumps({key: runtime[key] for key in ('status', 'image', 'python')}, indent=2))
        return 0
    if args.action == 'transform-text':
        from pti.execution_adapter import transform_text
        if not args.repo or not args.repo.isdigit() or not args.evidence_file:
            parser.error('transform-text requires repository ID and --evidence-file in state/public-inputs')
        print(json.dumps(transform_text(root,int(args.repo),args.evidence_file,
            project=args.project_label,workflow=args.task_context),ensure_ascii=False,indent=2))
        return 0
    if args.action == 'extract-code':
        from pti.execution_adapter import extract_code
        if not args.repo or not args.evidence_file:
            parser.error('extract-code requires a language and --evidence-file')
        print(json.dumps(extract_code(root, args.repo, args.evidence_file), ensure_ascii=False, indent=2))
        return 0
    if args.action == 'method-use':
        if not args.evidence_file:
            parser.error('method-use requires --evidence-file')
        print(json.dumps(CapabilityStore(root / 'state/intelligence.db').record_method_use(root, args.evidence_file), ensure_ascii=False, indent=2))
        return 0
    if args.action == 'autonomous-cycle':
        from pti.autonomous_intelligence import run_cycle
        from pti.stage_b import runner_exit_code
        result = run_cycle(root,limit=args.limit)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return runner_exit_code(result)
    if args.action in {'opportunities', 'opportunity-record'}:
        from pti.opportunity_intelligence import list_opportunities, read_intake, record_opportunity
        if args.action == 'opportunity-record':
            if not args.evidence_file:
                parser.error('opportunity-record requires --evidence-file')
            result = record_opportunity(root, read_intake(root, args.evidence_file))
        else:
            result = list_opportunities(root, args.limit)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get('status', 'OK') == 'OK' else 1
    if args.action.startswith('gap-') or args.action == 'personal-profile':
        from pti.gap_engine import GapStore, gap_projection
        if args.action in {'gap-list', 'personal-profile'}:
            result = gap_projection(root)
            if args.action == 'personal-profile':
                result = result['profile']
                from pti.local_inventory import manifest_summary
                from pti.official_release_watch import release_summary
                result['local_observation'] = manifest_summary(root)
                result['official_release'] = release_summary(root)
                from pti.official_skill_catalog import catalog_summary
                result['official_skill_catalog'] = catalog_summary(root)
        else:
            db = Database(root / 'state/intelligence.db')
            db.initialize()
            store = GapStore(db)
            if args.action == 'gap-detect':
                result = store.detect()
            elif args.action == 'gap-observe':
                if not args.evidence_file:
                    parser.error('gap-observe requires --evidence-file containing an explicit request')
                from pti.protected_roots import check_target
                path = check_target(root, args.evidence_file if args.evidence_file.is_absolute() else root / args.evidence_file)
                if not path.is_relative_to(root / 'state/gap-evidence') or path.stat().st_size > 50000:
                    parser.error('gap evidence intake must be a bounded local state/gap-evidence JSON file')
                data = json.loads(path.read_text(encoding='utf-8'))
                store.register_request(data['request_id'], data['request'])
                result = store.detect()
            else:
                if not args.gap_id:
                    parser.error(args.action + ' requires --gap-id')
                if args.action == 'gap-intent':
                    result = store.discovery_intent(args.gap_id)
                elif args.action == 'gap-confirm':
                    result = store.confirm(args.gap_id)
                elif args.action == 'gap-select':
                    from pti.gap_discovery import select_for_gap
                    result = {'best_candidate': select_for_gap(root, args.gap_id), 'gap': store.get(args.gap_id)}
                elif args.action == 'gap-activate':
                    from pti.gap_discovery import activate_selected_for_gap
                    result = activate_selected_for_gap(root, args.gap_id)
                else:
                    from pti.gap_discovery import discover_for_gap
                    result = discover_for_gap(root, args.gap_id, args.query)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get('status', '') not in {'GAP_DISCOVERY_PARTIAL', 'GAP_DISCOVERY_LOCKED'} else 1
    if args.action == 'risk-readiness':
        from pti.risk_library import audit_library_risk
        db = Database(root / 'state/intelligence.db')
        db.initialize()
        review_path = root / 'state/risk-reviews.local.json'
        reviews = json.loads(review_path.read_text(encoding='utf-8')) if review_path.is_file() else {}
        print(json.dumps(audit_library_risk(root, db, reviews), ensure_ascii=False, indent=2))
        return 0
    if args.action == "repair-stranded-candidates":
        if not args.repo:
            parser.error("repair-stranded-candidates requires one canonical repository name")
        from pti.candidate_pipeline import repair_stranded_candidates, stranded_candidate_summary
        from pti.github_api import GitHubClient, RequestBudget
        Database(root / "state/intelligence.db").initialize()
        result = repair_stranded_candidates(root, args.repo, dry_run=not args.apply,
                    client=GitHubClient(budget=RequestBudget(4)) if args.apply else None)
        result["remaining_stranded"] = stranded_candidate_summary(root)["count"]
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["status"] in {"REPAIR_READY", "REPAIR_NEEDS_EVIDENCE_REFRESH", "RESUMED", "ALREADY_PENDING", "ALREADY_DECIDED"} else 1
    if args.action == "activation-readiness":
        db = Database(root / "state" / "intelligence.db")
        db.initialize()
        result = audit_current_library(db)
        result["second_pilot_candidates"] = second_pilot_candidates(db)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if not result["unclassified"] else 1
    if args.action in {"activation-run", "activation-status", "activation-search"}:
        if args.action == "activation-search":
            if not args.repo:
                parser.error("activation-search requires a query")
            print(json.dumps({"query": args.repo, "results": search_active_index(root, args.repo),
                              "warning": "Linked third-party skills are unreviewed and not installed."},
                             ensure_ascii=False, indent=2))
            return 0
        db = Database(root / "state" / "intelligence.db")
        db.initialize()
        if args.action == "activation-status":
            print(json.dumps({"jobs": db.list_activation_queue()}, ensure_ascii=False, indent=2))
            return 0
        selected = enqueue_selected_pilots(db, limit=1)
        results = run_activation_worker(root, db, limit=args.limit)
        if any(item["status"] == "SUCCEEDED" for item in results):
            build_human_toolbox(root)
        print(json.dumps({"selected": selected, "results": results}, ensure_ascii=False, indent=2))
        return 0 if all(item["status"] in {"SUCCEEDED", "ALREADY_ACTIVE_OR_LOCKED"} for item in results) else 1
    if args.action in {"migrate-capabilities", "check-upstream", "review-upstream", "review-delta"}:
        db_path = root / "state" / "intelligence.db"
        Database(db_path).initialize()
        store = CapabilityStore(db_path)
        if args.action == "review-delta":
            if args.review_id is None:
                parser.error("review-delta requires --review-id")
            from pti.models import utc_now
            from pti.host_review import review_mode
            evidence = args.review_evidence.strip()
            if args.review_digest or review_mode(root) == "HOST":
                from pti.upstream_review import host_delta_queue
                if not args.review_digest or not evidence:
                    parser.error("host review requires --review-digest and --review-evidence")
                try:
                    packet = host_delta_queue(store, review_id=args.review_id)
                except ValueError as error:
                    parser.error(str(error))
                if packet["review_digest"] != args.review_digest:
                    parser.error("the upstream packet changed since inspection")
                evidence = f"HOST_REVIEW {args.review_digest} {evidence}"
            store.complete_delta_review(args.review_id, args.review_outcome, evidence, utc_now())
            print(json.dumps({"status": "REVIEW_RECORDED", "review_id": args.review_id}, ensure_ascii=False))
            return 0
        if args.action == "review-upstream":
            from pti.host_review import review_mode
            if args.review_id is not None or review_mode(root) == "HOST":
                from pti.upstream_review import host_delta_queue
                try:
                    result = host_delta_queue(store, args.limit, args.review_id)
                except ValueError as error:
                    parser.error(str(error))
                print(json.dumps(result, ensure_ascii=False, indent=2))
                return 1 if result["status"] == "PENDING_ATTENTION" else 0
        migration = store.migrate_reviewed_sources()
        if args.action == "migrate-capabilities":
            print(json.dumps({"status": "MIGRATION_COMPLETE", **migration}, ensure_ascii=False, indent=2))
            return 0
        if args.action == "review-upstream":
            result = review_pending_deltas(store, CodexDeltaReviewer(root), limit=args.limit)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if not (result["failed"] or result["skipped_exhausted"] or result.get("skipped_stale")) else 1
        result = check_upstream(store, GitHubFingerprintProvider(), force=args.force_upstream)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result["failures"] or result.get("deferred") or result["status"] == "NOT_EVALUATED" else 0
    if args.action == "init":
        result = initialize_project(root, root / args.config, root / args.capability_profile)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.action == "dashboard":
        if args.host != "127.0.0.1":
            parser.error("dashboard only permits localhost binding: 127.0.0.1")
        return serve_dashboard(root, host=args.host, port=args.port,
                               open_browser=not args.no_browser,
                               desktop=not args.browser, open_obsidian=args.open_obsidian)
    if args.action == "install-shortcut":
        result = install_desktop_shortcut(root)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.action == "pending-count":
        print(active_pending_count(root / "chancellor_pending"))
        return 0
    if args.action == "prune":
        from pti.maintenance import inventory
        print(json.dumps(inventory(root), ensure_ascii=False, indent=2))
        return 0
    if args.action == "health":
        result = health_report(root)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["status"] in {"HEALTHY", "DEGRADED_HISTORY_ONLY", "DEGRADED"} else 1
    if args.action == "build-library":
        result = build_library(root)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.action == "my-capabilities":
        result = build_human_toolbox(root)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.action == "search-capabilities":
        result = search_capabilities(root / "state" / "intelligence.db", problem=args.problem,
                                     task_context=args.task_context, project_context=args.project_context,
                                     current_capabilities=args.current_capability, constraints=args.constraint,
                                     limit=args.limit, project_label=args.project_label)
        from pti.capability_routing import route_task
        if args.evidence_file:
            from pti.capability_routing import read_task
            task = read_task(root,args.evidence_file)
        else:
            task = {'problem':args.problem+' '+args.task_context}
        result['task_route'] = route_task(root,task)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.action == "host-review":
        from pti.host_review import inventory, show
        result = show(root, args.repo) if args.repo else inventory(root)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.action == "stage-b":
        result = run_stage_b(root, limit=args.limit, repository=args.repo)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        from pti.stage_b import runner_exit_code
        return runner_exit_code(result)
    if args.action == "feedback":
        if not args.repo or not args.label:
            parser.error("feedback requires REPO LABEL [NOTE]")
        record_feedback(root, args.repo, args.label, args.note)
        print(json.dumps({"status": "FEEDBACK_RECORDED", "repository": args.repo, "label": args.label}, ensure_ascii=False))
        return 0
    result = run_once(root, root / args.config, root / args.capability_profile, dry_run=True)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] in {"PASS", "PARTIAL", "SCAN_SUCCESS", "SCAN_SUCCESS_NO_HIGH_SIGNAL"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
