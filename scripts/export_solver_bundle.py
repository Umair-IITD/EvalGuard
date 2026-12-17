"""Create a fresh public-only bundle using the immutable Phase 2 receipt."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
TASK='tasks/eval-comparability-repair/'


def sha(data): return hashlib.sha256(data).hexdigest()


def export(destination):
    destination=Path(destination).resolve()
    if destination.exists() or destination==ROOT or ROOT in destination.parents:
        raise ValueError('solver bundle must be a new directory outside the authoring repository')
    receipt=json.loads((ROOT/'quality_control/phase2-receipt.json').read_text(encoding='utf-8'))
    expected=receipt['public_source_sha256']
    if len(expected)!=18: raise ValueError('unexpected Phase 2 receipt inventory')
    selected={}
    for raw,value in expected.items():
        rel=raw.replace('\\','/')
        if not rel.startswith(TASK): raise ValueError('unexpected frozen source path')
        source=ROOT/rel
        if not source.is_file() or source.is_symlink() or sha(source.read_bytes())!=value:
            raise ValueError('frozen source mismatch: '+rel)
        suffix=rel[len(TASK):]
        if suffix=='instruction.md': target='instruction.md'
        elif suffix.startswith('environment/starter/'): target=suffix[len('environment/starter/'):]
        elif suffix in ('environment/Dockerfile','environment/.dockerignore'): continue
        else: raise ValueError('unexpected public export path: '+suffix)
        if target in selected: raise ValueError('duplicate public export path')
        selected[target]=source.read_bytes()
    contract=(ROOT/'docs/ENGINEERING_CONTRACT.md').read_bytes()
    if sha(contract)!=receipt['contract_sha256']:
        raise ValueError('frozen contract mismatch')
    instruction=(ROOT/TASK/'instruction.md').read_bytes()
    expected_instruction=(contract.decode('utf-8').split('## 6. Public task instruction (use verbatim)\n\n',1)[1]
                          .split('\n## 7. Acceptance matrix',1)[0].rstrip()+'\n').encode('utf-8')
    if instruction!=expected_instruction:
        raise ValueError('public instruction differs from approved contract')
    selected['instruction.md']=instruction
    selected['RUNNER_NOTES.md']=(
        '# Public execution and artifact notes\n\n'
        'The supplied instruction and README define the engineering behavior. Only the repaired evalguard/ package is collected and executed. Keep all necessary application code/resources inside that package; internal structure is unrestricted. The application grading environment uses pinned Python 3.12, Linux amd64, one CPU, 512 MiB memory, 64 process limit, no network, and a 30-second per-case deadline. Runtime dependencies already present in the environment may be used. For safe transfer, submit regular files (no symbolic/hard links or special files), at most 256 files, at most 1 MiB per file and 4 MiB total. These are execution/transport limits, not extra functional criteria. Do not rely on changes to the supplied input fixtures or files outside the package.\n'
    ).encode('utf-8')
    if not {'instruction.md','README.md','evalguard/__main__.py','data/runs.json'}<=selected.keys():
        raise ValueError('missing required public material')
    destination.mkdir(parents=True)
    for rel,data in sorted(selected.items()):
        p=destination/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    # Print receipt to trusted host; never put author-side hashes/paths in solver workspace.
    return {'files_sha256':{p:sha(b) for p,b in sorted(selected.items())},'file_count':len(selected)}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--destination',type=Path,required=True);a=p.parse_args()
    print(json.dumps(export(a.destination),sort_keys=True,indent=2))
