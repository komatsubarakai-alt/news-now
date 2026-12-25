"""Finite, human-reviewed official substitute sources for legacy manual holds.
Does not retrieve Google relay links or treat different editions as identical.
"""
from collections import Counter
from pathlib import Path
from copy import deepcopy
import json, re
from personal_sources import REGISTRY
from personal_pipeline import _hash
from tracking_v1 import atomic_save,date_time
from pending_triage import group_key,fingerprint
from operator_review import review_revision

# These specific URLs were retrieved and full bodies verified via the existing
# allowlist and robots-aware source adapter on 2026-12-26.
_SOURCES=(
 ('sapporo_city','https://www.city.sapporo.jp/s016/237802.html','令和8年度第11回定例市長記者会見記録','2026-10-07T14:00:00+09:00'),
 ('sapporo_city','https://www.city.sapporo.jp/s016/238281.html','第1回北海道副首都推進会議に出席しました','2026-10-15T00:00:00+09:00'),
 ('prtimes','https://prtimes.com/main/html/rd/p/000000073.000137033.html','newmo北海道、社名・ブランドを「エゾタク」に刷新 新川通営業所を正式開業','2026-10-08T12:07:00+09:00'),
 ('prtimes','https://prtimes.com/main/html/rd/p/000000074.000137033.html','newmoグループ、北海道のタクシー会社「江別ハイヤー」の株式取得に関する契約を締結','2026-10-08T14:00:00+09:00'),
)
SCHOOL_KEYS=('053e8aa4bfaeb247ca214d68','2b8878fec22ee2dae97f1c1c','ff6bbde881bed1378cf89eed')
TAXI_KEYS=('9ee434a19445065f3d3efafa','79aa3c4c2287bb5c8e2f782e','7d86f9fa2b79c0edbaf99898')
VICE_KEYS=('8497bfdc86c0f08791f114da','04e8c2605c055ea8be42a262')
SCHOOL_EVENT='91f93057-10f0-4a7b-b557-87023c0335da'
TAXI_EVENT='e07d39ee-7cf2-4895-a948-14fd727c0d76'
SCHOOL_URL=_SOURCES[0][1]
VICE_URL=_SOURCES[1][1]
TAXI_URLS=(_SOURCES[2][1],_SOURCES[3][1])
LEDGER='operator_legacy_manual_review.json'

def source_rows():
    return [{'feed':f,'publisher':REGISTRY[f][0],'url':u,'title':t,'date':d,'summary':''} for f,u,t,d in _SOURCES]

def prepare_sources(db,merge_rows,now):
    """Add only missing finite approved source editions; never add relay URLs."""
    count=0
    for r in source_rows():
        matches=[v for v in db.values() if v.get('row',{}).get('url')==r['url']]
        if matches:
            for v in matches:
                if v.get('row',{}).get('feed')==r['feed']:v['operator_manual_source']=True
            continue
        merge_rows(db,[r],now)
        key=_hash([r.get(k) for k in ('feed','url','title','date','summary')])
        db[key]['operator_manual_source']=True;count+=1
    return count

def verified_sources(db,state,body):
    result={}
    for r in source_rows():
        candidates=[]
        for v in db.values():
            if v.get('row',{}).get('url')!=r['url'] or not v.get('body_key'):continue
            q=body(state,v['body_key'])
            if not q or q.get('source_url')!=r['url'] or q.get('feed')!=r['feed'] or q.get('body_kind')!='publisher_article_body':continue
            if q.get('rss_title')!=r['title'] or date_time(q.get('date'))!=date_time(r['date']):continue
            candidates.append((v['body_key'],q))
        unique={k:q for k,q in candidates}
        if len(unique)==1:result[r['url']]=next(iter(unique.items()))
    return result

def adjudicate_legacy(state,db,events,body,now,repo_root=Path('.')):
    """Resolve exact manual hold references only when independent facts are proved.
    A legacy relay is retained as distinct provenance, not republished or
    converted to a verified article. Existing published events stay intact.
    """
    p=Path(state)/LEDGER
    ledger=json.loads(p.read_text()) if p.exists() else {'version':1,'records':{}}
    triage=json.loads((Path(repo_root)/'tracking_triage.json').read_text()).get('items',{}) if (Path(repo_root)/'tracking_triage.json').exists() else {}
    records=ledger['records']
    for k,v in triage.items():
        if v.get('status')!='manual_review':continue
        record={'group_hash':_hash(v['group']),'source_fingerprint':fingerprint(v['group']),'review_revision':review_revision(v),'status':'waiting','original_reason':v.get('reason')}
        prior=records.get(k)
        if not prior or any(prior.get(f)!=record[f] for f in ('group_hash','source_fingerprint','review_revision')):
            records[k]=record
    found=verified_sources(db,state,body)
    by_id={e['event_id']:e for e in events if e.get('publication_status')!='held' and not e.get('merged_into')}
    def close(keys,urls,eid,proof,note):
        if eid not in by_id or any(u not in found for u in urls):return
        qtext='\n'.join(found[u][1]['body'] for u in urls)
        if any(x not in qtext for x in proof):return
        for k in keys:
            if k not in records or records[k]['status']!='waiting' or k not in triage:continue
            v=triage[k]
            if v.get('status')!='manual_review' or group_key(v['group'])!=k:continue
            records[k].update(status='independent_official_evidence_case_linked',event_id=eid,
                direct_source_urls=list(urls),verified_body_keys=[found[u][0] for u in urls],note=note,reviewed_at=now)
    close(SCHOOL_KEYS,(SCHOOL_URL,),SCHOOL_EVENT,('給食費の無償化','基準','量や献立'), '市長会見の学校給食質疑で同じ政策を確認。既存公開案件に一次資料を確認済み。Google再配信元本文の同一性は断定しない。')
    close(TAXI_KEYS,TAXI_URLS,TAXI_EVENT,('エゾタク','新川通営業所','江別ハイヤー','契約を締結'), '企業自身の開業・株式譲受契約の発表を確認済み。既存公開案件に対応、個別のGoogle記事を新規掲載しない。')
    # The first meeting is new verified coverage; only close after that source
    # is actually published in the linked event, not merely retrieved.
    if VICE_URL in found:
        target=next((eid for eid,e in by_id.items() if any(a.get('url')==VICE_URL and a.get('verified_body_key')==found[VICE_URL][0] for a in e.get('articles',[]))),None)
        if target:close(VICE_KEYS,(VICE_URL,),target,('北海道副首都推進会議','出席しました'),'公式の第1回会議開催報告で確認し、既存または新規の公開案件に紐付けた。')
    atomic_save(p,ledger)
    counts=Counter(v['status'] for v in records.values())
    return {'total':len(records),'waiting':counts.get('waiting',0),'official_evidence_linked':counts.get('independent_official_evidence_case_linked',0),'source_verified':len(found)}
