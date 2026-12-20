"""Read-only, ID-only failure aggregation. Never executes trace instructions."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from . import evidence

_ID=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,159}\Z')
_CODES={'timeout','model_unavailable','oracle_unmapped','unmapped_expect','unmapped_forbid','unimplemented_or_unobserved','adapter_error','cleanup_failed'}

def _id(value, fallback='unknown'):
    return value if isinstance(value,str) and _ID.fullmatch(value) else fallback

def summarize(paths, *, root='.', manifest_hash=None):
    root=Path(root).resolve(); groups={}; scanned=0;unreadable=0;legacy=0;linked=0;seen=set();input_errors=0
    def signal(scenario,criterion,code,run='unknown'):
        key=(_id(scenario),_id(criterion),code)
        item=groups.setdefault(key,dict(scenario_id=key[0],criterion_id=key[1],failure_code=code,count=0,runs=set()))
        item['count']+=1;item['runs'].add(_id(run))
    def read(path):
        nonlocal unreadable
        try:
            p=Path(path); p=p if p.is_absolute() else root/p
            if not p.resolve().is_relative_to(root/'.lab'):raise ValueError()
            if any(x.is_symlink() for x in [p,*p.parents] if x.is_relative_to(root) and x!=root):raise ValueError()
            raw=json.loads(p.read_text(encoding='utf-8-sig'),object_pairs_hook=evidence._pairs)
            if not isinstance(raw,dict):raise ValueError()
            return raw
        except (OSError,ValueError,UnicodeError,RuntimeError):unreadable+=1;return None
    for path in paths:
        normalized=str(Path(path).absolute())
        if normalized in seen:continue
        seen.add(normalized);scanned+=1;data=read(path)
        if data is None:signal('unknown','input','receipt_or_trace_missing_corrupt');input_errors+=1;continue
        if data.get('schema')==2:
            issues=[x for x in evidence.validate(data) if x not in ('dirty_tree','legacy_v1')]
            if issues:signal('unknown','receipt','receipt_corrupt');input_errors+=1;continue
            if manifest_hash is not None and data.get('extra',{}).get('manifest_hash')!=manifest_hash:
                signal('unknown','receipt','manifest_mismatch');input_errors+=1;continue
            run=data['run_id']
            for case in data['cases']:
                if case['status']!='pass':
                    code=case.get('failure_code');signal(case['id'],'case',code if code in _CODES else 'case_not_passed',run)
                trace=case.get('trace')
                if trace:
                    target=read(root/trace)
                    if target is None:signal(case['id'],'trace','trace_missing_corrupt',run);input_errors+=1
                    elif (target.get('run_id'),target.get('case_id'))!=(run,case['id']):signal(case['id'],'trace','trace_join_mismatch',run);input_errors+=1
                    else:
                        hashes=data.get('extra',{}).get('trace_hashes',{})
                        if trace in hashes and hashlib.sha256((root/trace).read_bytes()).hexdigest()!=hashes[trace]:signal(case['id'],'trace','trace_hash_mismatch',run);input_errors+=1
            continue
        if 'schema' not in data and isinstance(data.get('cases'),list):
            legacy+=1;signal('unknown','link','legacy_unlinked');continue
        if not isinstance(data.get('checks'),list):signal('unknown','input','schema_error');input_errors+=1;continue
        run=data.get('run_id');case=data.get('case_id');ref=data.get('receipt_ref')
        if not run or not case or not ref:
            legacy+=1;signal(data.get('scenario'),'link','legacy_unlinked');run='legacy'
        else:
            if not evidence._safe_trace(ref):receipt=None
            else:receipt=read(root/ref)
            source=Path(path);source=source if source.is_absolute() else root/source
            source_ref=source.relative_to(root).as_posix()
            if receipt is None or receipt.get('run_id')!=run or not any(c.get('id')==case and c.get('trace')==source_ref for c in receipt.get('cases',[]) if isinstance(c,dict)):
                signal(case,'link','receipt_missing_or_unlinked',run);input_errors+=1
            elif evidence.validate(receipt):
                # Dirty receipts are still diagnostic, not completion evidence.
                if any(x not in ('dirty_tree',) for x in evidence.validate(receipt)):signal(case,'link','receipt_corrupt',run);input_errors+=1
                else:linked+=1
            else:linked+=1
        for check in data['checks']:
            if not isinstance(check,dict):signal(case,'check','schema_error',run);input_errors+=1;continue
            expected=check.get('expected');observed=check.get('observed',check.get('actual'))
            if type(expected) is not bool:signal(case,'check','schema_error',run);input_errors+=1;continue
            if type(observed) is bool and observed is expected:continue
            reason=check.get('reason')
            code=('oracle_unmapped' if reason in ('unmapped_expect','unmapped_forbid','unimplemented_or_unobserved') else 'observation_unknown') if type(observed) is not bool else ('forbidden_observed' if not expected else 'observation_failed')
            signal(data.get('scenario_id',data.get('scenario',case)),check.get('criterion_id',check.get('id')),code,run)
    rows=[]
    for key,item in sorted(groups.items()):
        runs=sorted(item.pop('runs'));item.update(id=hashlib.sha256('|'.join(key).encode()).hexdigest()[:20],first_run=runs[0],last_run=runs[-1],run_order='lexical',repeat_count=max(0,item['count']-1));rows.append(item)
    return dict(date=datetime.now(timezone.utc).date().isoformat(),manifest_hash=manifest_hash if isinstance(manifest_hash,str) and re.fullmatch('[0-9a-f]{64}',manifest_hash) else None,scanned=scanned,unreadable=unreadable,legacy_unlinked=legacy,linked=linked,observed=bool(scanned),failures=rows,exit_code=2 if input_errors or not scanned else 1 if rows else 0)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('paths',nargs='*');p.add_argument('--root',default='.');args=p.parse_args(argv)
    result=summarize(args.paths,root=args.root);print(json.dumps(result,ensure_ascii=False));return result['exit_code']
if __name__=='__main__':raise SystemExit(main())
