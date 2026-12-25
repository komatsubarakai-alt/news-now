"""Coalesce fully verified identical JMA issuance formats without losing body.
Pair only exact unprocessed editions and preserve each original private body.
"""
import copy
import re
from collections import defaultdict
from xml.etree import ElementTree as ET
from personal_pipeline import _hash
from jma_system import roots,product
from jma_edition import child,val,pair_identity
from source_first import time_of
from tracking_v1 import atomic_save

FAMILIES={'VPFJ50':('VPFJ','府県気象情報','50'),'VPFJ51':('VPFJ','府県気象解説情報','51'),
          'VPCJ50':('VPCJ','地方気象情報','50'),'VPCJ51':('VPCJ','地方気象解説情報','51'),
          'VPZJ50':('VPZJ','全般気象情報','50'),'VPZJ51':('VPZJ','全般気象解説情報','51')}
def pair_key(q):
    code=product(q.get('feed'),q.get('source_url'))
    if q.get('feed')!='jma_extra' or code not in (*FAMILIES,'VPWW53','VPWW54'):return None
    rr=roots(q)
    if len(rr)!=1:return None
    r=rr[0]
    if code in ('VPWW53','VPWW54'):
        result=pair_identity(ET.tostring(r,encoding='unicode'),q['source_url'])
        if not result:return None
        return ('VPWW',result['key'],code)
    family,title,variant=FAMILIES[code]
    c,h,b=(child(r,k) for k in ('Control','Head','Body'))
    if any(x is None for x in (c,h,b)) or val(c,'Status')!='通常' or val(h,'InfoType')!='発表' or val(c,'Title')!=title or q.get('rss_title')!=title:return None
    kind='同一現象用平文情報' if variant=='50' else '気象解説情報'
    if val(h,'InfoKind')!=kind:return None
    headline=child(h,'Headline')
    if headline is None:return None
    common=[val(c,'DateTime'),val(c,'EditorialOffice'),val(c,'PublishingOffice'),val(h,'Title'),
            val(h,'ReportDateTime'),val(h,'TargetDateTime'),val(h,'EventID'),val(h,'Serial'),val(headline,'Text')]
    if not all(common) or not common[7].isdigit() or not re.fullmatch('[A-Za-z0-9]+',common[6]) or not all(time_of(common[n]) for n in (0,4,5)) or not time_of(q.get('date')):return None
    if abs((time_of(common[0])-time_of(q['date'])).total_seconds())>120:return None
    # Both control and head clocks, unique event ID, serial and headline must
    # agree exactly. Changed revisions and unrelated same-time reports never pair.
    return (family,_hash(common),code)

def pair_ready(state,db,body,archive):
    groups=defaultdict(lambda:defaultdict(set))
    rows=defaultdict(list)
    # If any member is already processed, hold or corrected, do not re-pair
    # that body. The original historical version remains independent.
    by_body=defaultdict(list)
    for v in db.values():
        if v.get('body_key'):by_body[v['body_key']].append(v)
    protected=('answer','raw_answer','editorial_correction','event_id','previous_event_id','jma_pair_original_body_key')
    for key,items in by_body.items():
        if any(v.get('state')!='ready' or any(v.get(f) for f in protected) for v in items):continue
        if not all(v.get('row',{}).get('feed')=='jma_extra' for v in items):continue
        q=body(state,key)
        if not q:continue
        p=pair_key(q)
        if p:
            family,identity,code=p;groups[(family,identity)][code].add(key);rows[key]=items
    pairs=0;members=0;over_limit=0
    for (family,identity),by in groups.items():
        expected={'VPWW53','VPWW54'} if family=='VPWW' else {family+'50',family+'51'}
        if set(by)!=expected or any(len(v)!=1 for v in by.values()):continue
        a,b=(next(iter(by[k])) for k in sorted(expected))
        if a==b:continue
        qa,qb=body(state,a),body(state,b)
        if not qa or not qb:continue
        combined=copy.deepcopy(qb)
        combined['id']='jma_pair_'+_hash([a,b])[:24]
        combined['source_refs']=list(dict.fromkeys(qa.get('source_refs',[qa['source_url']])+qb.get('source_refs',[qb['source_url']])))
        combined['body']='\n'.join(product(q['feed'],q['source_url'])+' '+q['source_url']+'\n'+q['body'] for q in (qa,qb))
        if len(combined['body'])>32000:
            over_limit+=1;continue
        key=archive(state,combined)
        proof={'family':family,'identity':identity,'original_body_keys':[a,b],'combined_body_key':key,'source_refs':combined['source_refs']}
        directory=state/'jma_pair_records';directory.mkdir(parents=True,exist_ok=True)
        atomic_save(directory/(key+'.json'),proof)
        for prior in (a,b):
            for v in rows[prior]:
                v.update(body_key=key,jma_pair_original_body_key=prior,jma_pair_identity=identity)
                members+=1
        pairs+=1
    return {'pairs':pairs,'member_rows':members,'over_full_body_limit':over_limit}
