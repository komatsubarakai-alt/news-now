"""Use the already scoped private state GitHub App, never store bodies in the public checkout."""
import os,json,hashlib,subprocess,base64
from pathlib import Path
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.parse import urlsplit
PIN="0f3112b9580f2ae5a9297a3f72935f6188cc7172ba9211fd0b389be9116f2d3a"
class NoRedirect(HTTPRedirectHandler):
 def redirect_request(self,*a,**kw):return None
def scoped_repo(token,opener=None):
 if not token:raise RuntimeError('private_state_auth_missing')
 request=Request('https://api.github.com/installation/repositories?per_page=2',headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json'})
 with (opener or build_opener(NoRedirect)).open(request,timeout=15) as f:
  if f.status!=200:raise RuntimeError('private_state_scope_unverified')
  data=json.loads(f.read(65537))
 repos=data.get('repositories',[])
 if data.get('total_count')!=1 or len(repos)!=1:raise RuntimeError('private_state_scope_unverified')
 repo=repos[0];name=repo.get('full_name','')
 if not repo.get('private') or hashlib.sha256(name.encode()).hexdigest()!=PIN:raise RuntimeError('private_state_scope_unverified')
 if not name.startswith('komatsubarakai-alt/') or not repo.get('default_branch'):raise RuntimeError('private_state_scope_unverified')
 return name,repo['default_branch']
def git(args,*,cwd=None,token=None):
 env=os.environ.copy()
 # No token in argument list, configuration files or output.
 if token:
  env.update(GIT_CONFIG_COUNT='1',GIT_CONFIG_KEY_0='http.https://github.com/.extraheader',GIT_CONFIG_VALUE_0='AUTHORIZATION: basic '+base64.b64encode(('x-access-token:'+token).encode()).decode(),GIT_TERMINAL_PROMPT='0')
 result=subprocess.run(['git',*args],cwd=cwd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120,check=False)
 if result.returncode:raise RuntimeError('private_state_git_failed')
 return result.stdout.decode().strip()
def checkout(directory,token):
 name,branch=scoped_repo(token)
 dst=Path(directory)
 if dst.exists():raise RuntimeError('private_state_directory_exists')
 git(['clone','--depth','1','--no-tags','--branch',branch,'https://github.com/'+name+'.git',str(dst)],token=token)
 git(['config','user.name','news-now state writer'],cwd=dst)
 git(['config','user.email','41898282+github-actions[bot]@users.noreply.github.com'],cwd=dst)
 return dst,branch
def commit(directory,branch,token):
 git(['add','--','newsnow-v4'],cwd=directory)
 if not git(['status','--short','--','newsnow-v4'],cwd=directory):return git(['rev-parse','HEAD'],cwd=directory)
 git(['commit','-m','Persist NewsNow verified private intake'],cwd=directory)
 head=git(['rev-parse','HEAD'],cwd=directory)
 git(['push','origin','HEAD:refs/heads/'+branch],cwd=directory,token=token)
 seen=git(['ls-remote','origin','refs/heads/'+branch],cwd=directory,token=token)
 if seen.split()[0]!=head:raise RuntimeError('private_state_readback_mismatch')
 return head
