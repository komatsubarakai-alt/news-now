"""Private review retry bookkeeping.

No API calls or publication. Only a material change to an input's candidate
evidence, or a changed adjudication policy, can schedule another evaluation.
The immutable article body and historical answers remain untouched.
"""
from collections import defaultdict
from copy import deepcopy
from difflib import SequenceMatcher
import hashlib,json
from connected_cases import CaseSearch
from source_first import time_of

PROTECTED = {'editorial_exclusion','withdrawn_editorial','editorial_correction'}
# The release guard preserves an explicit correction; a new official edition
# will be collected and evaluated independently.
EVIDENCE_HOLDS = {'prior_case_missing','prior_verified_body_missing',
                  'pair_identity_unknown','multiple_candidate_cases',
                  'tracking_uncertain','tracking_case_mismatch',
                  'tracking_new_case_uncertain','publication_guard_held',
                  'publication_outbox_conflict','unresolved',
                  'pending_peer_wait','pending_peer_ambiguous',
                  'pending_peer_unresolved','held_existing_case',
                  'jma_warning_release_not_new','jma_warning_mixed_state','jma_known_later_transition',
                  # Existing tracking proof guard failures: reconsider only
                  # after changed full-body evidence or adjudication policy.
                  'uncertain_or_invalid_evidence','uncertain_relation',
                  'schedule_identity_uncertain','identity_confidence',
                  'article_identity_unproved','name_article_contradiction',
                  'event_article_contradiction','event_name_unproved',
                  'event_target_mismatch','progress_quote_missing',
                  'stage_not_supported_by_quote','multiple_independent_events'}
TRANSIENT = {'rate_limited','provider_unavailable','transport_error',
             'timeout','retry_format','format_or_evidence_invalid',
             'pair_format_or_evidence_invalid'}
MAX_POLICY_RETRIES_PER_RUN = 24
# For explicitly transient failures only. Unchanged evidence holds never use
# the timed retry branch. All invocations share the existing budget gate.
TRANSIENT_BACKOFF_HOURS=(1,4,24)
META='review_retry'

def _digest(v):
 return hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def _grouped(db):
 groups=defaultdict(list)
 for v in db.values():
  if v.get('body_key'):groups[v['body_key']].append(v)
 return groups

def _protected(group):
 return any(v.get('editorial_correction') or v.get('previous_event_id')
            or v.get('reason') in PROTECTED or
            v.get('state') in ('accepted','excluded') for v in group)

def _candidate_rows(q,events):
 search=CaseSearch(events)
 hits={v['id']:v for v in search(q['rss_title'],q['date'])}
 return [e for e in events if not e.get('merged_into') and (e['event_id'] in hits or
         any(a.get('url')==q['source_url'] for a in e.get('articles',[])))]

def _peer_keys(group):
 keys=set()
 for v in group:
  for field in ('peer_body_key','prior_peer_body_key','pending_peer_body_key'):
   k=v.get(field)
   if isinstance(k,str) and k:keys.add(k)
  for field in ('pending_peer_keys','peer_body_keys','prior_body_keys'):
   keys.update(k for k in v.get(field,[]) if isinstance(k,str) and k)
  decision=v.get('peer_decision',{})
  if isinstance(decision,dict):
   keys.update(k for k in decision.get('prior_body_keys',[]) if isinstance(k,str) and k)
  rel=v.get('peer_links',[])
  if isinstance(rel,list):
   for item in rel:
    if isinstance(item,dict):
     for field in ('body_key','earlier_body_key','later_body_key','peer_body_key'):
      k=item.get(field)
      if isinstance(k,str) and k:keys.add(k)
 return keys

def _context(q,group,db,events,outbox,body_loader):
 candidates=[]
 for e in _candidate_rows(q,events):
  articles=[]
  for a in e.get('articles',[]):
   k=a.get('verified_body_key')
   full=body_loader(k) if k else None
   articles.append((a.get('url',''),k or '',bool(full and full.get('source_url')==a.get('url'))))
  if not any(a[2] for a in articles):continue
  candidates.append({'id':e['event_id'],'held':e.get('publication_status')=='held',
                     'merged_into':e.get('merged_into') or '',
                     'body_refs':sorted(set(articles)),
                     'outbox_conflict':outbox.get(e['event_id'],{}).get('status')=='conflict'})
 # Accepted peers are new verified evidence. Do not fingerprint temporary
 # states ready/classified/review; that causes mutual retry oscillation.
 peers=[]; discovered=[]
 explicit=_peer_keys(group); own={v.get('body_key') for v in group}
 seen=set()
 for v in db.values():
  k=v.get('body_key')
  if not k or k in own or v.get('editorial_correction') or v.get('previous_event_id'):continue
  if k in explicit and v.get('state')=='accepted' and body_loader(k):
   peers.append((k,v.get('event_id','')))
  if k in explicit or k in seen or v.get('state') not in ('ready','classified','review','accepted','excluded'):continue
  # Use the same conservative shortlist as classifier_v4. Similarity is
  # only a new candidate to compare, never evidence of same-event identity.
  # RSS metadata is only a cheap prefilter: verify the immutable body too.
  if not q.get('body_kind') or q.get('body_kind')=='official_xml':continue
  row=v.get('row') or {}
  dt=time_of(q.get('date'));rd=time_of(row.get('date'))
  if dt and rd and abs((dt-rd).total_seconds())>7*86400:continue
  if row.get('title') and SequenceMatcher(None,q['rss_title'],row['title'],autojunk=False).ratio()<.50:continue
  seen.add(k);p=body_loader(k)
  if not p or p.get('body_kind')!=q.get('body_kind'):continue
  pd=time_of(p.get('date'))
  if not dt or not pd or abs((dt-pd).total_seconds())>7*86400:continue
  if SequenceMatcher(None,q['rss_title'],p.get('rss_title',''),autojunk=False).ratio()<.50:continue
  discovered.append(k)
 return {'cases':sorted(candidates,key=lambda c:c['id']),
         'accepted_peers':sorted(set(peers)), 'verified_peer_candidates':sorted(set(discovered))}

def _verified_candidates(ctx):
 return [c for c in ctx['cases'] if not c['held'] and not c['merged_into']
         and any(x[2] for x in c['body_refs'])]

def retry_payload(q,events):
 """Refresh candidate metadata only; full article/date/url remains immutable."""
 return dict(q,case_candidates=CaseSearch(events)(q['rss_title'],q['date']))

def mark_review(group,q,db,events,outbox,*,body_loader,now,policy_revision,
                reason):
 """Use instead of a bare state=review assignment, after each held attempt."""
 if not reason:reason='unresolved'
 ctx=_context(q,group,db,events,outbox,body_loader)
 for v in group:
  old=v.get(META,{})
  attempts=old.get('attempts',0)
  history=deepcopy(old.get('history',[]))
  # The preceding attempt, if any, already survives in history from scheduling.
  v.update(state='review',reason=reason)
  v[META]=dict(policy_revision=policy_revision,evidence=_digest(ctx),
              checked_at=now.isoformat(),attempts=attempts,history=history)
 return ctx

def prepare_review_retries(db,events,outbox,*,body_loader,now,policy_revision,
                           max_bodies=MAX_POLICY_RETRIES_PER_RUN):
 """Advance at most max_bodies unique groups via actual changed evidence.

 A pre-feature hold without evidence snapshot is baselined, not blindly sent
 again. Explicit missing-prior holds can be retried immediately if a verified
 prior now exists; they cannot have had such a prior at the first hold.
 The caller persists db *before* any paid request. A restarted process then
 uses ready/classified states and the history of the old decision.
 """
 if not isinstance(max_bodies,int) or max_bodies<0:raise ValueError('invalid_retry_bound')
 groups=_grouped(db)
 results={'scheduled':0,'baselined':0,'unchanged':0,'protected':0,'missing_body':0,
          'deferred':0,'reclassified':0,'tracking_only':0}
 ordered=sorted(groups.items(),key=lambda kv:(min((v.get('first_seen_at','') for v in kv[1]), default=''),kv[0]))
 for key,group in ordered:
  review=[v for v in group if v.get('state')=='review']
  if not review:continue
  if _protected(group):results['protected']+=1;continue
  # Preserve group-level reason and never resume a conflicting group.
  reasons={v.get('reason','unresolved') for v in review}
  if len(reasons)!=1:results['protected']+=1;continue
  reason=reasons.pop()
  # Permit explicitly declared pending-peer reason family, not arbitrary
  # unknown reasons, and hold protected editorial decisions permanently.
  recognized=reason in EVIDENCE_HOLDS or reason in TRANSIENT or reason.startswith(('pending_peer_','peer_'))
  if not recognized:results['protected']+=1;continue
  q=body_loader(key)
  if not q:results['missing_body']+=1;continue
  ctx=_context(q,group,db,events,outbox,body_loader);sig=_digest(ctx)
  old=next((v.get(META) for v in review if isinstance(v.get(META),dict)),None)
  policy_changed=bool(old and old.get('policy_revision')!=policy_revision)
  evidence_changed=bool(old and old.get('evidence')!=sig)
  reason_to_retry=None
  if policy_changed:reason_to_retry='policy_changed'
  elif evidence_changed:reason_to_retry='verified_candidate_context_changed'
  elif not old and ((reason=='prior_case_missing' and _verified_candidates(ctx)) or
                   ((reason=='prior_case_missing' or reason.startswith(('pending_peer_','peer_'))) and ctx['accepted_peers'])):
   reason_to_retry='prior_now_verified'
  elif not old and reason=='prior_verified_body_missing' and ctx['cases'] and all(
      any(a[2] for a in c['body_refs']) for c in ctx['cases'] if not c['held'] and not c['merged_into']) and _verified_candidates(ctx):
   reason_to_retry='prior_body_now_available'
  elif not old and reason not in TRANSIENT and ctx['verified_peer_candidates']:
   reason_to_retry='first_peer_evidence_review'
  elif reason in TRANSIENT and old:
   n=old.get('attempts',0);last=time_of(old.get('checked_at'))
   if n<len(TRANSIENT_BACKOFF_HOURS) and last and (now-last).total_seconds()>=TRANSIENT_BACKOFF_HOURS[n]*3600:
    reason_to_retry='transient_retry_due'
  if not reason_to_retry:
   if old:results['unchanged']+=1
   else:
    mark_review(group,q,db,events,outbox,body_loader=body_loader,now=now,
                policy_revision=policy_revision,reason=reason)
    results['baselined']+=1
   continue
  if results['scheduled']>=max_bodies:results['deferred']+=1;continue
  # Use already validated classifications when only tracking evidence changes.
  # On policy change or unresolved decision, refresh case_candidates and classify.
  answer=review[0].get('answer')
  new_state='ready' if policy_changed or not answer or answer.get('route')=='unresolved' else 'classified'
  for v in group:
   meta=deepcopy(v.get(META,old or {}));history=meta.get('history',[])
   history.append({'at':now.isoformat(),'reason':v.get('reason',reason),
                   'raw_answer':deepcopy(v.get('raw_answer')),
                   'answer':deepcopy(v.get('answer')),
                   'trigger':reason_to_retry,'previous_policy':meta.get('policy_revision'),
                   'previous_evidence':meta.get('evidence')})
   v[META]=dict(history=history,attempts=meta.get('attempts',0)+1,
                policy_revision=policy_revision,evidence=sig,checked_at=now.isoformat())
   v['state']=new_state
   # Keep old labels for tracking and historical audit. Existing classify()
   # overwrites the active response only after a fresh valid answer.
  results['scheduled']+=1
  results['reclassified' if new_state=='ready' else 'tracking_only']+=1
 return results
