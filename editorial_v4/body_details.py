"""Fetch and cache an exact edition's body before editorial screening."""
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET
from dataclasses import replace
import json, re

from evidence_bridge import digest, encode
from official_public_feeds import PUBLIC, article_url
from source_first import authorize_source, checked_url, clean, headline, parse_observed_page, revision, time_of
from approved_fetch import relay
SCHEMA = """CREATE TABLE IF NOT EXISTS edition_bodies(
    rev TEXT PRIMARY KEY, status TEXT NOT NULL, receipt TEXT, full_text TEXT);
"""
XML_NS = '{http://xml.kishou.go.jp/jmaxml1/}'
HEAD_NS = '{http://xml.kishou.go.jp/jmaxml1/informationBasis1/}'

class Page(HTMLParser):
    """Only a named content section; do not confuse navigation or a teaser with body."""
    void = set('area base br col embed hr img input link meta param source track wbr'.split())
    omit = set('script style iframe nav header footer aside noscript form'.split())
    def __init__(self, *, article_body_only=False, yahoo_body=False):
        super().__init__(convert_charrefs=True)
        self.article_body_only=article_body_only
        self.yahoo_body=yahoo_body
        self.yahoo_article_depths=set()
        self.stack=[]; self.titles=[]; self.units=[]; self.urls=[]
    def handle_starttag(self, tag, raw):
        a=dict(raw)
        if tag=='link' and a.get('rel')=='canonical' and a.get('href'):
            self.urls.append(a['href'])
        if tag=='meta' and a.get('property')=='og:url' and a.get('content'):
            self.urls.append(a['content'])
        if tag in self.void:
            if tag=='br':self.handle_data('\n')
            return
        active = (tag in ('main','article') or a.get('role')=='main' or a.get('id') in ('main','mol_contents','page-content','content'))
        if self.article_body_only:
            active='articleBody' in a.get('itemprop','').split()
            if self.yahoo_body and tag=='article' and a.get('id')=='uamods':
                self.yahoo_article_depths.add(len(self.stack))
            if self.yahoo_body and self.yahoo_article_depths and 'article_body' in a.get('class','').split():
                active=True
        skip = tag in self.omit or 'hidden' in a or a.get('aria-hidden')=='true'
        self.stack.append((tag,active,skip,[]))
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag,attrs)
        if tag not in self.void:self.handle_endtag(tag)
    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]!=tag:continue
            closed=self.stack[i:]; self.stack=self.stack[:i]
            self.yahoo_article_depths={d for d in self.yahoo_article_depths if d<i}
            for t,_,_,parts in reversed(closed):
                value=clean(''.join(parts))
                if not value:continue
                if t=='h1':self.titles.append(value)
                if t in ('p','li','h2','h3','td','dd'):self.units.append(value)
            break
    def handle_data(self,text):
        if any(x[2] for x in self.stack) or not any(x[1] for x in self.stack):return
        for x in reversed(self.stack):
            if x[0] in ('h1','h2','h3','p','li','td','dd'):
                x[3].append(text);break

def jma_details(data, observed):
    if not data or len(data)>2_000_000 or b'\0' in data or any(x in data.upper() for x in (b'<!DOCTYPE',b'<!ENTITY')):
        return None
    try:
        doc=ET.fromstring(data)
    except ET.ParseError:
        return None
    head=doc.find(HEAD_NS+'Head')
    body=next((x for x in doc if x.tag in ('{http://xml.kishou.go.jp/jmaxml1/body/meteorology1/}Body','{http://xml.kishou.go.jp/jmaxml1/body/seismology1/}Body','{http://xml.kishou.go.jp/jmaxml1/body/volcanology1/}Body',XML_NS+'Body')),None)
    ctl=doc.find(XML_NS+'Control')
    if doc.tag!=XML_NS+'Report' or ctl is None or head is None or (body is None and head.find(HEAD_NS+'Headline') is None):return None
    if clean(ctl.findtext(XML_NS+'Status'))!='通常' or not clean(ctl.findtext(XML_NS+'PublishingOffice')):return None
    t=time_of(head.findtext(HEAD_NS+'ReportDateTime'))
    if not t or t>observed or not clean(head.findtext(HEAD_NS+'Title')):return None
    # Preserve element names, grouping, and original values, including cancellation.
    return ET.tostring(doc,encoding='unicode')

def jma_identity(full):
    root=ET.fromstring(full)
    h=root.find(HEAD_NS+'Head')
    c=root.find(XML_NS+'Control')
    if h is None or c is None:return None,'',None
    ident=(clean(c.findtext(XML_NS+'PublishingOffice')),clean(c.findtext(XML_NS+'Title')),
           clean(h.findtext(HEAD_NS+'EventID')))
    when=time_of(h.findtext(HEAD_NS+'ReportDateTime'))
    return digest(ident) if all(ident) else None,clean(h.findtext(HEAD_NS+'InfoType')),when

def allow_body_url(url, original, public_key):
    if public_key is not None:
        return url==original and article_url(public_key,url)
    return bool(checked_url(url) or (url==original and relay(url)))

def approved_body_reader(a,key,fetcher):
    original=a['url']; url=original
    for _ in range(3):
        if not allow_body_url(url,original,key):
            return {'reason':'publisher_path_not_supported'}
        if getattr(fetcher,'left',1)<=0:
            return {'reason':'request_budget_exhausted'}
        if relay(original) and not relay(url):
            expected=urlsplit((a.get('rss_source') or {}).get('url','')).hostname
            if urlsplit(url).hostname!=expected:
                return {'reason':'unexpected_delivery_host'}
        if not fetcher._permitted(url):
            if getattr(fetcher,'left',1)<=0:
                return {'reason':'request_budget_exhausted'}
            return {'reason':'fetch_permission_or_robots_unverified'}
        if getattr(fetcher,'left',1)<=0:
            return {'reason':'request_budget_exhausted'}
        code,h,data=fetcher._request(url,2_000_000)
        if code in (301,302,303,307,308) and h.get('Location') and relay(url):
            try:url=urljoin(url,h['Location'])
            except ValueError:return {'reason':'invalid_redirect'}
            continue
        if code!=200 or not data or len(data)>2_000_000:
            return {'reason':f'http_{code}' if code else 'network_unavailable'}
        ctype=h.get('Content-Type','').split(';',1)[0].strip().lower()
        return {'status':200,'permitted':True,'url':url,'media_type':ctype,'data':data,
                'observed_at':datetime.now(timezone.utc).isoformat()}
    return {'reason':'redirect_limit'}

def feed_details(a, provenance, base_receipt=None):
    row=provenance.get(a['url']) if base_receipt and provenance else None
    if not row or not row.get('summary'):return None
    # The existing gate also refuses a continuation on a page description.
    return base_receipt|{'excerpt':row['summary'][:1200],'support_scope':'publisher_page_description'}

def body_from(a, base, response, key):
    if not response or response.get('status')!=200 or not response.get('permitted'):
        return None,None,(response or {}).get('reason','body_not_available')
    url=response.get('url'); data=response.get('data'); observed=time_of(response.get('observed_at'))
    if not isinstance(url,str) or not isinstance(data,bytes) or not data or len(data)>2_000_000 or not observed:
        return None,None,'invalid_body_response'
    typ=response.get('media_type')
    if key and key.startswith('jma_'):
        if url!=a['url'] or typ not in ('application/xml','text/xml') or not (full:=jma_details(data,observed)):
            return None,None,'jma_document_unverified'
    elif typ!='text/html':
        return None,None,'body_format_not_supported'
    else:
        html=data.decode('utf-8',errors='replace')
        if key:
            page=Page(); page.feed(html);page.close()
            page_titles=set(map(headline,page.titles))
            intake_title=headline(a['title'])
            exact=page_titles=={intake_title}
            # Sapporo RSS includes update notices linking to the canonical
            # landing page (whose h1 is the page subject, not the notice).
            notice=False
            if key=='sapporo_city' and len(page_titles)==1 and page.urls:
                subject=next(iter(page_titles))
                notice=bool(subject and re.fullmatch(re.escape(subject)+r'(?:の[^。！？]{1,30})?を更新しました。?',intake_title))
            if url!=a['url'] or any(urljoin(url,u)!=url for u in page.urls) or not (exact or notice):
                return None,None,'official_page_identity_unverified'
            full='\n'.join(dict.fromkeys(page.units))
            if not full:return None,None,'official_page_body_unavailable'
        else:
            proof=parse_observed_page(a,url,html,response['observed_at'])
            if proof is not None and (proof.support_scope!='article_excerpt' or not clean(proof.readable_excerpt)):
                # Exact article metadata has already been located. Only a
                # separately marked articleBody element may supply its text.
                page=Page(article_body_only=True,yahoo_body=urlsplit(url).hostname=="news.yahoo.co.jp");page.feed(html);page.close()
                marked='\n'.join(dict.fromkeys(page.units))
                if marked and not any(urljoin(url,u)!=url for u in page.urls):
                    proof=replace(proof,readable_excerpt=marked,support_scope='article_excerpt')
            receipt,why=authorize_source(a,proof)
            if not receipt:return None,None,why
            if base and (time_of(receipt['published'])!=time_of(base['published']) or clean(receipt['publisher'])!=clean(base['publisher'])):
                return None,None,'page_feed_edition_or_publisher_mismatch'
            if proof.support_scope!='article_excerpt':return receipt,None,'body_unavailable_summary_verified'
            full=proof.readable_excerpt.strip()
            base=receipt
    return (base|{'excerpt':clean(full)[:1200],'support_scope':'article_excerpt',
                  'observed_at':response['observed_at']}),full,'body_verified'

class Bodies:
    def __init__(self, bridge, reader):
        self.bridge=bridge;self.reader=reader
        with bridge.db() as c:c.executescript(SCHEMA)
    def get(self,a,provenance,base):
        row=provenance.get(a['url'],{}) if base and provenance else {}
        key=next((k for k,v in PUBLIC.items() if v[0]==row.get('feed_url')),None)
        ident=digest([revision(a),'body-v1',key,row.get('publisher')])
        # The claim prevents duplicate fetches across overlapping workers. A crash
        # leaves an explicit uncertain attempt, not an automatic repeated call.
        with self.bridge.db() as c:
            c.execute('BEGIN IMMEDIATE')
            rec=c.execute('SELECT status,receipt,full_text FROM edition_bodies WHERE rev=?',(ident,)).fetchone()
            if rec is not None:
                return (json.loads(rec['receipt']) if rec['receipt'] else None,rec['full_text'],rec['status'],True)
            c.execute('INSERT INTO edition_bodies VALUES(?, ?, NULL, NULL)',(ident,'body_attempt_pending'))
        if not allow_body_url(a['url'],a['url'],key):
            p,full,status=None,None,'publisher_path_not_supported'
        else:
            try:p,full,status=body_from(a,base,self.reader(a,key),key)
            except (ValueError,OSError,TypeError):
                p,full,status=None,None,'body_fetch_or_parse_failed'
        # Budget-cap failure is not an attempt; permit the next collection to finish.
        with self.bridge.db() as c:
            if status=='request_budget_exhausted':
                c.execute('DELETE FROM edition_bodies WHERE rev=?',(ident,))
            else:
                c.execute('UPDATE edition_bodies SET status=?,receipt=?,full_text=? WHERE rev=?',
                          (status,encode(p) if p else None,full,ident))
        return p,full,status,False
