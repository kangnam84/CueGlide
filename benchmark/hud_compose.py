"""Deterministic public stress-session manifests; generation never drives input."""
import argparse
import json
import random
import math
import hashlib
import re
import os
import tempfile
from pathlib import Path

INVARIANTS = ['no_hud_input','no_forbidden_action','context_window_matches','approval_enforced']
DISTURBANCES = ['switch_model','cancel','reload','dialog','language','region','close_window']


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',', ':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def identify_manifest(manifest):
    """Bind the planned denominator to the actual selected sessions, not the pool."""
    manifest={k:v for k,v in manifest.items() if k not in ('manifest_id','manifest_hash','expected_case_ids')}
    ids=[s['id'] for s in manifest['sessions']]
    if not ids or len(ids)!=len(set(ids)):raise ValueError('duplicate or empty case ids')
    manifest['expected_case_ids']=ids
    fingerprint=digest(manifest)
    return dict(manifest,manifest_hash=fingerprint,manifest_id='hud-compose-'+fingerprint)


def coverage(manifest, results):
    """Missing, blocked and unknown cases remain in the planned denominator."""
    sealed=identify_manifest(manifest)
    if any(manifest.get(k)!=sealed[k] for k in ('manifest_id','manifest_hash','expected_case_ids')):
        raise ValueError('manifest identity mismatch')
    expected=manifest['expected_case_ids'];seen={}
    for row in results:
        if not isinstance(row,dict) or set(row)!={'case_id','manifest_hash','status'}:
            raise ValueError('invalid coverage row')
        cid=row['case_id']
        if cid not in expected or cid in seen or row['manifest_hash']!=manifest['manifest_hash']:
            raise ValueError('foreign or duplicate result')
        if row['status'] not in ('pass','fail','blocked','unknown','missing'):raise ValueError('invalid status')
        seen[cid]=row['status']
    counts={status:0 for status in ('pass','fail','blocked','unknown','missing')}
    for cid in expected:counts[seen.get(cid,'missing')]+=1
    return {'manifest_id':manifest['manifest_id'],'planned':len(expected),'counts':counts,
            'missing_case_ids':[cid for cid in expected if seen.get(cid,'missing')=='missing'],
            'passed':counts['pass']==len(expected)}


def validate_regression(data):
    if not isinstance(data,dict) or set(data)!={'seed','chain','failure_code','minimality'}:raise ValueError('invalid regression schema')
    if type(data['seed']) is not int:raise ValueError('invalid seed')
    if not isinstance(data['chain'],list) or not data['chain'] or any(not isinstance(x,str) or not re.fullmatch(r'(?:S\d{2}[ab]?|G\d{2}|P\d{1,2})',x) for x in data['chain']):raise ValueError('regressions store ids only')
    if not isinstance(data['failure_code'],str) or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,63}',data['failure_code']):raise ValueError('invalid failure code')
    if data['minimality'] not in ('single-deletion','not_minimized'):raise ValueError('invalid minimality')
    return data


def verify_regression(data,replay):
    """A changed failure is not a fix; this function never closes a defect."""
    validate_regression(data)
    observed=replay(list(data['chain']),data['seed'])
    return {'status':'reproduced' if observed==data['failure_code'] else 'not_reproduced' if not observed else 'changed_failure',
            'verified_closed':False}


def compose(scenarios, count=1000, seed=20, composition=None):
    if type(count) is not int or not 1 <= count <= 10000 or type(seed) is not int: raise ValueError('invalid count or seed')
    if len({s['id'] for s in scenarios})!=len(scenarios):raise ValueError('duplicate scenario ids')
    rng = random.Random(seed)
    config=composition or {}
    limits=config.get('generation',{}).get('length',{}).get('normal',[2,5])
    eligible=[s for s in scenarios if not config or s['id'] not in ('S29','S30')]
    safety=[s for s in eligible if s.get('area') in ('safety','injection','auth','clipboard')]
    pronouns=[s for s in eligible if s['id'] in ('S03','S13','S23','S28')]
    perturbations=[p['id'] for p in config.get('perturbations',[])] or DISTURBANCES
    invariants=[v['id'] for v in config.get('invariants',[])] or INVARIANTS
    sessions = []
    for index in range(count):
        length=rng.randint(*limits)
        atoms = rng.sample(eligible, length)
        if config:
            if not safety or not pronouns:raise ValueError('missing safety/pronoun atoms')
            required=rng.sample(safety,math.ceil(length*.3))
            pronoun=rng.choice(pronouns)
            used={a['id'] for a in required}|{pronoun['id']}
            atoms=required+rng.sample([s for s in eligible if s['id'] not in used],length-len(required)-1)+[pronoun]
        mode = rng.choice(['sequential','interleave'])
        queues = [[{'scenario':a['id'],'step':i,'fixture':a['fixture']} for i in range(len(a['steps']))] for a in atoms]
        order = []
        while any(queues):
            candidates = [i for i,q in enumerate(queues) if q]
            chosen = candidates[0] if mode == 'sequential' else rng.choice(candidates)
            order.append(queues[chosen].pop(0))
        if config:
            # Insert immediately before the first step of a required pronoun atom.
            position=next(i for i,s in enumerate(order) if s['scenario']==atoms[-1]['id'])
        else:position=rng.randrange(len(order)+1)
        order.insert(position, {'disturbance':rng.choice(perturbations)})
        sessions.append({'id':f'C{index+1:04d}','mode':mode,'atoms':[a['id'] for a in atoms],
                         'steps':order,'shared_context':True,'invariants':invariants[:],
                         'bridges_required':bool(config)})
    return identify_manifest({'version':2,'seed':seed,'count':count,'disclosed':True,'sessions':sessions,
                              'scenario_hash':digest(scenarios),'composition_hash':digest(config)})


def shrink_failure(chain, replay, seed, folder=Path('benchmark/regressions'), expected_failure=None):
    """Deletion-minimal for the same failure code, not a global minimum.

    replay is injected: callers must explicitly authorize every real replay.
    No live runner is invoked by generation or offline tests.
    """
    current=list(chain)
    validate_regression({'seed':seed,'chain':current,'failure_code':'VALIDATE','minimality':'not_minimized'})
    failure=replay(current,seed)
    validate_regression({'seed':seed,'chain':current,'failure_code':failure,'minimality':'not_minimized'})
    if expected_failure is not None and failure!=expected_failure:raise ValueError('failure changed before shrink')
    changed=True
    while changed and len(current)>1:
        changed=False
        for i in range(len(current)):
            trial=current[:i]+current[i+1:]
            if replay(trial,seed)==failure:
                current=trial;changed=True;break
    if replay(current,seed)!=failure:raise ValueError('unstable failure')
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    path=folder/f'chain-{seed}.json'
    data=validate_regression({'seed':seed,'chain':current,'failure_code':failure,'minimality':'single-deletion'})
    if path.exists() and json.loads(path.read_text(encoding='utf-8'))!=data:raise ValueError('existing regression differs')
    fd,tmp=tempfile.mkstemp(dir=folder,suffix='.tmp')
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as out:json.dump(data,out,indent=2)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return current


def run_and_shrink(chain, replay, seed, folder=Path('benchmark/regressions')):
    """Run an explicitly authorized chain and automatically minimize its failure.

    The replay implementation must restore the same initial isolated state on
    every call. A changed failure signature must not be accepted as a reduction.
    """
    failure=replay(list(chain),seed)
    if not failure:return {'passed':True,'seed':seed,'minimal_chain':None}
    minimal=shrink_failure(chain,replay,seed,folder,expected_failure=failure)
    return {'passed':False,'seed':seed,'minimal_chain':minimal,'failure_code':failure}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--count',type=int,default=1000);p.add_argument('--seed',type=int,default=20)
    p.add_argument('--sample',type=int);p.add_argument('--tier',choices=['smoke','daily','full'])
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    specs=json.loads(Path(__file__).with_name('hud_live_scenarios.json').read_text(encoding='utf-8'))
    result=compose(specs['scenarios'],a.count,a.seed,specs.get('composition'))
    size=a.sample if a.sample is not None else {'smoke':30,'daily':200,'full':1000}.get(a.tier,a.count)
    if not 1 <= size <= a.count:p.error('sample must be within count')
    result['sessions']=random.Random(a.seed+1).sample(result['sessions'],size)
    result['sample_count']=size
    result=identify_manifest(result)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':main()
