"""Encrypted handoff from independently permitted direct e-Gov collector.
Public branch stores ciphertext alone. Private key never leaves private state.
No e-Gov requests originate from the runner."""
import subprocess,json,base64,hashlib,tempfile,os
from pathlib import Path
from state_repo import git
from private_snapshot import read_snapshot
def openssl(args,data=None):
 p=subprocess.run(['openssl',*args],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False,timeout=30)
 if p.returncode:raise RuntimeError('ingress_cryptography_failed')
 return p.stdout
def ensure_key(state):
 d=Path(state)/'ingress_keys';d.mkdir(mode=0o700,parents=True,exist_ok=True);cert=d/'egov-public.crt';key=d/'egov-private.pem'
 if cert.exists()!=key.exists():raise RuntimeError('incomplete_ingress_key')
 if not cert.exists():
  openssl(['req','-x509','-newkey','rsa:3072','-nodes','-days','1825','-subj','/CN=NewsNow-eGov-Ingress','-keyout',str(key),'-out',str(cert)])
  os.chmod(key,0o600)
 if openssl(['x509','-in',str(cert),'-pubkey','-noout'])!=openssl(['pkey','-in',str(key),'-pubout']):raise RuntimeError('ingress_key_mismatch')
 return cert,key
def encrypt_snapshot(snapshot,cert):
 snapshot=Path(snapshot);data=read_snapshot(snapshot)
 if any(q['feed'] not in ('egov_list','egov_result') for q in data['payload']):raise ValueError('egov_ingress_source_scope')
 raw=snapshot.read_bytes()
 ciphertext=openssl(['cms','-encrypt','-binary','-aes-256-gcm','-outform','DER',str(cert)],raw)
 return {'version':1,'snapshot_sha256':hashlib.sha256(raw).hexdigest(),'ciphertext':base64.b64encode(ciphertext).decode()}
def decrypt_snapshot(record,cert,key,dest):
 if set(record)!={'version','snapshot_sha256','ciphertext'} or record['version']!=1:raise ValueError('ingress_schema')
 raw=openssl(['cms','-decrypt','-binary','-inform','DER','-recip',str(cert),'-inkey',str(key)],base64.b64decode(record['ciphertext'],validate=True))
 h=hashlib.sha256(raw).hexdigest()
 if h!=record['snapshot_sha256']:raise ValueError('ingress_digest')
 data=json.loads(raw)
 if data.get('may_publish') is not False or data.get('summary',{}).get('published')!=0 or any(q['feed'] not in ('egov_list','egov_result') for q in data['payload']):raise ValueError('ingress_scope')
 path=Path(dest)/(h+'.json');path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 if not path.exists():
  with path.open('xb') as f:f.write(raw)
 if read_snapshot(path)!=data:raise ValueError('ingress_readback')
 return path
def import_branch(state,cert,key):
 # Only read ciphertext from a separate branch; no checkout of arbitrary code.
 # Branch is created by the owner-authorized integration, not supplied by feed.
 try:git(['fetch','--no-tags','origin','refs/heads/newsnow-egov-ingress:refs/remotes/origin/newsnow-egov-ingress'])
 except RuntimeError:return {'status':'ingress_branch_unavailable','imported':0}
 paths=git(['ls-tree','-r','--name-only','refs/remotes/origin/newsnow-egov-ingress','--','egov-ingress']).splitlines()
 imported=0
 for path in paths:
  if not path.startswith('egov-ingress/') or not path.endswith('.json') or '/' in path[len('egov-ingress/'):]:raise ValueError('ingress_path')
  h=Path(path).stem
  if len(h)!=64 or any(c not in '0123456789abcdef' for c in h):raise ValueError('ingress_digest_name')
  dest=Path(state)/'egov_inbox'
  if (dest/(h+'.json')).exists():continue
  record=json.loads(git(['show','refs/remotes/origin/newsnow-egov-ingress:'+path]))
  if record.get('snapshot_sha256')!=h:raise ValueError('ingress_digest_name')
  decrypt_snapshot(record,cert,key,dest);imported+=1
 return {'status':'ok','imported':imported}
if __name__=='__main__':
 # Direct collector calls this on the verified local snapshot. No key required.
 import argparse
 a=argparse.ArgumentParser();a.add_argument('snapshot',type=Path);a.add_argument('certificate',type=Path);a.add_argument('output_dir',type=Path);args=a.parse_args()
 payload=encrypt_snapshot(args.snapshot,args.certificate);args.output_dir.mkdir(parents=True,exist_ok=True)
 p=args.output_dir/(payload['snapshot_sha256']+'.json')
 if not p.exists():
  with p.open('x') as f:json.dump(payload,f,separators=(',',':'))
 print(payload['snapshot_sha256'])
