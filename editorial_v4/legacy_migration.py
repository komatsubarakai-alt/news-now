"""Offline, private import of the old queue. Never read a relay or invent a body."""
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
from datetime import datetime
import copy
import hashlib
import json
from tracking_v1 import atomic_save, date_time
from queue_policy import article_fingerprint, pause_reason, already_saved_group, revision_wait_times
from pending_triage import group_key, preflight, fingerprint
from publication_safety import load_corrections
from personal_pipeline import _hash
from personal_sources import REGISTRY, canonical_url

AUTO_KEYS = tuple(k for k in REGISTRY if k not in ('egov_list','egov_result','npa','jrwest'))
SNAPSHOT = 'legacy_migration_snapshot.json'
FILES = ('news_inbox.json','status_pending.json','tracking_pending.json','collection_triage.json',
         'status_triage.json','tracking_triage.json','events.json','news_status.json',
         'queue_monitor_state.json','queue_health.json','data_corrections.json')


def _read(root, filename, default):
    p = root / filename
    return json.loads(p.read_text()) if p.exists() else copy.deepcopy(default)


def _host(url):
    try: return urlsplit(url or '').hostname
    except ValueError: return None


def _identity(article):
    source = article.get('rss_source') or {}
    return (source.get('name') or '', source.get('url') or '')


def _direct_row(a):
    """Only use an already recorded direct URL at an approved source."""
    name, source = _identity(a)
    if not a.get('url') or not a.get('title') or not date_time(a.get('published')):
        return None
    candidates = []
    for k in AUTO_KEYS:
        publisher, feed = REGISTRY[k]
        try:
            same_url = canonical_url(k, a['url']) == a['url']
        except ValueError:
            same_url = False
        if same_url and name == publisher and (source == feed or _host(source) == _host(feed)):
            candidates.append(k)
    if len(candidates) != 1:
        return None
    k = candidates[0]
    return {'feed':k,'url':a['url'],'title':a['title'],'date':a['published'],
            'summary':a.get('description',''),'publisher':REGISTRY[k][0]}


def _snapshot(root, now):
    collection = _read(root,'collection_triage.json',{'items':{}})['items']
    status = _read(root,'status_triage.json',{'items':{}})['items']
    tracking = _read(root,'tracking_triage.json',{'items':{}})['items']
    events = _read(root,'events.json',[])
    known = {a['url']:a for e in events for a in e.get('articles',[])}
    registry = load_corrections(root/'data_corrections.json')
    originals = {f:_read(root,f,[]) for f in ('news_inbox.json','status_pending.json','tracking_pending.json')}
    classified = {fingerprint(g) for g in _read(root,'news_status.json',[])}
    stages = {
        'collection':[{'articles':[a]} for a in originals['news_inbox.json']
                      if collection.get(a.get('url'),{}).get('status','queued')=='queued'],
        'status_generation':[g for g in originals['status_pending.json']
                             if not pause_reason(g,status) and not already_saved_group(g,events)
                             and fingerprint(g) not in classified],
        'tracking':[g for g in originals['tracking_pending.json'] if not preflight(g,known,registry,tracking)],
    }
    seen = _read(root,'queue_monitor_state.json',{'first_seen':{}})['first_seen']
    records, stage_stats = {}, {}
    for stage, groups in stages.items():
        stage_ids = set()
        for g in groups:
            mark = group_key(g)
            entry = status.get(mark,{}) if stage=='status_generation' else tracking.get(mark,{}) if stage=='tracking' else {}
            for a in g.get('articles',[]):
                key = article_fingerprint(a)
                firsts = [date_time(seen.get(key)),*revision_wait_times(entry,a),
                          *revision_wait_times(collection.get(a.get('url'),{}),a)]
                first = min([d for d in firsts if d] or [now])
                r = records.setdefault(key,{'article':copy.deepcopy(a),'first_seen_at':first.isoformat(),'group_refs':[]})
                r['first_seen_at'] = min(date_time(r['first_seen_at']),first).isoformat()
                ref = {'stage':stage,'group_key':mark,'group_fingerprint':fingerprint(g)}
                if ref not in r['group_refs']: r['group_refs'].append(ref)
                stage_ids.add(key)
        stage_stats[stage] = {'groups':len(groups),'unique_articles':len(stage_ids)}
    return {'version':1,'snapshot_at':now.isoformat(),'source_groups':originals,'records':records,
            'stage_stats':stage_stats,'source_sha256':{f:hashlib.sha256((root/f).read_bytes()).hexdigest()
            for f in FILES if (root/f).is_file()},'old_health':_read(root,'queue_health.json',{})}


def migrate_legacy(state, db, now, repo_root=Path('.')):
    """Import once from fixed originals; reconstruct idempotently after interruption."""
    state, root = Path(state), Path(repo_root)
    now = date_time(now) if isinstance(now,str) else now
    p = state / SNAPSHOT
    if p.exists():
        obj = json.loads(p.read_text())
        snap = obj['payload']
        if obj['sha256'] != _hash(snap) or snap['version'] != 1:
            raise ValueError('legacy_snapshot_integrity_failure')
    else:
        snap = _snapshot(root, now)
        state.mkdir(parents=True,exist_ok=True)
        atomic_save(p,{'payload':snap,'sha256':_hash(snap)})
    for key, rec in snap['records'].items():
        a = rec['article']
        row = _direct_row(a)
        if row:
            db_key = _hash([row.get(x) for x in ('feed','url','title','date','summary')])
            status, reason = 'waiting_body','legacy_direct_source_requires_full_body'
        else:
            db_key = 'legacy:'+key
            row = {'feed':'legacy_unapproved','url':a.get('url',''),'title':a.get('title',''),
                   'date':a.get('published',''),'summary':a.get('description',''),'publisher':_identity(a)[0]}
            status = 'legacy_held'
            reason = ('legacy_google_relay_no_permitted_verified_body' if _host(row['url'])=='news.google.com'
                      else 'legacy_source_no_verified_approved_route')
        v=db.setdefault(db_key,{'row':row,'state':status,'reason':reason,'attempts':0,
                                'first_seen_at':rec['first_seen_at']})
        earlier=min(date_time(v['first_seen_at']),date_time(rec['first_seen_at'])).isoformat()
        v['first_seen_at']=earlier
        ids=v.setdefault('legacy_ids',[])
        if key not in ids: ids.append(key)
    return legacy_stats(db, snap)


def legacy_stats(db, snap=None):
    records=[v for v in db.values() if v.get('legacy_ids')]
    totals=Counter()
    for v in records: totals[v['state']]+=len(v['legacy_ids'])
    out={'legacy_unique_articles':sum(totals.values()),'legacy_states':dict(totals),
         'legacy_held':totals['legacy_held'],'legacy_evidence_linked':totals['legacy_linked'],
         'legacy_google_held':sum(len(v['legacy_ids']) for v in records if
             v['state']=='legacy_held' and v.get('reason')=='legacy_google_relay_no_permitted_verified_body'),
         'legacy_oldest_wait_at':min((v['first_seen_at'] for v in records),default=None)}
    if snap is not None:
        out.update(legacy_stage_counts=snap['stage_stats'],legacy_original_groups={k:len(v) for k,v in snap['source_groups'].items()})
    return out


def _match_token(row):
    # Require exact title (only strip the known Google publisher suffix), instant,
    # publisher AND independently verified source host. No similarity rules.
    publisher = row.get('publisher','')
    title = row.get('title','')
    t=date_time(row.get('date'))
    return (publisher,title,t)


def bridge_legacy(state, db):
    """Link independently verified matching source evidence; never copy RSS to body.
    Legacy relay edition cannot be proven byte-identical. Preserve it as a separate
    linked history row; the verified direct entry alone undergoes normal AI.
    """
    state=Path(state)
    p=state/SNAPSHOT
    if not p.exists(): return 0
    obj=json.loads(p.read_text());snap=obj['payload']
    if obj['sha256']!=_hash(snap): raise ValueError('legacy_snapshot_integrity_failure')
    # All eligible candidates must have a digest-checked, complete archive.
    by_token={}
    for k,v in db.items():
        row=v.get('row',{})
        feed=row.get('feed')
        body_key=v.get('body_key')
        if not body_key or feed not in REGISTRY or v.get('state') in ('waiting_body','legacy_held','legacy_linked'): continue
        if len(body_key)!=64 or any(c not in '0123456789abcdef' for c in body_key): continue
        body_file=state/'bodies'/(body_key+'.json')
        if not body_file.is_file(): continue
        q=json.loads(body_file.read_text())
        if (not q.get('body') or q.get('body_kind') not in ('publisher_article_body','official_xml') or
            _hash([q['source_url'],q['date'],q['rss_title'],q['body']])!=body_key or
            q['source_url']!=row.get('url') or q.get('rss_title')!=row.get('title') or
            date_time(q.get('date'))!=date_time(row.get('date')) or
            q.get('publisher')!=row.get('publisher') or q.get('feed')!=feed or
            canonical_url(feed,q['source_url'])!=q['source_url'] or q.get('date_kind') in ('report_as_of','official_update_date_only')):
            continue
        by_token.setdefault(_match_token(row),[]).append((k,v,q))
    linked=0
    for k,v in db.items():
        if v.get('state')!='legacy_held': continue
        rec=snap['records'][v['legacy_ids'][0]];a=rec['article']
        publisher, original_source=_identity(a)
        title=a.get('title','')
        suffix=' - '+publisher
        if publisher and title.endswith(suffix):title=title[:-len(suffix)]
        instant=date_time(a.get('published'))
        if not publisher or not instant or not _host(original_source):continue
        candidates=[x for x in by_token.get((publisher,title,instant),[]) if
                    _host(original_source)==_host(x[2]['source_url'])]
        if len(candidates)!=1:continue
        target_key,target,q=candidates[0]
        v.update(state='legacy_linked',reason='approved_source_exact_title_time_publisher_host_evidence_not_identical_revision',
                 evidence_queue_key=target_key,evidence_body_key=target['body_key'])
        target['first_seen_at']=min(date_time(target['first_seen_at']),date_time(v['first_seen_at'])).isoformat()
        linked+=1
    return linked
