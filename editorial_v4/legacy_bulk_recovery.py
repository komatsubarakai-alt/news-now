"""Separate offline legacy backlog assessment and finite official-source recovery.

A Google relay title/date is metadata, not full evidence. Never request the relay,
never infer a direct URL, and never close an ambiguous or date-only match. Only
explicitly researched official URLs may enter the bounded recovery pass.
"""
from collections import Counter,defaultdict
from datetime import datetime,timedelta,timezone
from pathlib import Path
import json,re,unicodedata,sys
# Match the direct production-worker entry point; tests previously imported via PYTHONPATH.
sys.path.append(str(Path(__file__).resolve().parents[1]))
from urllib.parse import urlsplit
from lxml import html
from legacy_migration import SNAPSHOT,_identity,_host
from personal_pipeline import _hash,prepare_personal
from personal_sources import REGISTRY,canonical_url
from tracking_v1 import atomic_save,date_time

LEDGER='legacy_bulk_recovery.json'
CATALOG='legacy_candidate_catalog.json'
MAX_INPUT_BYTES=60000
MAX_INPUT_CANDIDATES=100
MAX_CANDIDATE_ATTEMPTS=20
MAX_HTTP_REQUESTS=20
JST=timezone(timedelta(hours=9))
DATE_KIND='official_update_date_only'
# Each URL was identified independently on the named official publisher site.
# Only live page identity and date checks are authoritative, not stale search indexes.
OFFICIAL_CANDIDATES={
 '3f19e0f5ea2562d3f4e2f0078194c9ea79b44ccb448559299945316904cd9173':'https://www.city.sapporo.jp/s048/243007.html',
 '79c87443abc293bb9fb5f9efb5949477b9b89a6fce2ae08125f34cb1ce533301':'https://www.city.sapporo.jp/zoo/s077/243086.html',
 'd3418467c783cadcccaa7c3b6918050622e7d8ed8b4a9c2b5c0697d0794614c4':'https://www.city.sapporo.jp/s009/242941.html',
 '19652dc32020f9a2bd66a62cd47841d3ba75afe3507562659cae2f5298bd5ecc':'https://www.city.sapporo.jp/chuo/s152/242927.html',
 'b59c3363afcebab011abfb05cf0b7a5495773cf7efed4831a50b710101f3bac0':'https://www.city.sapporo.jp/s045/208158.html',
 '9e1be1a37599a86da32b2288560be5e2afaa58a3e273cdeaf538be768b4ccd07':'https://www.city.sapporo.jp/s025/156977.html',
 # Batch 2: direct official body and calendar update date independently verified.
 '823192b109a165487aff34de54d9ca17529abec492a3873c0d75095de297bbc5':'https://www.city.sapporo.jp/s013/242626.html',
 '1209056c05bac0aec9c670ecf1249e7a3f408e923de6b8c1366dfcaca811a5fe':'https://www.city.sapporo.jp/s021/242115.html',
 '504ce133460f9ae8ae94c7f49c84a1760519ceaa72e14465d7232c70369e1ae0':'https://www.city.sapporo.jp/s016/242684.html',
 'bd958bb71f7648787dd329fc0960956a034fe4b5ae86b7933584774d9d0611f4':'https://www.city.sapporo.jp/s057/180009.html',
 '46a6fc0dece22aa0799646c7f25264747bd87e28633da155ea2625ef1753cbde':'https://www.city.sapporo.jp/s377/124624.html',
 'b7a27e9d828a08aac356981cdc8a7150f1f36dae01ae79e71c9ccd7d58305713':'https://www.city.sapporo.jp/s038/242309.html',
 '82098bf156eedf045a9e01b13069bda26be1b6ff89becf2d04691de8e998fb6d':'https://www.city.sapporo.jp/s038/242036.html',
}

def _snapshot(state):
    obj=json.loads((Path(state)/SNAPSHOT).read_text())
    payload=obj['payload']
    if payload.get('version')!=1 or obj['sha256']!=_hash(payload):
        raise ValueError('legacy_snapshot_integrity_failure')
    return obj['sha256'],payload['records']

def _old_title(a):
    publisher,_=_identity(a)
    suffix=' - '+publisher
    t=a.get('title','')
    return t[:-len(suffix)] if publisher and t.endswith(suffix) else t

def _title_candidate(s):
    # Used for candidate retrieval only, never a duplicate proof.
    return re.sub(r'\s+','',unicodedata.normalize('NFKC',s or ''))

def _candidate_host(u):
    host=_host(u)
    return 'prtimes.com' if host=='prtimes.jp' else host

def _held_records(db,records):
    for key,v in db.items():
        if v.get('state')!='legacy_held':continue
        for old in v.get('legacy_ids',[]):
            if old not in records:raise ValueError('missing_legacy_original')
            yield old,records[old]['article']

def _allowed_candidate(a,url):
    # A candidate URL is not trusted evidence or permission to crawl a site.
    # Only the existing Sapporo official direct-HTML route is supported here.
    if not isinstance(url,str) or len(url)>300:return False
    try:
        p=urlsplit(url);pub,src=_identity(a)
        return (pub=='札幌市' and _host(src)=='www.city.sapporo.jp' and bool(_old_title(a)) and bool(date_time(a.get('published')))
                and p.scheme=='https' and p.netloc=='www.city.sapporo.jp' and not p.query and not p.fragment
                and bool(re.fullmatch(r'/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.html',p.path))
                and canonical_url('sapporo_city',url)==url)
    except (ValueError,TypeError):return False

def _strict_json(raw):
    def pairs(items):
        out={}
        for k,v in items:
            if k in out:raise ValueError('duplicate_legacy_candidate_key')
            out[k]=v
        return out
    if not isinstance(raw,str) or len(raw.encode())>MAX_INPUT_BYTES:raise ValueError('legacy_candidate_input_too_large')
    result=json.loads(raw or '{}',object_pairs_hook=pairs)
    if not isinstance(result,dict) or len(result)>MAX_INPUT_CANDIDATES:raise ValueError('invalid_legacy_candidate_input')
    return result

def candidate_catalog(state,db,now,raw=''):
    """Append explicit operator-discovered direct URLs to private persistent state.
    No network, no publication and no arbitrary search query execution.
    A replacement URL requires explicit input; all earlier URLs remain in history.
    The historical catalog may grow to the fixed old cohort size. This is separate
    from the candidate attempt and actual HTTP request budgets per execution.
    """
    state=Path(state);digest,records=_snapshot(state);path=state/CATALOG
    data=json.loads(path.read_text()) if path.exists() else {'version':1,'snapshot_sha256':digest,'entries':{}}
    if data.get('version')!=1 or data.get('snapshot_sha256')!=digest or not isinstance(data.get('entries'),dict):
        raise ValueError('legacy_candidate_catalog_integrity')
    entries=data['entries'];held={k for k,_ in _held_records(db,records)};incoming=_strict_json(raw)
    # Validate all entries before writing any of them.
    for old,url in incoming.items():
        if not isinstance(old,str) or not re.fullmatch(r'[0-9a-f]{64}',old) or old not in held or not _allowed_candidate(records[old]['article'],url):
            raise ValueError('unapproved_legacy_candidate_input')
    for old,entry in entries.items():
        if old not in records or not isinstance(entry,dict) or not isinstance(entry.get('history'),list) or not _allowed_candidate(records[old]['article'],entry.get('url')):
            raise ValueError('legacy_candidate_catalog_integrity')
        if any(not isinstance(x,dict) or not _allowed_candidate(records[old]['article'],x.get('url')) for x in entry['history']):
            raise ValueError('legacy_candidate_catalog_integrity')
    added=0;replaced=0
    for old,url in incoming.items():
        entry=entries.get(old)
        if entry and entry['url']==url:continue
        if not entry and OFFICIAL_CANDIDATES.get(old)==url:continue
        history=list(entry.get('history',[])) if entry else []
        if entry:
            history.append({k:v for k,v in entry.items() if k!='history'});replaced+=1
        elif old in OFFICIAL_CANDIDATES:
            history.append({'url':OFFICIAL_CANDIDATES[old],'method':'prior_fixed_manifest'});replaced+=1
        else:added+=1
        entries[old]={'url':url,'registered_at':now,'method':'operator_submitted_direct_official_url','history':history}
    if incoming or path.exists():atomic_save(path,data)
    active=dict(OFFICIAL_CANDIDATES);active.update({k:x['url'] for k,x in entries.items()})
    return active,{'registered_new':added,'registered_replacement':replaced,'known_candidate_count':sum(k in held for k in active)}

def assess(state,db,now):
    """Metadata-only assessment of all old holds, with no network or AI."""
    state=Path(state);digest,records=_snapshot(state)
    previous=json.loads((state/LEDGER).read_text()) if (state/LEDGER).exists() else {}
    if previous and previous.get('snapshot_sha256')!=digest:raise ValueError('legacy_recovery_snapshot_changed')
    prior=previous.get('official_attempts',{})
    by_title=defaultdict(list)
    for k,v in db.items():
        r=v.get('row',{})
        if r.get('feed') not in REGISTRY or v.get('state') in ('legacy_held','legacy_linked'):continue
        by_title[_title_candidate(r.get('title',''))].append((k,v))
    known_hosts={_candidate_host(u) for _,u in REGISTRY.values()}
    possible={};none=Counter();unmatched={};publishers=Counter();groups=Counter();held=0
    for old,a in _held_records(db,records):
        held+=1
        publisher,source=_identity(a);publishers[publisher]+=1
        title=_old_title(a);instant=date_time(a.get('published'));host=_candidate_host(source)
        groups[(publisher,title,instant)]+=1
        same_host=[(k,v) for k,v in by_title.get(_title_candidate(title),[]) if host and _candidate_host(v['row'].get('url'))==host]
        # Preserve all candidates. Even exact metadata is not verified body/edition.
        if same_host:
            exact=[(k,v) for k,v in same_host if instant and date_time(v['row'].get('date'))==instant]
            c=exact or same_host
            possible[old]={'reason':'same_host_title_and_time_metadata_only' if exact else 'same_host_title_different_time',
                           'queue_keys':sorted(k for k,_ in c)}
        else:
            reason='approved_host_but_direct_url_unknown' if host in known_hosts else 'no_approved_direct_route'
            none[reason]+=1;unmatched[old]=reason
    output={'version':1,'snapshot_sha256':digest,'checked_at':now,'legacy_total':len(records),'held':held,
            'metadata_only_candidates':possible,'unmatched_by_reason':dict(none),'unmatched_by_legacy_id':unmatched,
            'publisher_counts':dict(publishers),'same_legacy_metadata_groups':sum(n>1 for n in groups.values()),
            'same_legacy_metadata_rows':sum(n for n in groups.values() if n>1),
            'official_attempts':prior,'official_attempt_history':previous.get('official_attempt_history',{})}
    assert held==sum(none.values())+len(possible)
    atomic_save(state/LEDGER,output)
    return output

def _official_row(a,url,reader):
    publisher,source=_identity(a);title=_old_title(a);instant=date_time(a.get('published'))
    if (publisher!='札幌市' or _host(source)!='www.city.sapporo.jp' or not instant or not title or
        canonical_url('sapporo_city',url)!=url or urlsplit(url).query or urlsplit(url).fragment):
        raise ValueError('unapproved_official_candidate')
    obs=reader(url)
    if not obs or not obs.get('permitted') or obs.get('status')!=200 or obs.get('url')!=url or not obs.get('data'):
        raise ValueError(getattr(reader,'failure_reason',{}).get(url,'official_body_not_received'))
    dom=html.fromstring(obs['data'])
    if set(dom.xpath('//link[@rel="canonical"]/@href|//meta[@property="og:url"]/@content'))!={url}:
        raise ValueError('official_canonical_mismatch')
    titles=[''.join(x.itertext()).strip() for x in dom.xpath('//h1')]
    if titles!=[title]:raise ValueError('official_title_mismatch')
    days=set(re.findall(r'更新日\s*[:：]\s*(\d{4})年(\d{1,2})月(\d{1,2})日',' '.join(dom.xpath('//text()'))))
    if len(days)!=1:raise ValueError('official_update_date_unverified')
    y,m,d=map(int,days.pop());dt=datetime(y,m,d,tzinfo=JST)
    if dt.date()!=instant.astimezone(JST).date():raise ValueError('official_update_date_mismatch')
    # Source precision is one calendar day, never the relay's clock time.
    return {'feed':'sapporo_city','publisher':publisher,'url':url,'title':title,'date':dt.isoformat(),
            'date_kind':DATE_KIND,'publication_date':dt.date().isoformat(),'summary':''}

def recover_official(state,db,events,reader,now,merge_rows,archive,*,candidates=None):
    """Only finite known direct URLs; no RSS polls, no paid AI, no old hold closure."""
    state=Path(state);report=assess(state,db,now);_,records=_snapshot(state)
    c=OFFICIAL_CANDIDATES if candidates is None else candidates
    current=set(old for old,_ in _held_records(db,records));attempts=report['official_attempts'];added=0
    http_attempts=0;blocked_hosts=set();deferred=Counter();history=report['official_attempt_history']
    fp=state/'body_fingerprints.json';fingerprints=json.loads(fp.read_text()) if fp.exists() else {}
    for old,url in c.items():
        if old not in current:continue
        p=attempts.get(old,{})
        # Stable source failure or success is retried only if candidate URL changes.
        if p.get('url')==url:
            reason=p.get('reason','')
            if reason=='official_body_verified_update_day_only_original_not_identical':
                # A crash after saving the private receipt but before saving the
                # queue must not turn a missing queue row into a completed intake.
                saved=db.get(p.get('queue_key'),{})
                original_key=p.get('archive_body_key',p.get('body_key',''))
                bp=state/'bodies'/(original_key+'.json');effective=state/'bodies'/(p.get('body_key','')+'.json')
                if bp.is_file() and effective.is_file():
                    q=json.loads(bp.read_text());eq=json.loads(effective.read_text());a=records[old]['article']
                    instant=date_time(a.get('published'))
                    if (q.get('source_url')==url and q.get('feed')=='sapporo_city' and q.get('publisher')=='札幌市' and q.get('rss_title')==_old_title(a) and instant
                        and q.get('date_kind')==DATE_KIND and q.get('publication_date')==instant.astimezone(JST).date().isoformat()
                        and _hash([q['source_url'],q['date'],q['rss_title'],q['body']])==original_key and _hash([eq['source_url'],eq['date'],eq['rss_title'],eq['body']])==p['body_key']):
                        if saved.get('body_key')==p.get('body_key'):
                            continue
                        # Replay an already validated immutable body when a
                        # previous run saved its receipt before queue persistence.
                        row={'feed':q['feed'],'publisher':q['publisher'],'url':url,'title':q['rss_title'],'date':q['date'],
                             'date_kind':DATE_KIND,'publication_date':q['publication_date'],'summary':''}
                        key=_hash([row.get(k) for k in ('feed','url','title','date','summary')])
                        if key==p.get('queue_key') and (not saved or saved.get('state')=='waiting_body'):
                            merge_rows(db,[row],now);db[key].update(state='ready',body_key=p['body_key'],legacy_official_recovery=True);added+=1
                            continue
            elif reason in ('request_budget_exhausted','network_or_timeout','rate_limited','server_retry_after','http_408','http_425','http_500','http_502','http_503','http_504') or reason.startswith('robots_unverified:'):
                last=date_time(p.get('attempted_at'));current_time=date_time(now)
                if p.get('attempt_count',1)>=3 or (last and current_time and current_time-last<timedelta(hours=1)):
                    continue
            else:
                continue
        host=_host(url)
        # Static/persisted candidate totals have no per-run size restriction.
        # Only a new candidate attempt touches the existing guarded transport.
        # Never consume retry counts for candidates not actually attempted.
        if http_attempts>=MAX_CANDIDATE_ATTEMPTS:
            deferred['candidate_attempt_limit']+=1;continue
        if getattr(reader,'left',MAX_HTTP_REQUESTS)<=0:
            deferred['http_request_limit']+=1;continue
        if host in blocked_hosts:
            deferred['host_deferred']+=1;continue
        if p and p.get('url')!=url:
            old_history=history.setdefault(old,[])
            if p not in old_history:old_history.append(p)
        http_attempts+=1
        try:
            row=_official_row(records[old]['article'],url,reader)
            result=prepare_personal([row],reader,events,max_items=1)
            if len(result['payload'])!=1:raise ValueError((result.get('held') or [{'reason':'official_full_body_not_verified'}])[0]['reason'])
            q=result['payload'][0]
            if q.get('date_kind')!=DATE_KIND or not q.get('body') or q.get('source_url')!=url:
                raise ValueError('official_recovery_body_not_verified')
            original=archive(state,q);bk=original
            dedup=result['records'][q['id']].get('dedup_key')
            if dedup:
                bk=fingerprints.setdefault(dedup,original)
                existing=json.loads((state/'bodies'/(bk+'.json')).read_text())
                if _hash([existing['source_url'],existing['date'],existing['rss_title'],existing['body']])!=bk:
                    raise ValueError('verified_duplicate_archive_integrity')
            merge_rows(db,[row],now)
            key=_hash([row.get(k) for k in ('feed','url','title','date','summary')]);v=db[key]
            if v['state']=='waiting_body':
                v.update(state='ready',body_key=bk,legacy_official_recovery=True);added+=1
            elif v.get('body_key')!=bk:
                raise ValueError('official_recovery_existing_revision_different')
            attempts[old]={'url':url,'reason':'official_body_verified_update_day_only_original_not_identical',
                           'queue_key':key,'body_key':bk,'archive_body_key':original,'attempted_at':now,'official_update_date':row['publication_date'],
                           'attempt_count':p.get('attempt_count',0)+1 if p.get('url')==url else 1}
        except (ValueError,TypeError,KeyError,OSError) as exc:
            reason=str(exc)[:160]
            attempts[old]={'url':url,'reason':reason,'attempted_at':now,'attempt_count':p.get('attempt_count',0)+1 if p.get('url')==url else 1}
            # Robots uncertainty or explicit server pacing applies to the host,
            # not only to this title. Defer the remaining URLs without retries.
            if host and (reason.startswith('robots_unverified:') or reason in ('rate_limited','server_retry_after')):
                blocked_hosts.add(host)
        atomic_save(fp,fingerprints)
        atomic_save(state/LEDGER,report)
    assess(state,db,now)
    eligible={k:u for k,u in c.items() if k in current}
    pending=sum(k not in attempts or attempts[k].get('url')!=u for k,u in eligible.items())
    return summary(state)|{'new_verified_ready':added,'new_candidate_attempts':http_attempts,'deferred_this_run':dict(deferred),
                           'known_candidate_count':len(eligible),'candidate_not_yet_attempted':pending}

def summary(state):
    p=Path(state)/LEDGER
    if not p.is_file():return {'state':'not_started'}
    r=json.loads(p.read_text());digest,_=_snapshot(state)
    if r.get('snapshot_sha256')!=digest:raise ValueError('legacy_recovery_snapshot_changed')
    return {'state':'assessed','checked_at':r['checked_at'],'legacy_total':r['legacy_total'],'held_at_check':r['held'],
            'metadata_candidates':dict(Counter(x['reason'] for x in r['metadata_only_candidates'].values())),
            'unmatched_by_reason':r['unmatched_by_reason'],'same_legacy_metadata_groups':r['same_legacy_metadata_groups'],
            'same_legacy_metadata_rows':r['same_legacy_metadata_rows'],
            'official_attempts':dict(Counter(x['reason'] for x in r['official_attempts'].values()))}


def run(state,reader,now,events,*,candidates=None,candidate_manifest=''):
    """Standalone state entry point; no production publication or AI execution."""
    from production import archive,merge_rows
    from legacy_migration import migrate_legacy,bridge_legacy,legacy_stats
    state=Path(state)
    db=json.loads((state/'queue.json').read_text())
    before=(state/SNAPSHOT).read_bytes()
    migrate_legacy(state,db,now)
    linked=bridge_legacy(state,db)
    registration={}
    if candidates is None:
        candidates,registration=candidate_catalog(state,db,now,candidate_manifest)
    elif candidate_manifest:
        raise ValueError('legacy_candidate_input_conflict')
    result=recover_official(state,db,events,reader,now,merge_rows,archive,candidates=candidates)
    result['candidate_registration']=registration
    assert before==(state/SNAPSHOT).read_bytes(), 'legacy_snapshot_modified'
    atomic_save(state/'queue.json',db)
    return result|{'strict_linked_this_run':linked,'legacy':legacy_stats(db),'ai_calls':0,'published_updates':0}

if __name__=='__main__':
    import os
    from personal_reader import PersonalReader
    from state_repo import checkout,commit
    # This executable must never have paid credentials or an enabled AI flag.
    if os.environ.get('OPENAI_API_KEY') or os.environ.get('NEWSNOW_AI_ENABLED')!='false':
        raise ValueError('legacy_recovery_must_be_unpaid')
    token=os.environ.pop('NEWS_NOW_STATE_TOKEN','');dst,branch=checkout(Path(os.environ['RUNNER_TEMP'])/'news-now-legacy-private-state',token)
    reader=PersonalReader(live=True,max_requests=MAX_HTTP_REQUESTS)
    now=datetime.now(timezone.utc).isoformat()
    result=run(dst/'newsnow-v4',reader,now,json.loads(Path('events.json').read_text()),candidate_manifest=os.environ.pop('NEWSNOW_LEGACY_CANDIDATES',''))
    result['private_state_commit']=commit(dst,branch,token)
    result['run_id']=os.environ.get('GITHUB_RUN_ID','');result['last_run_at']=now;result['requests_used']=MAX_HTTP_REQUESTS-reader.left
    atomic_save('editorial_legacy_recovery_health.json',result)
    print(json.dumps(result,ensure_ascii=False))
