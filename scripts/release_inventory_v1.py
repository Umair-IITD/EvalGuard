"""Phase 5A private release file safety, exact inventories and exposure checks."""
import ast
import hashlib
import json
import re
import stat
import sys
from pathlib import Path
from container_case import relative
from export_submission import regular

FORBIDDEN = {'.git', '.codex', '.agents', '.claude-flow', '__pycache__',
             'node_modules', '.venv', 'patch-backup', 'agent-memory'}
SECRET_PATTERNS = {
    'private_key': r'-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----',
    'provider_key': r'\bsk-(?:proj-)?[A-Za-z0-9_-]{24,}',
    'bearer': r'\bBearer\s+[A-Za-z0-9._-]{24,}',
    'credential_value': r'"(?:access_token|refresh_token|id_token|password)"\s*:\s*"[^"\s]{12,}"',
}


def digest(path):
    with Path(path).open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def safe_name(name):
    relative(name)
    if any(p in FORBIDDEN or p.startswith('.env') for p in name.split('/')):
        raise ValueError('forbidden release path: '+name)
    if Path(name).name in ('CODEX_FULL_CONTEXT.md', 'auth.json', 'connection.json', 'vm-config.json'):
        raise ValueError('private configuration/transcript forbidden: '+name)


def scan_payload(payload):
    """Never print matched credential contents. Historical paths are disclosed, not rewritten."""
    findings = []; paths = []
    for name, data in sorted(payload.items()):
        safe_name(name)
        text = data.decode('utf-8')
        for kind, pattern in SECRET_PATTERNS.items():
            for match in re.finditer(pattern, text):
                findings.append(dict(path=name, kind=kind, line=text.count('\n',0,match.start())+1))
        kinds = [kind for kind, pattern in (
            ('windows_user_path', r'[A-Za-z]:[\\/]+Users[\\/]'),
            ('guest_account_path', r'/home/(?:evalsolver|yumii)/'),
            ('connection_field', r'"(?:identity_file|known_hosts)"\s*:'),
        ) if re.search(pattern, text)]
        if kinds: paths.append(dict(path=name, kinds=kinds,
            classification='Historical or source-code path metadata; no credential contents; private reviewer only'))
    return dict(credential_findings=findings, path_exposures=paths,
                secret_values_logged=False, sanitized_originals=False,
                limitation='Pattern scan is defense in depth, not proof that arbitrary data is nonsensitive')


def exposure_scan(root, names):
    payload={}
    for name in names:
        p=Path(root)/name;regular(p,root);payload[name]=p.read_bytes()
    return scan_payload(payload)


def import_check(root, names):
    """Parse sources and local imports without importing any candidate package."""
    script_modules = {Path(n).stem for n in names if n.startswith('scripts/') and n.endswith('.py')}
    test_modules = {Path(n).stem for n in names if '/tests/' in n and n.endswith('.py')}
    nodes = 0; parsed = 0
    for name in sorted(names):
        if not name.endswith('.py'): continue
        tree = ast.parse((Path(root)/name).read_text(encoding='utf-8'), filename=name); parsed += 1
        local = script_modules if name.startswith('scripts/') else test_modules
        if name == 'provenance/phase5b/scripts/release_inventory_v1.py':
            local = script_modules
        if name == 'scripts/check_remediation_local.py':
            local = local | test_modules
        for node in ast.walk(tree):
            if isinstance(node, ast.Import): modules = [x.name.split('.')[0] for x in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level: continue
                modules = [node.module.split('.')[0]] if node.module else []
            else: continue
            nodes += 1
            for module in modules:
                if module not in sys.stdlib_module_names and module not in local|{'evalguard'}:
                    raise ValueError('missing import dependency: '+module+' in '+name)
    return dict(python_files_parsed=parsed, import_nodes_checked=nodes,
                candidate_modules_executed=False, scope='Static imports; bounded actual offline CLI checks are separate')


def inventory(root, reasons):
    root = Path(root)
    files = []
    for p in sorted(root.rglob('*')):
        name = p.relative_to(root).as_posix()
        if p.is_symlink() or getattr(p,'is_junction',lambda:False)():
            raise ValueError('release link/reparse point forbidden: '+name)
        safe_name(name)
        if p.is_dir(): continue
        if name == 'SUBMISSION_INVENTORY.json': continue
        safe_name(name); regular(p, root)
        if name not in reasons: raise ValueError('unclassified release file: '+name)
        files.append(dict(path=name, sha256=digest(p), size_bytes=p.stat().st_size, **reasons[name]))
    return dict(purpose='PRIVATE reviewer package; NEVER a solver bundle',
                schema_version='evalguard-private-release-1', published=False,
                license_granted=False, inventory_self_excluded=True,
                self_hash_policy='Inventory excludes itself; final ZIP and inventory hashes recorded externally',
                file_count=len(files), files=files)


def verify_inventory(root):
    root = Path(root)
    data = json.loads((root/'SUBMISSION_INVENTORY.json').read_text(encoding='utf-8'))
    expected = {r['path']:r for r in data['files']}
    if len(expected)!=len(data['files']): raise ValueError('duplicate inventory name')
    actual = set()
    for p in root.rglob('*'):
        name = p.relative_to(root).as_posix()
        if p.is_symlink() or getattr(p,'is_junction',lambda:False)():
            raise ValueError('release link/reparse point forbidden: '+name)
        safe_name(name)
        if p.is_dir(): continue
        if name=='SUBMISSION_INVENTORY.json': continue
        safe_name(name); regular(p,root); actual.add(name)
        row=expected.get(name,{})
        if row.get('sha256')!=digest(p) or row.get('size_bytes')!=p.stat().st_size:
            raise ValueError('release byte/size mismatch: '+name)
    if actual!=set(expected): raise ValueError('release inventory set mismatch')
    return data
