"""Private intake entry point: source adapters -> verified full details ->
dedup/paired JMA evidence -> existing classifier's prepared payload.
Never calls the classifier or publishes. Caller must supply permitted fetcher.
"""
from collections import defaultdict
from copy import deepcopy
import hashlib,json
from personal_sources import REGISTRY,parse_feed,verified_detail,PERSONAL_GOOGLE
from jma_edition import compact_xml
from entry import prepare,schema

def _hash(v):
 return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def collect_snapshot(feeds):
 rows=[];issues=[]
 for key,raw in feeds.items():
  try:rows.extend(parse_feed(key,raw))
  except (ValueError,TypeError,KeyError) as ex:issues.append({'feed':key,'reason':type(ex).__name__+': '+str(ex)})
 return rows,issues

def prepare_personal(rows,fetch,catalog=(),*,max_items=100,archive_dir=None,preserve_large_jma=False):
 if not isinstance(max_items,int) or not 1<=max_items<=10000:raise ValueError('bounded intake required')
 found={};bodies={};held=[];seen={};intake_aliases=defaultdict(list);structured_jma={};verified_rows={};structured_search=None
 def retain(full_key,record,full,original):
  from jma_backfill import source_payload
  from connected_cases import CaseSearch
  nonlocal structured_search
  if structured_search is None:structured_search=CaseSearch(catalog)
  q,exact=source_payload(original,record,full,structured_search);q['id']='jma_structured_'+full_key[:24]
  structured_jma[full_key]={'digest':full_key,'input':q,'identity_verified':bool(exact),'body_digest':hashlib.sha256(q['body'].encode()).hexdigest()}
  return exact
 for row in rows[:max_items]:
  # Only exact same source id, URL, title and date can reuse an earlier attempt.
  # The source and every original record reference are conserved.
  k=_hash([row.get(x) for x in ('feed','url','title','date','summary')])
  if k in seen:
   intake_aliases[k].append(row['url']);continue
  seen[k]=True
  try:
   verified,body=verified_detail(row,fetch)
   projected=compact_xml(body) if verified['feed'].startswith('jma_') else body
   if len(projected)>32000:
    if preserve_large_jma and verified['feed'].startswith('jma_'):
     retain(k,verified,body,row);continue
    raise ValueError('full_detail_over_existing_limit')
   found[k]=verified;bodies[k]=body;verified_rows[k]=row
  except Exception as ex:held.append({'feed':row.get('feed'),'url':row.get('url'),'reason':str(ex)[:160]})
 if len(rows)>max_items:held.append({'reason':'not_processed_item_limit','count':len(rows)-max_items})
 payload,records=prepare(found,catalog,bodies,expected_count=len(found),personal_mode=True) if found else ([],{})
 # Exact content groups, then narrow cross-format JMA pairs. No arbitrary
 # semantic/AI matching or same-time collapse.
 groups=defaultdict(list)
 for i,r in records.items():groups[r.get('dedup_key') or ('single',i)].append(i)
 by_pair=defaultdict(lambda:defaultdict(set))
 for key,ids in groups.items():
  for i in ids:
   p=records[i].get('pair_identity')
   if p:by_pair[p['key']][p['kind']].add(key)
 merged=set(); components=[]
 for key,by_kind in by_pair.items():
  if set(by_kind)!= {'VPWW53','VPWW54'} or any(len(x)!=1 for x in by_kind.values()):continue
  a,b=(next(iter(by_kind[k])) for k in ('VPWW53','VPWW54'))
  if a==b or a in merged or b in merged:continue
  merged.update((a,b));components.append(('jma_same_issuance',[a,b]))
 for k in groups:
  if k not in merged:components.append(('exact_body' if len(groups[k])>1 else 'single',[k]))
 ready=[];ready_records={};archive={};suppressed=0
 for basis,keys in components:
  members=sorted(i for k in keys for i in groups[k])
  reps=[min(groups[k]) for k in keys]
  if basis=='jma_same_issuance':
   rep=next(i for i in reps if records[i]['pair_identity']['kind']=='VPWW54')
  else:rep=min(members)
  original=records[rep]['input'];row=deepcopy(original)
  urls=list(dict.fromkeys(url for i in members for url in records[i]['input'].get('source_refs',[records[i]['url']])))
  row['source_refs']=urls
  if basis=='jma_same_issuance':
   # Both complete documents remain in the input. Neither older-form
   # property fields nor richer-format forecast fields are silently lost.
   row['body']='\n'.join(records[i]['pair_identity']['kind']+' '+records[i]['url']+'\n'+records[i]['input']['body'] for i in reps)
  body_ok=len(row['body'])<=32000
  archive[rep]={'basis':basis,'representative':rep,'members':members,'source_refs':urls,
                'original_records':{i:records[i] for i in members},'merged_body_within_limit':body_ok}
  if not body_ok:
   if preserve_large_jma and all(records[i]['input']['feed'].startswith('jma_') for i in members):
    for i in members:
     h=records[i]['digest'];retain(h,found[h],bodies[h],verified_rows[h])
   else:held.append({'reason':'paired_full_details_over_limit','source_refs':urls,'count':len(members)})
   continue
  ready.append(row);ready_records[rep]=deepcopy(records[rep]);ready_records[rep]['input']=row;ready_records[rep]['source_refs']=urls
  suppressed+=len(members)-1
 form=schema(ready)
 assert len(form['schema']['properties'])==len(ready)
 result={'payload':ready,'records':ready_records,'source_archive':archive,'held':held,
         'intake_aliases':dict(intake_aliases),'summary':{'input_rows':len(rows),'verified_details':len(found)+sum(k not in found for k in structured_jma),'ready':len(ready),
         'exact_intake_repeats':sum(map(len,intake_aliases.values())),'duplicate_rows_with_sources_retained':suppressed,
         'paired_issuances':sum(x['basis']=='jma_same_issuance' and x['merged_body_within_limit'] for x in archive.values()),
         'ai_calls':0,'published':0},'may_publish':False}
 if preserve_large_jma:
  result['structured_jma']=structured_jma;result['summary']['structured_jma_retained']=len(structured_jma)
 if archive_dir is not None:
  from private_snapshot import write_snapshot
  write_snapshot(archive_dir,result)
 return result
