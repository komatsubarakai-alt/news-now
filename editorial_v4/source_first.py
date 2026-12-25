"""Non-publishing source gate: the verified article can be its own evidence."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
import json
import re
import unicodedata
from urllib.parse import urlsplit

JST=timezone(timedelta(hours=9))
YAHOO='news.yahoo.co.jp'
ARTICLE_PATHS={
 YAHOO: r'/articles/[0-9a-f]{40}/?',
 'www.htb.co.jp':r'/news/archives_\d+\.html',
 'www.stv.jp':r'/news/stvnews/kiji/st[a-f\d]+\.html',
 'newsdig.tbs.co.jp':r'/articles/(?:hbc|-)/\d+',
 'www.uhb.jp':r'/news/single\.html',
}
CATEGORIES={'事件・事故','災害','政策・制度','企業・組織','地域・インフラ'}
GENERIC_CREDITS={'yahoo','yahoo!','yahoo!ニュース','yahoo! japan','ly corporation','lineヤフー','lineヤフー株式会社'}

def clean(s):
 return ' '.join(unicodedata.normalize('NFKC',unescape(s)).split()) if isinstance(s,str) else ''

def headline(s):
 return re.sub(r'\s+-\s+Yahoo!ニュース$', '', clean(s), flags=re.I)

def time_of(s):
 if not isinstance(s,str):return None
 try:
  try:d=datetime.fromisoformat(s.replace('Z','+00:00'))
  except ValueError:d=parsedate_to_datetime(s)
  return d.astimezone(JST) if d.tzinfo is not None else None
 except (ValueError,TypeError,OverflowError,AttributeError):
  return None

def checked_url(url):
 if not isinstance(url,str) or re.search(r'[\s\\\x00-\x1f]',url):return None
 try:
  p=urlsplit(url)
  path=ARTICLE_PATHS.get(p.hostname)
  if not path or p.scheme!='https' or p.username or p.password or p.port or p.fragment or not re.fullmatch(path,p.path):return None
  if p.hostname=='www.uhb.jp':
   if not re.fullmatch(r'id=\d+',p.query):return None
  elif p.query and not(p.hostname=='newsdig.tbs.co.jp' and p.query=='display=1'):return None
  return p
 except ValueError:return None

def same_url(a,b):
 x,y=checked_url(a),checked_url(b)
 return bool(x and y and (x.hostname,x.path.rstrip('/'),x.query)==(y.hostname,y.path.rstrip('/'),y.query))

def revision(a):
 return sha256(json.dumps([a.get(k) for k in ('url','title','published','updated','updated_at','rss_source','description','content')],ensure_ascii=False,sort_keys=True).encode()).hexdigest()

@dataclass(frozen=True)
class ObservedPage:
 """From the exact permitted fetched page, not an RSS snippet or AI output."""
 intake_revision:str
 url:str
 headline:str
 published:str
 credit:str
 readable_excerpt:str
 # A page adapter must set this only after a successful article fetch, never from a search snippet.
 observed_at:str
 support_scope:str="article_excerpt"

class Metadata(HTMLParser):
 def __init__(self): super().__init__();self.buf=None;self.rows=[]
 def handle_starttag(self,tag,attrs):
  if tag=='script' and dict(attrs).get('type')=='application/ld+json':self.buf=[]
 def handle_data(self,s):
  if self.buf is not None:self.buf.append(s)
 def handle_endtag(self,tag):
  if tag!='script' or self.buf is None:return
  try:self.rows.append(json.loads(''.join(self.buf)))
  except (ValueError,RecursionError):pass
  self.buf=None

def article_nodes(value,depth=0):
 if depth>5:return
 if isinstance(value,list):
  for v in value:yield from article_nodes(v,depth+1)
 elif isinstance(value,dict):
  typ=value.get('@type',[])
  if isinstance(typ,str):typ=[typ]
  if isinstance(typ,list) and any(t in ('NewsArticle','ReportageNewsArticle') for t in typ):yield value
  yield from article_nodes(value.get('@graph'),depth+1)

def parse_observed_page(a,url,html,observed_at):
 """Exactly URL-bound NewsArticle node; no credit from a title suffix or site masthead."""
 if not checked_url(url) or not time_of(observed_at):return None
 p=Metadata();p.feed(html)
 nodes=[]
 for n in article_nodes(p.rows):
  main=n.get('mainEntityOfPage')
  if isinstance(main,dict):main=main.get('@id')
  if same_url(main or n.get('url'),url):nodes.append(n)
 if len(nodes)!=1:return None
 n=nodes[0]
 # For syndicated pages, publisher can be the portal itself. Require a named
 # reporting organization in the article schema rather than inventing a credit.
 roles=('sourceOrganization','provider','author') if urlsplit(url).hostname==YAHOO else ('sourceOrganization','publisher','author')
 credits=[]
 for role in roles:
  v=n.get(role,[])
  for org in v if isinstance(v,list) else [v]:
   if isinstance(org,dict) and org.get('@type') in ('Organization','NewsMediaOrganization'):
    name=clean(org.get('name'))
    if name and name.casefold() not in GENERIC_CREDITS:credits.append(name)
 if len(set(credits))!=1:return None
 body=n.get('articleBody')
 scope='article_excerpt'
 if not clean(body) and urlsplit(url).hostname==YAHOO:
  body=n.get('description');scope='publisher_page_description'
 return ObservedPage(revision(a),url,n.get('headline'),n.get('datePublished'),credits[0],body,observed_at,scope)

def authorize_source(a,page):
 if page is None:return None,'article_not_observed'
 t,observed,feed=time_of(page.published),time_of(page.observed_at),time_of(a.get('published'))
 if page.intake_revision!=revision(a) or not checked_url(page.url):
  return None,'article_identity_mismatch'
 if not t or not feed or not observed or t>observed or t.date()!=feed.date():
  return None,'article_date_unverified'
 intake_title=headline(a.get('title'))
 received=urlsplit(a.get('url') or '')
 if received.hostname=='news.google.com':
  src=a.get('rss_source') or {}
  # Google appends the verified source label to the relay title. The
  # publisher host must still match the source URL below.
  label=clean(src.get('name'))
  if label and intake_title.endswith(' - '+label):
   intake_title=intake_title[:-len(label)-3].rstrip()
 if urlsplit(page.url).hostname==YAHOO:
  # The feed may append the credited publisher; remove only that exact
  # credit, never arbitrary headline parentheticals.
  suffix='('+clean(page.credit)+')'
  if clean(page.credit) and intake_title.endswith(suffix):
   intake_title=intake_title[:-len(suffix)].rstrip()
 page_title=headline(page.headline)
 if urlsplit(page.url).hostname==YAHOO and clean(page.credit) and page_title.endswith(suffix):
  page_title=page_title[:-len(suffix)].rstrip()
 if not intake_title or intake_title!=page_title:
  return None,'article_headline_mismatch'
 credit=clean(page.credit)
 if not credit or credit.casefold() in GENERIC_CREDITS or len(credit)>96:
  return None,'reporting_organization_unverified'
 if page.support_scope not in ('article_excerpt','headline_only','publisher_page_description'):
  return None,'invalid_support_scope'
 excerpt=clean(page.readable_excerpt)
 if page.support_scope=='headline_only' and excerpt!=clean(page.headline):
  return None,'headline_evidence_mismatch'
 if not excerpt or re.fullmatch(r'(?:全文を読む|記事が見つかりません|ログイン|続きを読む)[。！!]?',excerpt):
  return None,'article_content_unavailable'
 p=urlsplit(page.url)
 # A direct collected page must not silently be substituted with another URL.
 if received.hostname!='news.google.com' and not same_url(a.get('url'),page.url):
  return None,'different_article_url'
 if received.hostname=='news.google.com':
  rss=(a.get('rss_source') or {}).get('url','')
  if urlsplit(rss).hostname!=p.hostname:return None,'unexpected_delivery_host'
 return {'revision':page.intake_revision,'source_url':page.url,'publisher':credit,
  'delivery':'Yahoo!ニュース' if p.hostname==YAHOO else 'publisher',
  'headline':page_title,'published':t.isoformat(),'observed_at':observed.isoformat(),
  'evidence_kind':'attributed_article','support_scope':page.support_scope,'excerpt':excerpt[:400]},'evidence_ready'

def route_one(a,read_collected,lookup_fallback,judge):
 """New / continuation / related can only be proposed after a source is known."""
 receipt,reason=authorize_source(a,read_collected(a))
 if not receipt:receipt,reason=authorize_source(a,lookup_fallback(a,reason))
 if not receipt:return {'status':'source_hold','reason':reason}
 answer=judge(receipt)
 if not isinstance(answer,dict) or answer.get('route') not in ('new','update','related','exclude','review') or (
   answer.get('route') in ('new','update','related') and answer.get('category') not in CATEGORIES):
  return {'status':'classification_hold','source':receipt['source_url']}
 return {'status':'classification_proposed','route':answer['route'],'source':receipt['source_url']}
