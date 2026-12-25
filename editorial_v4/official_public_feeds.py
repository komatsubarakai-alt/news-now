"""Official local-government RSS and JMA Atom for the Sapporo intake."""
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from source_first import clean, time_of
import re

# Supply URL, exact article host, attribution URL, and publisher independently.
PUBLIC = {
    'sapporo_city': ('https://www.city.sapporo.jp/new/shinchaku.xml', 'https://www.city.sapporo.jp/', '札幌市'),
    'ebetsu_city': ('https://www.city.ebetsu.hokkaido.jp/rss/10/list1.xml', 'https://www.city.ebetsu.hokkaido.jp/', '江別市'),
    'chitose_city': ('https://www.city.chitose.lg.jp/news.rss', 'https://www.city.chitose.lg.jp/', '千歳市'),
    'jma_extra': ('https://www.data.jma.go.jp/developer/xml/feed/extra_l.xml', 'https://www.data.jma.go.jp/', '気象庁'),
    'jma_eqvol': ('https://www.data.jma.go.jp/developer/xml/feed/eqvol_l.xml', 'https://www.data.jma.go.jp/', '気象庁'),
}
ATOM, RDF, RSS1, DC = ('{http://www.w3.org/2005/Atom}', '{http://www.w3.org/1999/02/22-rdf-syntax-ns#}',
                       '{http://purl.org/rss/1.0/}', '{http://purl.org/dc/elements/1.1/}')
# Nation-wide entries are not Sapporo articles merely because JMA published them.
JMA_AREA = re.compile(r'北海道|石狩|空知|後志|胆振|日高|渡島|檜山|上川|留萌|宗谷|網走|北見|紋別|十勝|釧路|根室|札幌|江別|千歳|恵庭|北広島|小樽')
def article_url(key, url):
    if not isinstance(url, str) or re.search(r'[\s\\\x00-\x1f]',url):return False
    try:
        p=urlsplit(url)
        if p.scheme!='https' or p.netloc!=urlsplit(PUBLIC[key][1]).netloc or p.fragment or not p.path.startswith('/') or p.path=='/':return False
        if key.startswith('jma_'):
            return not p.query and bool(re.fullmatch(r'/developer/xml/data/[A-Za-z0-9_.-]+\.xml',p.path))
        return True
    except ValueError:
        return False

def feed_limit(key):
    # JMA long-window Atom includes several days of reports.
    return 8_000_000 if key.startswith("jma_") else 750_000

def public_listing(key, data, captured_at):
    # Reject DTDs/entities before XML parsing and reject UTF-16/32/NUL input.
    if not data or len(data)>feed_limit(key) or b'\0' in data or any(s in data.upper() for s in (b'<!DOCTYPE',b'<!ENTITY')):
        raise ValueError('invalid public XML')
    root=ET.fromstring(data)
    atom=key.startswith('jma_')
    if atom and root.tag==ATOM+'feed':
        items=root.findall(ATOM+'entry')
        def fields(x):
            links=[a.get('href','') for a in x.findall(ATOM+'link') if a.get('rel','alternate')=='alternate']
            return x.findtext(ATOM+'title'), links[0] if len(links)==1 else '', (x.findtext(ATOM+'published') or x.findtext(ATOM+'updated')), (x.findtext(ATOM+'summary') or x.findtext(ATOM+'content'))
    elif not atom and root.tag=='rss' and root.find('channel') is not None:
        items=root.findall('./channel/item')
        def fields(x):
            return x.findtext('title'), x.findtext('link'), (x.findtext('pubDate') or x.findtext(DC+'date')), x.findtext('description')
    elif not atom and root.tag==RDF+'RDF' and root.find(RSS1+'channel') is not None:
        items=root.findall(RSS1+'item')
        def fields(x):
            return x.findtext(RSS1+'title'), x.findtext(RSS1+'link'), x.findtext(DC+'date'), x.findtext(RSS1+'description')
    else:raise ValueError('unexpected public feed format')
    rows=[]; review=[]
    for x in items:
        title,url,date,summary=fields(x)
        title=clean(title);url=(url or '').strip();date=(date or '').strip()
        # Some municipal feeds may link to non-municipal material. Never attest to it.
        updated=(x.findtext(ATOM+'updated') if atom else x.findtext('lastBuildDate') or x.findtext('updated') or x.findtext(DC+'modified'))
        rec={'url':url,'title':title,'date':date,'summary':clean(summary),'updated':time_of(updated).isoformat() if time_of(updated) else ''}
        t=time_of(date)
        reason=('invalid_article_metadata' if not title or not article_url(key,url) else
                'missing_or_future_time' if not t or t>time_of(captured_at) else
                'geography_unconfirmed' if atom and not JMA_AREA.search(title+' '+clean(summary)) else None)
        if reason:
            review.append(rec|{'reason':reason});continue
        rows.append(rec)
    return rows,review
