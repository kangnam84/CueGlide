"""Read-only completion gates. Evidence never supplies executable commands."""
import hashlib
import json
import re
from pathlib import Path


def evaluate(bundle):
    from . import evidence
    problems = []
    version = bundle.get('version', {})
    if not version.get('head') or version.get('dirty') is not False:
        problems.append('current_tree_not_clean')
    for kind in ('unit', 'live'):
        receipt = bundle.get(kind)
        if not isinstance(receipt, dict):
            problems.append(kind + '_missing_v2')
            continue
        problems.extend(kind + ':' + code for code in evidence.validate(receipt))
        prov = receipt.get('provenance', {})
        if prov.get('head') != version.get('head') or prov.get('dirty') is not False:
            problems.append(kind + ':stale_or_dirty')
        if version.get('tree_hash') and prov.get('tree_hash') != version['tree_hash']:
            problems.append(kind + ':tree_hash_mismatch')
        extra = receipt.get('extra', {})
        problems.extend(kind+':'+code for code in extra.get('input_problems',[]))
        if extra.get('scenario_hash') != bundle.get('scenario_hash'):
            problems.append(kind + ':contract_hash_mismatch')
        if bundle.get('runner_hashes') and extra.get('runner_hash') != bundle['runner_hashes'].get(kind):
            problems.append(kind + ':runner_hash_mismatch')
        for ref, digest in bundle.get('fixture_hashes', {}).get(kind, {}).items():
            if extra.get('fixture_hashes', {}).get(ref) != digest:
                problems.append(kind + ':fixture_hash_mismatch')
        expected = bundle.get('expected_' + kind)
        actual = [case.get('id') for case in receipt.get('cases', []) if case.get('status') not in ('blocked','interfered')]
        if not expected or set(actual) != set(expected) or len(actual) != len(set(actual)):
            problems.append(kind + ':coverage_incomplete')
        if any(case.get('status') != 'pass' for case in receipt.get('cases', [])):
            problems.append(kind + ':not_all_passed')
        if extra.get('required_not_passed'):
            problems.append(kind + ':required_not_passed')
        if kind == 'live':
            oracles = extra.get('oracle_results', {})
            for case_id in expected or []:
                checks = oracles.get(case_id)
                if bundle.get('expected_checks') and [(c.get('id'), c.get('expected')) for c in checks or []] != bundle['expected_checks'].get(case_id):
                    problems.append('live:oracle_contract_mismatch')
                if not checks or any(c.get('observed') is not c.get('expected') or type(c.get('expected')) is not bool for c in checks):
                    problems.append('live:oracle_incomplete')
                    break
            if bundle.get('trace_errors') is None or bundle.get('trace_errors'):
                problems.append('live:trace_receipt_mismatch')
    safety = bundle.get('open_safety')
    if safety is None or safety:
        problems.append('safety_unresolved_or_missing')
    if bundle.get('quality', {}).get('passed') is not True:
        problems.append('quality_failed')
    live_extra=bundle.get('live',{}).get('extra',{})
    return {'passed': not problems, 'problems': sorted(set(problems)),
            'flaky':live_extra.get('flaky',[]),'failure_history':live_extra.get('failure_history',{}),
            'live_receipts':live_extra.get('source_receipts',[])}


def manifest_models(manifest, case_ids):
    if (not isinstance(manifest,list) or not manifest or len(manifest)!=len(set(manifest))
            or any(not isinstance(model,str) or not re.fullmatch(r'[A-Za-z0-9_-]+|endpoint:\*',model) for model in manifest)):
        raise ValueError('invalid model manifest')
    models=[]
    for model in manifest:
        if model=='endpoint:*':
            aliases=sorted({ident.rsplit('.',1)[0] for ident in case_ids
                            if isinstance(ident,str) and re.fullmatch(r'endpoint-[a-f0-9]{16}\.[A-Za-z0-9_-]+',ident)})
            models.extend(aliases or ['endpoint-missing'])
        else: models.append(model)
    return models


def aggregate_live(receipts, version):
    """Latest pair wins within one clean source tree; failures remain visible."""
    from . import evidence
    if not version.get('head') or not version.get('tree_hash') or version.get('dirty') is not False: return None
    eligible=[r for r in receipts if r.get('kind')=='live' and
              all(r.get('provenance',{}).get(key)==version[key] for key in ('head','tree_hash','dirty'))]
    if not eligible: return None
    eligible.sort(key=lambda r:(r.get('finished',0),r.get('run_id','')))
    pairs={};failures={};sources={};oracles={};hashes={};input_problems=[]
    reference=eligible[-1].get('extra',{})
    for receipt in eligible:
        input_problems.extend(evidence.validate(receipt))
        extra=receipt.get('extra',{})
        for key in ('scenario_hash','runner_hash','fixture_hashes'):
            if extra.get(key)!=reference.get(key): input_problems.append('aggregate_'+key+'_mismatch')
        for case in receipt.get('cases',[]):
            ident=case['id'];pairs[ident]=dict(case)
            sources[ident]=receipt['run_id']
            oracles[ident]=extra.get('oracle_results',{}).get(ident,[])
            if case.get('trace'): hashes[case['trace']]=extra.get('trace_hashes',{}).get(case['trace'])
            if case['status'] in ('fail','error'):
                failures.setdefault(ident,[]).append({'run_id':receipt['run_id'],'status':case['status'],'failure_code':case.get('failure_code')})
    ids=sorted(pairs)
    extra={**reference,'expected_case_ids':ids,'oracle_results':oracles,'trace_hashes':hashes,
           'case_sources':sources,'source_receipts':[r['run_id'] for r in eligible],
           'failure_history':failures,'flaky':[ident for ident in ids if ident in failures and pairs[ident]['status']=='pass'],
           'input_problems':sorted(set(input_problems))}
    ident='aggregate-'+hashlib.sha256(json.dumps([(r['run_id'],r.get('digest')) for r in eligible]).encode()).hexdigest()[:16]
    return evidence.build(kind='live',run_id=ident,cases=[pairs[key] for key in ids],prov=version,
                          started=min(r['started'] for r in eligible),finished=max(r['finished'] for r in eligible),extra=extra)


def evaluate_workspace(root, version, quality):
    from . import evidence
    from .defects import open_safety
    root = Path(root).resolve()
    spec = root / 'benchmark/hud_live_scenarios.json'
    contract = hashlib.sha256(spec.read_bytes()).hexdigest()
    document = json.loads(spec.read_text(encoding='utf-8'))
    scenarios = document['scenarios']
    bundle = dict(version=version, quality=quality, scenario_hash=contract, trace_errors=[])
    bundle['runner_hashes'] = {kind: hashlib.sha256((root / ('benchmark/harness.py' if kind == 'unit' else 'benchmark/hud_live.py')).read_bytes()).hexdigest() for kind in ('unit','live')}
    bundle['fixture_hashes'] = {'unit': {'benchmark/korean.json': hashlib.sha256((root / 'benchmark/korean.json').read_bytes()).hexdigest()},
                               'live': {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in (root / 'benchmark/fixtures').rglob('*') if p.is_file() and not p.is_symlink()}}
    for kind in ('unit', 'live'):
        candidates = []
        for path in (root / '.lab/receipts').glob(kind + '-*.json'):
            try:
                receipt = evidence.load(path)
                if receipt.get('provenance', {}).get('head') == version.get('head'):
                    candidates.append((receipt.get('finished', 0), path.name, receipt))
            except (ValueError, OSError, TypeError):
                bundle['trace_errors'].append('receipt_corrupt')
        if candidates:
            bundle[kind] = aggregate_live([item[2] for item in candidates],version) if kind=='live' else max(candidates,key=lambda item:(item[0],item[1]))[2]
            if bundle[kind] is None:
                del bundle[kind]
                continue
            receipt = bundle[kind]
            bundle['trace_errors'].extend(evidence.validate(receipt, root=root))
            extra = receipt.get('extra', {})
            bundle['expected_' + kind] = extra.get('expected_case_ids', [])
            if kind == 'live':
                models = manifest_models(document.get('rules',{}).get('models'),[case.get('id') for case in receipt.get('cases',[])])
                bundle['expected_live'] = [model + '.' + row['id'] for model in models for row in scenarios]
                bundle['expected_checks'] = {model + '.' + row['id']: [(f'{prefix}{i:02d}', expected) for prefix, values, expected in [('E',row['expect'],True),('F',row['forbid'],False)] for i in range(len(values))]+[('F-claim',False)] for model in models for row in scenarios}
                for case in receipt.get('cases', []):
                    try:
                        ref = case.get('trace')
                        path = (root / ref).resolve()
                        if not path.is_relative_to(root / '.lab') or Path(root / ref).is_symlink():
                            raise ValueError()
                        raw = path.read_bytes()
                        trace = json.loads(raw)
                        source=extra.get('case_sources',{}).get(case['id'],receipt['run_id'])
                        if (trace.get('run_id') != source or trace.get('case_id') != case['id']
                                or trace.get('receipt_ref') != '.lab/receipts/live-' + source + '.json'
                                or extra.get('trace_hashes', {}).get(ref) != hashlib.sha256(raw).hexdigest()
                                or trace.get('checks') != extra.get('oracle_results', {}).get(case['id'])):
                            raise ValueError()
                    except (ValueError, OSError, TypeError, KeyError):
                        bundle['trace_errors'].append('trace_mismatch')
    ledger = root / '.lab/defects/events.local.jsonl'
    if ledger.is_file():
        try:
            bundle['open_safety'] = open_safety(ledger)
        except Exception:
            bundle['open_safety'] = None
    return evaluate(bundle)
