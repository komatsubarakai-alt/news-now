"""Private immutable verified payload archive. Never publish; historical data
are never relabelled as newly fetched or substituted for a changed body."""
from pathlib import Path
from hashlib import sha256
import json,os,tempfile
def digest(body):return sha256(body.encode('utf-8')).hexdigest()
def validate_structured_jma(result):
    extra=result.get('structured_jma',{})
    if not isinstance(extra,dict):raise ValueError('structured JMA archive invalid')
    for k,record in extra.items():
        if not isinstance(k,str) or len(k)!=64 or any(c not in '0123456789abcdef' for c in k) or not isinstance(record,dict) or record.get('digest')!=k or not isinstance(record.get('identity_verified'),bool):raise ValueError('structured JMA identity invalid')
        q=record.get('input',{})
        if not isinstance(q,dict) or q.get('id')!='jma_structured_'+k[:24] or q.get('feed') not in ('jma_extra','jma_eqvol') or q.get('body_kind')!='official_xml' or not isinstance(q.get('body'),str) or digest(q['body'])!=record.get('body_digest'):raise ValueError('structured JMA proof invalid')
def write_snapshot(directory,result):
    if result.get('may_publish') is not False or result.get('summary',{}).get('published')!=0:raise ValueError('not private intake')
    validate_structured_jma(result)
    payload=result['payload'];records=result['records']
    if len(payload)!=len(records) or any(records[q['id']]['input']!=q for q in payload):raise ValueError('inconsistent verified snapshot')
    data=json.dumps(result,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    key=sha256(data).hexdigest();directory=Path(directory);directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    path=directory/(key+'.json')
    if path.exists():
        if path.read_bytes()!=data:raise ValueError('snapshot integrity failure')
        return path
    fd,tmp=tempfile.mkstemp(dir=directory,prefix='.verified-')
    try:
        with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.link(tmp,path)  # no overwrite; immutable old revisions retained
    except FileExistsError:
        if path.read_bytes()!=data:raise ValueError('snapshot integrity failure')
    finally:os.unlink(tmp)
    return path
def read_snapshot(path):
    path=Path(path);b=path.read_bytes()
    if path.stem!=sha256(b).hexdigest():raise ValueError('snapshot integrity failure')
    data=json.loads(b);validate_structured_jma(data);p=data['payload'];r=data['records']
    if len(p)!=len(r) or any(r[q['id']]['input']!=q for q in p):raise ValueError('inconsistent snapshot')
    return data
def historical_exact(result,manifest):
    """Use saved full bodies only if pinned historical identity and body hash agree.
    No network, no publication, no current-status assertion."""
    qmap={q['id']:q for q in result['payload']}; rmap=result['records'];found={};missing=[]
    for row in manifest:
        i=row['id'];q=qmap.get(i)
        if not q or i not in rmap or rmap[i]['input']!=q or digest(q['body'])!=row['body'] or q['feed']!=row['feed']:missing.append(i);continue
        if row.get('pair_urls'):
            if set(digest(u) for u in q['source_refs'])!=set(row['pair_urls']):missing.append(i);continue
        elif digest(q['source_url']+'\0'+q['rss_title'])!=row['identity']:missing.append(i);continue
        found[i]=q
    return {'payload':list(found.values()),'records':{i:rmap[i] for i in found},'missing':missing,'historical':True,'may_publish':False}
