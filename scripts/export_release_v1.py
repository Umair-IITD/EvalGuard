"""Additive Phase 5A explicit private release exporter. No Docker/provider/VM operations."""
import argparse
import ast
import json
from pathlib import Path
from container_case import relative
from export_submission import regular
from release_inventory_v1 import digest, safe_name, scan_payload, import_check, inventory, verify_inventory

ROOT=Path(__file__).resolve().parents[1]
TASK='tasks/eval-comparability-repair/'
R='quality_control/phase3_remediation/'
FINAL=R+'final-runtime-20261216T182137Z/'
SEEDS=('trusted_grade','phase3_validation','export_solver_bundle','calibration_protocol',
       'calibration_state','calibration_grade','calibration_process','run_calibration',
       'vm_solver_transport','vm_guest','vm_preflight','reproduce_probes',
       'export_release_v1','verify_release_v1','release_inventory_v1')


def select(root):
    """Only named files, immutable receipt maps, and declared local-import closure."""
    root=Path(root); reasons={}
    def add(name,category,reason):
        name=name.replace('\\','/');safe_name(name)
        reasons.setdefault(name,dict(category=category,reason=reason,provenance='authoring:'+name))
    load=lambda name:json.loads((root/name).read_text(encoding='utf-8'))
    f=load(R+'final-freeze.json');phase2=load('quality_control/phase2-receipt.json')
    for name in phase2['public_source_sha256']:add(name,'frozen_task','Original Phase 2 environment')
    for name in ('instruction.md','README.md','task.toml','solution/solve.sh'):
        add(TASK+name,'frozen_task','Task instruction, original metadata or reference application')
    for name in f['reference_package_hashes']:add(TASK+'solution/reference/evalguard/'+name,'reference','Correct reference payload')
    for name in f['identity']['verifier_hashes']:add(TASK+'tests/'+name,'verifier','Exact frozen verifier dependency; no extra files under tests')
    for name in ('README.md','TIME_LOG.md','docs/ENGINEERING_CONTRACT.md',
        'quality_control/phase2-receipt.json','quality_control/main-expected.json',
        'quality_control/clean-expected.json','quality_control/ACCEPTANCE_MATRIX.md',
        'quality_control/PHASE3_VALIDATION.md','quality_control/PHASE3_REVIEW.md',
        'quality_control/HARBOR_SCHEMA.md','quality_control/HARBOR_LIFECYCLE.md',
        'quality_control/PHASE4_COMPLETION.md'):
        add(name,'provenance','Required contract, truth, acceptance, provenance or historical review')
    add(R+'final-freeze.json','freeze','Original immutable final freeze')
    for name in f['qc_receipts']:add(name,'qc','Freeze-bound baseline/oracle/apply evidence')
    for rows in f['preflight_evidence'].values():
        for name in rows:add(name,'runtime_evidence','Exact freeze-bound runtime evidence')
    for name in ('runtime-checks-final.json','freeze-validation.json','final-runtime-summary.json',
        'actual-two-mounts.json','all-trial-lifecycle-validation.json','INDEPENDENT_FREEZE_REVIEW.md',
        'INDEPENDENT_PHASE4_REVIEW.md','PORTFOLIO_TIME.json'):
        add(FINAL+name,'runtime_evidence','Final runtime/freeze validation or calibration review/time')
    for milestone in ('runtime-diagnosis-20261215T202407Z',
        'infrastructure-correction-20261216T093753Z','supervisor-b2-20261216T105456Z',
        'deployment-c-20261216T122340Z','protected-preflight-20261216T133752Z',
        'corrected-final-preflight-20261216T143933Z'):
        add(R+milestone+'/PORTFOLIO_TIME.json','historical_time','Actual separate portfolio intervals; not retroactively merged into assessment time')
    for run in ('shortcut','id-only','stdout-limit','report-limit'):
        add(R+run+'/results.json','adversarial','Retained targeted adversarial evidence')
    add('quality_control/phase3/mutation-results.json','historical_mutations','Historical ten targeted single-defect diagnostics, not a new suite')
    for n in range(1,11):add(f'quality_control/phase3/mutations/B{n:02}/results.json','historical_mutations','Underlying historical targeted mutant receipt')
    for name in ('trial_manifest.json','calibration-summary.json','model_summary.json','failure_analysis.md','PHASE4_COMPLETION.md'):
        add('evaluation/'+name,'calibration','Actual five-attempt results and factual analysis')
    for row in load('evaluation/trial_manifest.json')['trials']:
        base='evaluation/runs/'+row['run_id']+'/'
        for name in ('reservation.json','runtime.json','workspace.json','transfer.json','solver.json',
                     'collection.json','cleanup.json','grade-supervision.json','trial.json','grade/results.json'):
            add(base+name,'calibration','Actual trial lifecycle and authoritative grade')
        for name in row['package_hashes']:add(base+'candidate/evalguard/'+name,'private_candidate','Required private reviewer hash/implementation evidence; NEVER public solver input')
    # Grade rewards/diagnostic rewards are necessary adjacent evidence, not an entire run tree.
    for name in list(reasons):
        if name.endswith('/results.json'):
            parent=name.rsplit('/',1)[0]
            for reward in ('reward.txt','diagnostic_reward.txt'):
                if (root/parent/reward).is_file():add(parent+'/'+reward,'reward','Adjacent original reward for selected receipt')
    pending=list(SEEDS);done=set()
    while pending:
        module=pending.pop()
        if module in done:continue
        done.add(module);name='scripts/'+module+'.py';add(name,'operator_source','Runnable trusted operator dependency')
        tree=ast.parse((root/name).read_text(encoding='utf-8'),filename=name)
        for node in ast.walk(tree):
            if isinstance(node,ast.Import):imports=[x.name.split('.')[0] for x in node.names]
            elif isinstance(node,ast.ImportFrom) and not node.level:imports=[(node.module or '').split('.')[0]]
            else:continue
            pending.extend(m for m in imports if (root/'scripts'/ (m+'.py')).is_file())
    # Source-only protected runtime provenance; no installed config, key, credential or binary.
    for name in ('policy.py','provider_events.py','systemd_control.py','service.py','server.py',
                 'worker.py','client.py','install.py','README.md','evalguard-supervisor.service'):
        add('scripts/guest_runtime/'+name,'runtime_source','Reviewed protected runtime source; deployment not part of release reproduction')
    return reasons


def export(destination, overlays, root=ROOT):
    root=Path(root).resolve();destination=Path(destination).absolute();overlays=Path(overlays).resolve()
    if destination.exists() or destination==root or root in destination.parents or destination.parent!=root.parent:
        raise ValueError('fresh external sibling destination required')
    for parent in destination.parents:
        if parent.is_symlink() or getattr(parent,'is_junction',lambda:False)():raise ValueError('linked destination ancestor')
    destination=destination.resolve();reasons=select(root);payload={}
    for name in reasons:
        regular(root/name,root);payload[name]=(root/name).read_bytes()
    # Overlay files are also explicitly enumerated; never traverse arbitrary authoring docs.
    overlay_names=('README.md',TASK+'README.md','REPRODUCTION.md','LIMITATIONS.md','PROVENANCE.md',
                   'PORTFOLIO_TIME_LOG.md','PHASE5A_COMPLETION.md','release/task.release.toml',
                   'release/METADATA_RECONCILIATION.json','release/RELEASE_CONTEXT.json')
    for name in overlay_names:
        regular(overlays/name,overlays)
        if name in payload:
            original='provenance/original/'+name
            payload[original]=payload[name]
            reasons[original]=dict(category='original_document',reason='Exact original preserved before release-only documentation replacement',provenance='authoring:'+name)
        payload[name]=(overlays/name).read_bytes()
        reasons[name]=dict(category='release_documentation',reason='Phase 5A reviewer-facing derivative; no calibrated behavior changed',provenance='phase5a-overlay:'+name)
    scan=scan_payload(payload)
    if scan['credential_findings']:raise ValueError('credential pattern found: review before export')
    destination.mkdir(parents=True)
    for name,data in payload.items():
        p=destination/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    imports=import_check(destination,payload)
    receipt=inventory(destination,reasons)
    (destination/'SUBMISSION_INVENTORY.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    verify_inventory(destination)
    return dict(status='passed',file_count=len(payload),scan=scan,imports=imports,reasons=reasons,
                documentation_only_overrides=['README.md',TASK+'README.md'],
                original_task_toml_preserved=True,private_package=True,published=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--destination',type=Path,required=True)
    p.add_argument('--overlays',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True)
    a=p.parse_args();result=export(a.destination,a.overlays)
    with a.receipt.open('x',encoding='utf-8') as handle:json.dump(result,handle,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k in ('status','file_count','imports')}))
