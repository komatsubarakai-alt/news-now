"""Personal-use, non-publishing intake adapters. Fetch is injected and
permission/robots-gated. No API calls, no publish operations.
"""
from urllib.parse import urlsplit,urljoin,urlunsplit,urldefrag
from datetime import datetime,timezone,timedelta
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree as ET
from collections import defaultdict
from pathlib import Path
import re,json,unicodedata,hashlib,io
from lxml import html
from pypdf import PdfReader
from source_first import time_of,headline
from body_details import body_from,jma_details
from yahoo_official_feed import listing
from official_public_feeds import public_listing
from jma_edition import compact_xml,pair_identity

REGISTRY={
 'jma_extra':('気象庁','https://www.data.jma.go.jp/developer/xml/feed/extra_l.xml'),
 'jma_eqvol':('気象庁','https://www.data.jma.go.jp/developer/xml/feed/eqvol_l.xml'),
 'fdma_disaster':('消防庁','https://www.fdma.go.jp/disaster/info/index.xml'),
 'fdma_press':('消防庁','https://www.fdma.go.jp/pressrelease/houdou/index.xml'),
 'npa':('警察庁','https://www.npa.go.jp/newlyarrived/rss20.xml'),
 'kaiho':('海上保安庁','https://www6.kaiho.mlit.go.jp/rss.xml'),
 'egov_list':('e-Gov','https://public-comment.e-gov.go.jp/rss/pcm_list.xml'),
 'egov_result':('e-Gov','https://public-comment.e-gov.go.jp/rss/pcm_result.xml'),
 'mlit_press':('国土交通省','https://www.mlit.go.jp/pressrelease.rdf'),
 'mlit_disaster':('国土交通省','https://www.mlit.go.jp/saigai.rdf'),
 'maff':('農林水産省','https://www.maff.go.jp/rss.xml'),
 'prtimes':('PR TIMES','https://prtimes.com/index.rdf'),
 'atpress':('＠Press','https://www.atpress.ne.jp/rss/index.rdf'),
 'sapporo_city':('札幌市','https://www.city.sapporo.jp/new/shinchaku.xml'),
 'ebetsu_city':('江別市','https://www.city.ebetsu.hokkaido.jp/rss/10/list1.xml'),
 'chitose_city':('千歳市','https://www.city.chitose.lg.jp/news.rss'),
 'stv':('STVニュース北海道','https://news.yahoo.co.jp/rss/media/stv/all.xml'),
 'hbcv':('HBCニュース北海道','https://news.yahoo.co.jp/rss/media/hbcv/all.xml'),
 'jrwest':('JR西日本','https://www.westjr.co.jp/press/article/index.xml'),
 'docomo_network':('NTTドコモ','https://www.docomo.ne.jp/info/rss/network.rdf'),
 'docomo_press':('NTTドコモ','https://www.docomo.ne.jp/info/rss/news_release.rdf'),
 'kddi_important':('KDDI','https://news.kddi.com/important/news/rss/kddi_important_ex.xml'),
}
# Explicitly no new automated Google GET. No public feeds are generated.
PERSONAL_GOOGLE={'mode':'personal_reader_only','automatic_collection':False,'may_publish':False}
def norm(x):return re.sub(r'\s+','',unicodedata.normalize('NFKC',x or '').replace('〜','~').replace('～','~'))
def local(t):return t.split('}')[-1]
def txt(n):return ' '.join(' '.join(n.itertext()).split())
def dt(s):return time_of((s or '').replace(' JST',' +0900'))
def field(n,k):
 return next(((c.text or '').strip() for c in n if local(c.tag) in k and c.text and c.text.strip()),'')
def title_match(t,vals):
 k=norm(t);return bool(k) and any(k in norm(v) for v in vals if v)
def canonical_url(k,href):
 p=urlsplit(urljoin(REGISTRY[k][1],href));host=p.hostname
 allowed={urlsplit(REGISTRY[k][1]).hostname}
 if k=='prtimes':allowed.add('prtimes.jp')
 if k=='kddi_important':allowed.add('disaster.kddi.com') # official link from feed
 if host not in allowed or p.scheme not in ('http','https') or p.username or p.password or p.port:return None
 if host=='prtimes.jp' and k=='prtimes':host='prtimes.com'
 return urlunsplit(('https',host,p.path,p.query if k not in ('stv','hbcv') else '',p.fragment))
def parse_feed(k,raw):
 if k not in REGISTRY or len(raw)>8_000_000 or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():raise ValueError('invalid feed')
 if k in ('stv','hbcv'):
  return [r|{'feed':k} for r in listing(raw,REGISTRY[k][1])]
 if re.search(br'encoding=["\']shift[_-]jis["\']',raw[:100],re.I):
  raw=re.sub(r'encoding=["\']shift[_-]jis["\']','encoding="UTF-8"',raw.decode('shift_jis'),count=1,flags=re.I).encode()
 root=ET.fromstring(raw)
 if local(root.tag) not in ('rss','RDF','feed'):raise ValueError('not a feed')
 rows=[]
 for n in root.iter():
  if local(n.tag) not in ('item','entry'):continue
  title=field(n,{'title'})
  link=next((x.get('href','') or (x.text or '').strip() for x in n if local(x.tag)=='link' and x.get('rel','alternate')=='alternate'),'')
  url=canonical_url(k,link)
  when=field(n,{'published','pubDate','date','updated'})
  if not title or not url or not when:continue
  rows.append({'feed':k,'publisher':REGISTRY[k][0],'title':title,'url':url,'date':when,
               'summary':field(n,{'description','summary','content'})})
 return rows
def _dom(b,ctype):
 m=re.search(r'charset\s*=\s*([A-Za-z0-9_-]+)',ctype,re.I)
 return html.fromstring(b,parser=html.HTMLParser(encoding=m.group(1) if m else None,no_network=True,recover=True))
def _links(d,base):
 return [(urljoin(base,a.get('href','')),txt(a)) for a in d.xpath('//a[@href]') if a.get('href')]
def _clean_dom(dom):
 for n in dom.xpath('//script|//style|//noscript|//nav|//footer|//header|//aside|//form|//*[@aria-hidden="true"]'):
  if n.getparent() is not None:n.drop_tree()
def _get(url,fetch):
 # The provider's allowlist and robots are enforced by the fetch implementation.
 target=urldefrag(url).url
 r=fetch(target)
 if not r or not r.get('permitted') or r.get('status')!=200 or not r.get('data'):
  http=(r or {}).get('status') or getattr(fetch,'failure_status',{}).get(target)
  if http in (404,410):raise ValueError('source_link_gone_http_'+str(http))
  raise ValueError('body_not_received')
 if not r.get('url') or urlsplit(r['url']).scheme!='https':raise ValueError('invalid_observed_url')
 return r
def _pdf(b):
 if not b.startswith(b'%PDF-'):raise ValueError('not_pdf')
 r=PdfReader(io.BytesIO(b),strict=False)
 if r.is_encrypted or len(r.pages)>60:raise ValueError('pdf_unsupported')
 pages=[(p.extract_text() or '').strip() for p in r.pages]
 if not pages or any(not p for p in pages):raise ValueError('pdf_page_text_missing')
 return '\n'.join(pages)
def fdma_pdf_link(row,html_bytes,ctype='text/html'):
 """Exact anchor if available; otherwise exact RSS title with date prefix.
 Require one same-agency PDF, and retain RSS date and PDF link separately.
 """
 base=urldefrag(row['url']).url;d=_dom(html_bytes,ctype)
 day=dt(row['date'])
 if not day:raise ValueError('rss_date_invalid')
 prefixes=[norm(f'令和{day.year-2018}年{day.month}月{day.day}日'),norm(f'{day.year}年{day.month}月{day.day}日')]
 target=norm(row['title']);options=set()
 for href,label in _links(d,base):
  x=norm(label)
  if x!=target and not any(x==pr+target for pr in prefixes):continue
  u=canonical_url(row['feed'],href)
  if u and urlsplit(u).path.lower().endswith('.pdf'):options.add(u)
 if len(options)!=1:raise ValueError('fdma_pdf_not_unique')
 return options.pop()
def mlit_pdf_link(row,html_bytes,ctype='text/html'):
 """Resolve one exact current report; preserve the as-of timestamp, not a
 fabricated publication time, when the RSS timestamp is malformed.
 """
 d=_dom(html_bytes,ctype);base=row['url'];title=norm(row['title']);options={}
 for href,label in _links(d,base):
  if not norm(label).startswith(title):continue
  u=canonical_url(row['feed'],href)
  if not u or not urlsplit(u).path.lower().endswith('.pdf'):continue
  m=re.search(r'(\d{4})年\s*(\d{1,2})月\s*(\d{1,2})日\s*(\d{1,2})(?:時\s*|:\s*)(\d{1,2})(?:分)?\s*(?:現在|時点)',unicodedata.normalize('NFKC',label))
  if not m:continue
  t=datetime(*map(int,m.groups()),tzinfo=timezone(timedelta(hours=9)))
  options[u]=t
 if len(options)!=1:raise ValueError('mlit_report_not_unique')
 u,t=next(iter(options.items()))
 day=re.match(r'^(\d{4}-\d\d-\d\d)',row['date'])
 if not day or day.group(1)!=t.date().isoformat():raise ValueError('mlit_report_day_mismatch')
 return u,t
def _authors(dom):
 found=[]
 def visit(o):
  if isinstance(o,list):
   for n in o:visit(n)
  elif isinstance(o,dict):
   if '@graph' in o:visit(o['@graph'])
   if any(s in str(o.get('@type')) for s in ('NewsArticle','Article','BlogPosting')):
    authors=o.get('author')
    for a in authors if isinstance(authors,list) else [authors]:
     if isinstance(a,dict) and a.get('name'):found.append(a['name'].strip())
 for n in dom.xpath("//script[@type='application/ld+json']"):
  try:visit(json.loads(n.text or ''))
  except Exception:pass
 return sorted(set(found))
_XPATHS=["//main","//article","//*[@role='main']","//*[@id='main' or @id='contents' or @id='content' or @id='main_content' or @id='mainContents' or @id='main-contents' or @id='mol_contents' or @id='mainContentsArea' or @id='mainArea']","//*[@itemprop='articleBody']","//*[contains(concat(' ',normalize-space(@class),' '),' news_area ')]","//*[contains(concat(' ',normalize-space(@class),' '),' article-body ') or contains(concat(' ',normalize-space(@class),' '),' article_body ') or contains(concat(' ',normalize-space(@class),' '),' main-content ') or contains(concat(' ',normalize-space(@class),' '),' main-contents ')]"]
def _fdma_title_date_match(row,full):
 # Exact heading (except separately displayed publication date) AND date.
 m=re.fullmatch(r'(.+)[（(]令和([0-9０-９]+)年([0-9０-９]+)月([0-9０-９]+)日[）)]',row['title'].strip())
 if not m:return False
 year,month,day=map(lambda v:int(unicodedata.normalize('NFKC',v)),m.groups()[1:])
 try:date=datetime(year+2018,month,day).date()
 except ValueError:return False
 t=dt(row['date'])
 if not t or t.astimezone(timezone(timedelta(hours=9))).date()!=date:return False
 text=norm(full)
 if norm(m.group(1)) not in text:return False
 return bool(re.search(r'(?:令和'+str(year)+r'年|'+str(date.year)+r'年)0?'+str(month)+r'月0?'+str(day)+r'日',text[:500]))

def _docomo_title_match(row,full):
 # Only relax paired *subtitle separators*; require both full segments in the
 # title block and the separately printed publication date/issuer.
 t=dt(row['date'])
 if not t:return False
 title=norm(re.sub(r'^（トピックス）','',row['title']))
 m=re.fullmatch(r'(.+?)[-~]([^-~]+)[-~]',title)
 if not m:return False
 top=norm(full[:800])
 a,b=map(norm,m.groups())
 if not re.search(re.escape(a)+r'[-~]'+re.escape(b)+r'[-~]',top):return False
 d=t.astimezone(timezone(timedelta(hours=9))).date()
 return ('NTTドコモ' in top and bool(re.search(str(d.year)+r'年0?'+str(d.month)+r'月0?'+str(d.day)+r'日',top[:150])))

def _sapporo_notice_section(row,obs,fetch):
 # A notice may identify an actual section rather than the overall page.
 # Preserve the exact canonical page, explicit notice anchor, relevant section
 # and only linked first-party detail documents; never match unrelated headings.
 page=row['url'];d=_dom(obs['data'],obs.get('content_type',obs['media_type']))
 declared=d.xpath('//link[@rel="canonical"]/@href|//meta[@property="og:url"]/@content')
 if obs['url']!=page or set(declared)!={page}:raise ValueError('official_page_identity_unverified')
 content=d.xpath('//*[@id="tmp_contents"]')
 if len(content)!=1:raise ValueError('official_page_identity_unverified')
 root=content[0];title=norm(row['title'])
 if not title.endswith('について'):raise ValueError('official_page_identity_unverified')
 subject=title[:-len('について')]
 links=[]
 for a in root.xpath('.//a[@href]'):
  href=urljoin(page,a.get('href'));u=urldefrag(href)
  if u.url==page and u.fragment and norm(txt(a))==subject+'を掲載しました':links.append(u.fragment)
 if len(set(links))!=1:raise ValueError('official_page_identity_unverified')
 anchor=links[0];targets=[a for a in root.xpath('.//*[@id or @name]') if a.get('id')==anchor or a.get('name')==anchor]
 if len(targets)!=1:raise ValueError('official_section_not_unique')
 h=targets[0] if targets[0].tag in ('h2','h3') else targets[0].getparent()
 if h.tag not in ('h2','h3'):raise ValueError('official_section_not_unique')
 # Exact notice title + explicit same-document jump proves the link; ensure
 # the heading is a nonempty part of the notice subject (year/parenthetical
 # descriptors may be added to the notice).
 heading=norm(txt(h)).removesuffix('について')
 if len(heading)<5 or heading not in subject:raise ValueError('official_section_title_mismatch')
 parts=[txt(h)];detail_links=[]
 level=int(h.tag[1])
 for n in h.itersiblings():
  if n.tag in ('h1','h2','h3','h4','h5','h6') and int(n.tag[1])<=level:break
  parts.append(txt(n))
  for a in n.xpath('.//a[@href]'):
   u=canonical_url('sapporo_city',a.get('href')); label=txt(a)
   if u and u!=page and not urlsplit(u).fragment and urlsplit(u).path.endswith('.html') and label:
    detail_links.append((u,label))
 if not detail_links or len(detail_links)>8 or len(set(u for u,_ in detail_links))!=len(detail_links):raise ValueError('official_section_links_unverified')
 refs=[page,page+'#'+anchor]
 for u,label in detail_links:
  detail=_get(u,fetch)
  if detail['url']!=u:raise ValueError('official_link_mismatch')
  x=_dom(detail['data'],detail.get('content_type',detail['media_type']))
  declared=x.xpath('//link[@rel="canonical"]/@href|//meta[@property="og:url"]/@content')
  if not declared or set(declared)!={u}:raise ValueError('official_link_mismatch')
  section=x.xpath('//*[@id="tmp_contents"]')
  if len(section)!=1:raise ValueError('official_detail_not_unique')
  headers=[norm(txt(z)) for z in section[0].xpath('.//h1')]
  label_core=re.sub(r'\([^()]+\)','',norm(label))
  header_core=re.sub(r'^令和\d+年度','',headers[0]).removesuffix('について') if len(headers)==1 else ''
  if not label_core or label_core!=header_core:raise ValueError('official_detail_title_mismatch')
  _clean_dom(section[0]);body=txt(section[0])
  if len(body)<len(norm(label))+40:raise ValueError('official_detail_body_missing')
  parts.extend([u,body]);refs.append(u)
 return '\n'.join(parts),refs

def _kddi_body(row,obs,dom):
 host=urlsplit(obs['url']).hostname
 if host not in ('news.kddi.com','disaster.kddi.com'):return None
 url=obs['url']
 if set(dom.xpath('//link[@rel="canonical"]/@href|//meta[@property="og:url"]/@content'))!={url}:return None
 # News layout can have an abbreviated title in h1, an exact official title
 # in <title>. Disaster layout puts the full h1 outside the content block.
 heads=[norm(txt(n)) for n in dom.xpath('//title|//h1')]
 title=norm(row['title'])
 if not any(x==title or x==title+'|KDDI株式会社' for x in heads):return None
 xpath='//*[@id="contents" and contains(concat(" ",normalize-space(@class)," ")," container ")]' if host=='disaster.kddi.com' else '//*[@id="primaryArea"]//*[contains(concat(" ",normalize-space(@class)," ")," importantDetail ")]//*[contains(concat(" ",normalize-space(@class)," ")," textSection ")]'
 nodes=dom.xpath(xpath)
 if len(nodes)!=1:return None
 n=nodes[0];_clean_dom(n)
 full=txt(n)
 return full if len(full)>40 else None

def verified_detail(row,fetch):
 """Return normalized record/full detail only after exact source and body match.
 A failed adapter returns a reason at the caller; never substitute RSS summary.
 """
 k=row['feed'];row=dict(row)
 if k not in REGISTRY or canonical_url(k,row['url'])!=row['url']:raise ValueError('unregistered_source_url')
 obs=_get(row['url'],fetch);source_url=row['url'];observed=obs['url'];canonical=canonical_url(k,observed)
 if not canonical or (canonical!=urldefrag(source_url).url and k!='atpress'):raise ValueError('observed_source_mismatch')
 b=obs['data'];typ=obs.get('content_type',obs['media_type']);t=dt(row['date']);refs=[source_url]
 if k.startswith('jma_'):
  full=jma_details(b,dt(obs['observed_at']))
  if not full:raise ValueError('invalid_jma')
  if not t:raise ValueError('date_invalid')
 elif k in ('stv','hbcv','sapporo_city','ebetsu_city','chitose_city'):
  a={'title':row['title'],'url':source_url,'published':row['date'],'rss_source':{'name':row['publisher'],'url':'https://news.yahoo.co.jp/' if k in ('stv','hbcv') else REGISTRY[k][1]}}
  base={'publisher':row['publisher'],'published':row['date'],'source_url':source_url}
  rec,full,reason=body_from(a,base,obs|{'media_type':obs['media_type'].split(';')[0].strip()},k if k.endswith('_city') else None)
  if reason!='body_verified' or not full:
   if k=='sapporo_city' and reason=='official_page_identity_unverified':full,refs=_sapporo_notice_section(row,obs,fetch)
   else:raise ValueError(reason)
  # The city observation index repeats identical table cells in distinct
  # rows. The generic body adapter de-duplicates those cells, losing row
  # association. Preserve every actual observation table row for this
  # single, manually reviewed historical page (not a general crawler).
  if k=='sapporo_city' and source_url=='https://www.city.sapporo.jp/s075/50114.html':
   dom=_dom(b,typ)
   tables=[]
   for table in dom.xpath('//table'):
    rows=[[txt(c) for c in tr.xpath('./th|./td')] for tr in table.xpath('.//tr')]
    if rows and rows[0]==['No.','日時','場所','地図','内容'] and any(len(r)==5 and '無意根山登山口第2ゲート' in r[2] for r in rows):tables.append(rows)
   dates=[txt(n) for n in dom.xpath('//*[contains(text(),"更新日")]')]
   if len(tables)!=1 or not t or f'更新日：{t.astimezone(timezone(timedelta(hours=9))).year}年{t.astimezone(timezone(timedelta(hours=9))).month}月{t.astimezone(timezone(timedelta(hours=9))).day}日' not in dates:
    raise ValueError('sapporo_observation_table_identity_unverified')
   full+='\n'+'\n'.join(' | '.join(r) for r in tables[0])
 elif k in ('fdma_disaster','fdma_press','mlit_disaster'):
  if k.startswith('fdma_'):
   doc=fdma_pdf_link(row,b,typ)
   if not t:raise ValueError('date_invalid')
  else:
   doc,asof=mlit_pdf_link(row,b,typ)
   row['report_as_of']=asof.isoformat();row['publication_date']=asof.date().isoformat()
   if not t:
    t=asof;row['date_kind']='report_as_of_not_publication'
  pdf=_get(doc,fetch)
  if pdf['url']!=doc:raise ValueError('pdf_url_mismatch')
  full=_pdf(pdf['data'])
  if not title_match(row['title'],[full]) and not (k=='fdma_press' and _fdma_title_date_match(row,full)):raise ValueError('pdf_title_mismatch')
  if k=='mlit_disaster':
   # Exact report timestamp must also be present in the actual PDF, not only the link.
   compact=norm(full)
   stamp=f'令和{asof.year-2018}年{asof.month}月{asof.day}日{asof.hour:02d}:{asof.minute:02d}現在'
   variants=(norm(stamp),norm(f'{asof.year}年{asof.month}月{asof.day}日{asof.hour:02d}:{asof.minute:02d}現在'))
   if not any(v in compact for v in variants):raise ValueError('pdf_report_time_mismatch')
  refs.append(doc)
 elif b.startswith(b'%PDF-'):
  full=_pdf(b)
  if not title_match(re.sub(r'^（トピックス）','',row['title']),[full]) and not (k=='docomo_press' and _docomo_title_match(row,full)):raise ValueError('pdf_title_mismatch')
 else:
  if 'html' not in typ.lower():raise ValueError('body_format_not_supported')
  d=_dom(b,typ);head=[txt(n) for n in d.xpath('//title|//h1|//h2')]+d.xpath('//meta[@property="og:title"]/@content')
  if not title_match(row['title'],head):raise ValueError('title_mismatch')
  can=d.xpath('//link[@rel="canonical"]/@href')
  if any(urlsplit(urljoin(observed,v)).path!=urlsplit(observed).path or urlsplit(urljoin(observed,v)).hostname!=urlsplit(observed).hostname for v in can):raise ValueError('canonical_mismatch')
  if k in ('prtimes','atpress'):
   authors=_authors(d)
   if len(authors)!=1:raise ValueError('issuer_not_verified')
   row['issuer']=authors[0];row['publisher']=authors[0]
  specific=_kddi_body(row,obs,d) if k=='kddi_important' else None
  _clean_dom(d);parts=[]
  for xp in _XPATHS:
   for n in d.xpath(xp):
    content=txt(n)
    if (title_match(row['title'],[content]) or xp=="//*[@itemprop='articleBody']") and len(content)>len(norm(row['title']))+20:parts.append(content)
  if not parts and not specific:raise ValueError('body_marker_missing')
  full=min(parts,key=len) if parts else specific
  if observed!=urldefrag(source_url).url:refs.append(observed)
 if not t:raise ValueError('date_invalid')
 if not full or len(full)<40 or full==row.get('summary'):raise ValueError('full_body_not_verified')
 row['date']=t.isoformat();row['source_refs']=list(dict.fromkeys(refs));row['date_kind']=row.get('date_kind','published_or_feed_timestamp')
 return row,full
