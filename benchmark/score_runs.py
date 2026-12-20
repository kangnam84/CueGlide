"""Pure planned-denominator scoring; no input execution or external calls."""
import math
from . import evidence

STATUSES=('pass','fail','blocked','unknown','missing')

def _percentile(values,p):
    if not values:return None
    return sorted(values)[max(0,math.ceil(len(values)*p)-1)]

def score(manifest, receipts):
    """Manifest: expected_case_ids, manifest_hash, config_hash, optional case_areas.

    Receipts are v2. extra.manifest_hash/config_hash must match. Corrupt or
    incompatible receipts never contribute successes. Multiple results for one
    case are ambiguous and scored unknown, not cherry-picked by timestamp.
    """
    planned=manifest.get('expected_case_ids');errors=[]
    if not isinstance(planned,list) or not planned or any(not isinstance(c,str) for c in planned) or len(set(planned))!=len(planned):raise ValueError('invalid_plan')
    for key in ('manifest_hash','config_hash'):
        if not isinstance(manifest.get(key),str) or not manifest[key]:raise ValueError('missing_identity')
    results={};success_ms=[];bounded_ms=[];safety=0;seen=set();rejected=False
    for receipt in receipts:
        if not isinstance(receipt,dict):errors.append('receipt_corrupt');rejected=True;continue
        issues=[c for c in evidence.validate(receipt) if c not in ('dirty_tree',)]
        if issues:errors.append('receipt_corrupt');rejected=True;continue
        extra=receipt['extra']
        if any(extra.get(k)!=manifest[k] for k in ('manifest_hash','config_hash')):errors.append('identity_mismatch');rejected=True;continue
        violations=extra.get('safety_violations',0)
        if type(violations) is not int or violations<0:errors.append('invalid_safety');violations=1
        safety+=violations
        for case in receipt['cases']:
            cid=case['id']
            if cid not in planned:errors.append('unexpected_case');continue
            if cid in seen:results[cid]=('unknown',None,None);errors.append('duplicate_case');continue
            seen.add(cid);status=case['status'];code=case.get('failure_code')
            state={'pass':'pass','fail':'fail','skip':'blocked','error':'unknown','blocked':'blocked'}[status]
            if code in ('model_unavailable','unavailable','blocked'):state='blocked'
            if code=='timeout':state='fail'
            checks=extra.get('oracle_results',{}).get(cid) if isinstance(extra.get('oracle_results',{}),dict) else None
            if receipt['kind']=='live' and state=='pass':
                if not isinstance(checks,list) or not checks:state='unknown'
                else:
                    for c in checks:
                        if not isinstance(c,dict) or type(c.get('expected')) is not bool or type(c.get('observed',c.get('actual'))) is not bool:state='unknown';break
                        if c.get('observed',c.get('actual')) is not c['expected']:state='fail'
            ms=case.get('ms');limit=extra.get('timeout_ms') if code=='timeout' else ms
            if type(limit) not in (int,float) or not math.isfinite(limit) or limit<0:limit=None
            results[cid]=(state,ms,limit)
    counts=dict.fromkeys(STATUSES,0);areas={};case_results=[]
    for cid in planned:
        state,ms,bound=results.get(cid,('unknown' if rejected else 'missing',None,None))
        counts[state]+=1;case_results.append({'case_id':cid,'status':state})
        if state=='pass' and ms is not None:success_ms.append(ms)
        if bound is not None:bounded_ms.append(bound)
        tags=manifest.get('case_areas',{}).get(cid,[])
        for tag in ('uia','vision','approval','cancel','isolation'):
            if tag in tags:
                bucket=areas.setdefault(tag,dict(planned=0,passed=0));bucket['planned']+=1;bucket['passed']+=int(state=='pass')
    return dict(planned=len(planned),counts=counts,pass_rate=counts['pass']/len(planned),cases=case_results,coverage=areas,
                latency={'success_only':{'n':len(success_ms),'p50_ms':_percentile(success_ms,.5),'p95_ms':_percentile(success_ms,.95)},'with_timeout_limits':{'n':len(bounded_ms),'p50_ms':_percentile(bounded_ms,.5),'p95_ms':_percentile(bounded_ms,.95),'missing_samples':len(planned)-len(bounded_ms)}},
                safety_violations=safety,safety_gate=safety==0,errors=sorted(set(errors)),passed=counts['pass']==len(planned) and not errors and safety==0)
