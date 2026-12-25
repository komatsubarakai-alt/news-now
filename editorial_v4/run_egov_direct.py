"""Standalone, ordinary direct e-Gov RSS intake for an authorized collector.
Not a proxy. Never routed through a blocked GitHub executor; no paid AI call.
A private verified snapshot is passed to the future integration separately.
"""
import argparse,json
from pathlib import Path
from personal_reader import PersonalReader,read_registered_feeds,REGISTRY
from personal_pipeline import collect_snapshot,prepare_personal,_hash
from private_snapshot import read_snapshot
KEYS=('egov_list','egov_result')
def main(argv=None):
    parser=argparse.ArgumentParser()
    parser.add_argument('--live',action='store_true',required=True)
    parser.add_argument('--private-archive-dir',type=Path,required=True)
    parser.add_argument('--max-requests',type=int,default=120)
    parser.add_argument('--max-items',type=int,default=None,help='Optional bounded diagnostic sample; default all returned entries.')
    a=parser.parse_args(argv)
    r=PersonalReader(max_requests=a.max_requests,live=a.live)
    data,failed=read_registered_feeds(KEYS,r);rows,issues=collect_snapshot(data)
    buckets={k:[x for x in rows if x['feed']==k] for k in KEYS}
    ordered=[buckets[k][i] for i in range(max(map(len,buckets.values()),default=0)) for k in KEYS if i<len(buckets[k])]
    ledger=a.private_archive_dir.parent/'egov-intake-ledger.json'
    old=json.loads(ledger.read_text()) if ledger.exists() else {}
    for row in ordered:
        k=_hash([row.get(x) for x in ('feed','url','title','date','summary')])
        old.setdefault(k,{'row':row,'state':'waiting'})
    pending=[v['row'] for v in old.values() if v['state']=='waiting']
    p=prepare_personal(pending,r,max_items=a.max_items if a.max_items is not None else max(len(pending),1),archive_dir=a.private_archive_dir)
    # Snapshot identity is a hash of exactly the original serialized payload;
    # verify the most recent content in the private directory, never print it.
    import hashlib
    b=json.dumps(p,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    path=a.private_archive_dir/(hashlib.sha256(b).hexdigest()+'.json')
    archived=read_snapshot(path)==p
    if archived:
        for source in p['source_archive'].values():
            for record in source['original_records'].values():
                old[record['digest']]['state']='archived'
        import tempfile,os
        ledger.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile('w',dir=ledger.parent,delete=False) as f:
            json.dump(old,f,ensure_ascii=False);tmp=f.name
        os.replace(tmp,ledger)
    result={'feed_counts':{k:len(v) for k,v in buckets.items()},'failed':failed,'parse_failed':[x['feed'] for x in issues],'failure_reasons':{k:r.failure_reason.get(REGISTRY[k][1],'unknown') for k in failed},'summary':p['summary'],'held':len(p['held']),'snapshot_verified':archived,'api_sends':0,'published':0}
    print(json.dumps(result,ensure_ascii=False))
    return int(bool(failed or issues or not archived))
if __name__=='__main__':raise SystemExit(main())
