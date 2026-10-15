"""Qualified capability invocation and production-consumer binding."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

from .activation_worker import SHA, search_active_index


REPOSITORY_PART = re.compile(r"^[A-Za-z0-9_.-]+$")
SUPPORTED_ADAPTERS = {"READ_ONLY_MARKDOWN_INDEX": "pti.capability_invocation.invoke_index"}


def normalize_github_link(url: str) -> str | None:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != "github.com" or parsed.port or parsed.username:
        return None
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 2 or not all(REPOSITORY_PART.fullmatch(part) for part in parts[:2]):
        return None
    return f"{parts[0]}/{parts[1]}"


def relevant_to_intent(binding: dict, intent: str, link_name: str, record) -> bool:
    rules = binding.get("intent_rules") or {}
    required = rules.get(intent, {}).get("required_any") or []
    if not required:
        return True
    text = " ".join((link_name, record.canonical_owner_repo, record.description,
                     " ".join(record.topics))).lower()
    return any(str(signal).lower() in text for signal in required)


def active_bindings(db, root: str | Path, contracts: list[dict], consumer: str) -> list[dict]:
    root = Path(root).resolve()
    bound = []
    for contract in contracts:
        if contract.get("consumer") != consumer or contract.get("adapter_type") not in SUPPORTED_ADAPTERS:
            continue
        if contract.get("invoke_entrypoint") != SUPPORTED_ADAPTERS[contract["adapter_type"]]:
            continue
        if not contract.get("capability_id") or not contract.get("implementation_id") or not contract.get("intent_terms"):
            continue
        try:
            timeout = int(contract.get("timeout_seconds", 0))
            budgets = [int(contract[key]) for key in
                       ("max_raw_results", "max_normalized_candidates", "max_new_candidates")]
        except (KeyError, TypeError, ValueError):
            continue
        if not 1 <= timeout <= 15 or any(value < 1 for value in budgets):
            continue
        with db._connect() as connection:
            rows = connection.execute("""SELECT i.implementation_id,s.github_repository_id,a.activation_state
                FROM implementation_capabilities m JOIN capability_implementations i USING(implementation_id)
                JOIN capability_sources s USING(source_id)
                JOIN activation_records a ON a.github_repository_id=s.github_repository_id
                WHERE m.capability_id=? AND i.implementation_id=? AND EXISTS (
                    SELECT 1 FROM personal_states p WHERE p.subject_type='IMPLEMENTATION'
                    AND p.subject_id=i.implementation_id AND p.state IN ('AVAILABLE','USED'))
                AND a.activation_state IN ('TRIAL_ENABLED','USED')
                AND a.isolated_test_status='PASS' AND a.rollback_status='READY'
                ORDER BY i.implementation_id""", (contract["capability_id"], contract["implementation_id"])).fetchall()
        for row in rows:
            repository_id = int(row["github_repository_id"])
            pointer = root / "managed_capabilities" / f"repo-{repository_id}" / "active.json"
            try:
                sha = json.loads(pointer.read_text(encoding="utf-8"))["sha"]
                readme = pointer.parent / "versions" / sha / "README.md"
                if not SHA.fullmatch(sha) or not readme.is_file():
                    continue
            except (OSError, KeyError, ValueError, TypeError):
                continue
            bound.append({**contract, "implementation_id": row["implementation_id"],
                          "repository_id": repository_id, "pinned_sha": sha})
    return bound


def invoke_index(root: str | Path, binding: dict, radar_queries: list[str]) -> dict:
    deadline = time.monotonic() + int(binding["timeout_seconds"])
    terms = [term for term in binding["intent_terms"] if any(term.lower() in query.lower() for query in radar_queries)]
    raw_limit = min(max(int(binding["max_raw_results"]), 1), 20)
    raw = []
    seen_urls = set()
    for term in terms[:5]:
        if time.monotonic() > deadline:
            raise TimeoutError("CAPABILITY_INVOCATION_TIMEOUT")
        matches = search_active_index(root, term, binding["repository_id"])
        if time.monotonic() > deadline:
            raise TimeoutError("CAPABILITY_INVOCATION_TIMEOUT")
        for item in matches:
            if item["url"] not in seen_urls:
                raw.append({**item, "intent": term})
                seen_urls.add(item["url"])
            if len(raw) >= raw_limit:
                break
        if len(raw) >= raw_limit:
            break
    normalized = []
    seen_repos = set()
    for item in raw:
        owner_repo = normalize_github_link(item["url"])
        if owner_repo and owner_repo.lower() not in seen_repos:
            normalized.append({"owner_repo": owner_repo, "name": item["name"], "intent": item["intent"]})
            seen_repos.add(owner_repo.lower())
        if len(normalized) >= min(max(int(binding["max_normalized_candidates"]), 1), 10):
            break
    return {"raw_count": len(raw), "normalized": normalized, "intents": terms[:5]}


def invocation_health(db, implementation_id: str) -> dict:
    with db._connect() as connection:
        rows = connection.execute("""SELECT success,invoked_at FROM capability_invocations
            WHERE implementation_id=? ORDER BY id DESC""", (implementation_id,)).fetchall()
    consecutive = 0
    for row in rows:
        if row["success"]:
            break
        consecutive += 1
    return {
        "last_successful_invocation": next((row["invoked_at"] for row in rows if row["success"]), None),
        "last_failed_invocation": next((row["invoked_at"] for row in rows if not row["success"]), None),
        "consecutive_failures": consecutive,
    }


def invoke_scoped(root, repository_id, input_path):
    """Invoke a retained offline slice on one explicitly staged public JSON.

    Activation and source/receipt bindings are checked again; generating an
    output never writes USED. The existing consumption path owns that decision.
    """
    import hashlib
    import uuid
    from .protected_roots import check_target
    from .storage import Database
    from .secure_execution import ExecutionContract, _tree_hashes, SandboxRejected
    from .common_runtime import prepare_trial_runtime
    from .capability_trial import opportunity_trial_history, assess_trial, trial_facts
    from .trial_semantics import adoption_allowed
    from .opportunity_intelligence import _digest
    root=Path(root).absolute();original=Path(input_path)
    original=original if original.is_absolute() else root/original
    path=check_target(root,original)
    if (path!=original.absolute() or not path.is_relative_to(root/'state/public-inputs')
            or path.suffix.lower()!='.json' or not path.is_file() or not 0<path.stat().st_size<=60000):
        raise SandboxRejected('ONE_STAGED_PUBLIC_JSON_REQUIRED')
    db=Database(check_target(root,root/'state/intelligence.db'))
    activation=db.get_activation(repository_id) or {}
    pointer_path=check_target(root,root/'managed_capabilities'/f'repo-{repository_id}'/'active.json')
    pointer=json.loads(pointer_path.read_text(encoding='utf-8'))
    job=next((j for j in db.list_activation_queue() if j['id']==pointer['activation_job_id']
              and j['repository_id']==repository_id and j['status']=='SUCCEEDED'),None)
    if not job or activation.get('activation_state') not in {'TRIAL_ENABLED','USED'}:
        raise SandboxRejected('QUALIFIED_SCOPED_CAPABILITY_REQUIRED')
    contract,evidence=json.loads(job['contract_json']),json.loads(job['evidence_json'])
    receipt=next((r for r in opportunity_trial_history(root)['items']
                  if r['evidence_digest']==contract.get('receipt_digest')),None)
    spec=ExecutionContract.from_dict(contract['execution'])
    managed=check_target(root,pointer_path.parent/'versions'/pointer['sha']/'source')
    hashes=_tree_hashes(managed)
    if (contract.get('adapter')!='DOCKER_BOUNDED_SCOPED' or not receipt
            or not adoption_allowed(receipt.get('evaluation',{}))
            or pointer['sha']!=activation.get('pinned_version') or pointer['sha']!=spec.source_pin
            or receipt.get('execution_contract_digest')!=_digest(spec.to_dict())
            or contract['source_snapshot_digest']!=_digest(hashes)
            or hashes!=evidence['source_hashes']
            or not assess_trial(spec.to_dict(),contract['review'],trial_facts(db,repository_id),
                    {'backend':True,'dependency_build':True,'public_egress':True})['trial_eligible']):
        raise SandboxRejected('QUALIFIED_SCOPED_SOURCE_AND_PERMISSION_BINDING_REQUIRED')
    backend=prepare_trial_runtime(root,spec)
    # The common backend admits the job's reviewed quarantine path, never a
    # managed installation path. Reconstruct only this bound immutable snapshot
    # for scoped jobs retained before that staging step existed.
    import shutil
    source=check_target(root,root/'state/activation_work'/str(job['id'])/'source')
    if source.exists():
        if _tree_hashes(source)!=hashes:raise SandboxRejected('QUALIFIED_SCOPED_JOB_SNAPSHOT_CHANGED')
    else:shutil.copytree(managed,source)
    text=path.read_text(encoding='utf-8');json.loads(text)
    if contract.get('dependency_artifact_sha256'):
        # Only the explicitly reviewed nanobot session SDK. Reuse the existing
        # copy-only image assembly and offline container; never install at use.
        import shutil
        from .tiered_execution import artifact_context,execute
        artifact=check_target(root,managed.parent/'python-dependencies.tar')
        if (repository_id!=1147094660 or spec.runtime_type!='PYTHON' or not artifact.is_file()
                or not 0<artifact.stat().st_size<=32*1024*1024):
            raise SandboxRejected('SESSION_DEPENDENCY_ARTIFACT_REQUIRED')
        raw=artifact.read_bytes()
        if (hashlib.sha256(raw).hexdigest()!=contract['dependency_artifact_sha256']
                or contract['dependency_artifact_sha256']!=receipt.get('dependency_artifact_sha256')):
            raise SandboxRejected('SESSION_DEPENDENCY_ARTIFACT_CHANGED')
        workspace=backend.prepare(spec,source,text,job['id'])
        tag='pti-artifact:'+uuid.uuid4().hex
        before=(_tree_hashes(workspace/'source'),_tree_hashes(workspace/'input'))
        try:
            backend._call('build','--network','none','--no-cache','--tag',tag,'-',
                input_bytes=artifact_context(raw,spec.sandbox_image),timeout=120,output_limit=2000000)
            _,identity,_=backend._call('image','inspect',tag,'--format','{{.Id}}')
            result=execute(backend,spec,workspace,identity.strip())
            result.update(artifact_cleanup='REMOVED',filesystem_input_unchanged=
                before==(_tree_hashes(workspace/'source'),_tree_hashes(workspace/'input')))
        finally:
            try:
                backend._call('image','rm','-f',tag)
                code,_,error=backend._call('image','inspect',tag,check=False)
                if not code or ('no such' not in error.lower() and 'not found' not in error.lower()):
                    raise SandboxRejected('SESSION_ARTIFACT_TEARDOWN_REQUIRED')
            finally:
                if (workspace.absolute().parent!=(root/'state/secure_execution/runs').absolute()
                        or workspace.resolve()!=workspace.absolute()):
                    raise SandboxRejected('OWNED_SESSION_WORKSPACE_CLEANUP_REQUIRED')
                shutil.rmtree(workspace)
    else:
        result=backend.run(spec,backend.prepare(spec,source,text,job['id']))
        if spec.contract_version==1:
            result['artifact_cleanup']='NOT_CREATED'
    if (result.get('exit_code')!=0 or result.get('timed_out') or result.get('cleanup')!='CONTAINER_DESTROYED'
            or result.get('filesystem_input_unchanged') is not True
            or result.get('artifact_cleanup') not in {'REMOVED','NOT_CREATED'}):
        raise SandboxRejected('SCOPED_CAPABILITY_EXECUTION_FAILED')
    output=result.pop('outputs')[spec.expected_outputs[0]]
    destination=check_target(root,root/'reports/scoped-capabilities'/(uuid.uuid4().hex+'.txt'))
    destination.parent.mkdir(parents=True,exist_ok=True);destination.write_text(output,encoding='utf-8')
    wrapper={**result,'input_path':str(path.relative_to(root)),'input_scope':'PUBLIC_SYNTHETIC',
        'input_sha256':hashlib.sha256(text.encode()).hexdigest(),'source_pin':spec.source_pin,
        'output_path':str(destination),'output_sha256':hashlib.sha256(output.encode()).hexdigest(),
        'verified_scope':contract['scope']['verified_scope'],'usage_recorded':False}
    receipt_path=destination.with_suffix('.json');receipt_path.write_text(json.dumps(wrapper,ensure_ascii=False,indent=2),encoding='utf-8')
    return {'status':'SCOPED_CAPABILITY_EXECUTED','output_path':str(destination),
            'receipt_path':str(receipt_path),'usage_recorded':False}
