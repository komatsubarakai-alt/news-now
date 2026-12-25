"""Time-safe candidate search; a lexical hit is never an established relationship."""
from collections import defaultdict
import unicodedata
def key(s):
 return re.sub(r'[^\wぁ-んァ-ヶ一-龠]','',unicodedata.normalize('NFKC',s or '').lower())
def gs(s):
 t=key(s); return set(t[i:i+3] for i in range(max(0,len(t)-2)))

from source_first import time_of, clean
import re

# The relay suffix is delivery metadata. It must not make two stories
# about different events at the same broadcaster look alike.
_MEDIA_SUFFIX=re.compile(r'\s+[-｜|]\s+(?:Yahoo!ニュース|HTB\s*北海道テレビ|HBC\s*北海道放送|STVニュース北海道|TBS NEWS DIG|NHKニュース|北海道新聞デジタル)$',re.I)
def grams_for_case(title):
    return gs(_MEDIA_SUFFIX.sub('',clean(title)))

class CaseSearch:
    def __init__(self,catalog, *, allow_headline=None):
        self.by_gram=defaultdict(set); self.rows=[]
        allow_headline=allow_headline or (lambda _:True)
        for e in catalog:
            if e.get('merged_into'):continue
            for a in e.get('articles', []):
                t=time_of(a.get('published') or a.get('pubDate') or a.get('published_at'))
                raw=clean(a.get('title'))
                label=clean(e.get('event_name'))
                if not t or not raw or not label or not all(map(allow_headline,(raw,label))): continue
                strip=lambda v:re.sub(r'(?:\d{1,3}歳|\d{2,4}[-–]\d{2,4}[-–]\d{3,4})','',re.sub(r'[「『][^」』]{0,140}[」』]','',v)).strip()[:165]
                raw,label=map(strip,(raw,label))
                if not raw or not label:continue
                g=grams_for_case(raw)
                if not g:continue
                k=len(self.rows)
                self.rows.append((t,e['event_id'],label,raw,g))
                for token in g|grams_for_case(label):self.by_gram[token].add(k)
    def __call__(self,title,published):
        now=time_of(published); words=grams_for_case(title)
        if not now or not words:return []
        matched=set().union(*(self.by_gram[t] for t in words))
        found={}
        for n in matched:
            t,i,case_title,old,keys=self.rows[n]
            if t>=now:continue
            label_keys=grams_for_case(case_title)
            # Titles of long-running policies can change at each milestone.
            # Score the registered subject independently; text matches are still
            # only retrieval candidates, and cannot certify an update.
            score=max((len(words&k)/len(words|k)
                       for k in (keys,label_keys) if len(words&k)>=4),default=0.0)
            if score<0.10:continue
            candidate=(score,t,case_title,old)
            if i not in found or candidate>found[i]:found[i]=candidate
        return [{'id':i,'title':x[2],'match_basis':'登録案件名または先行記事の見出しで抽出。同一案件・進展は未確認。',
                'relation':'possible_same_case','fact_ids':[],'previous_headline':x[3],
                'previous_published':x[1].isoformat()}
                for i,x in sorted(found.items(),key=lambda p:(p[1],p[0]),reverse=True)]

class PendingEditionLookup:
    """Exact stored input lookup, independent of registered/published case search."""
    def __init__(self, groups, fingerprint):
        self.versions=defaultdict(set)
        self.fingerprint=fingerprint
        for group in groups:
            for row in group.get('articles',[]):
                url=row.get('url')
                if isinstance(url,str) and url and row.get('title') and time_of(row.get('published')):
                    self.versions[url].add(fingerprint(row))
    def __call__(self,row):
        matches=self.versions.get(row['url'])
        if not matches:return 'not_in_pending_snapshot'
        if self.fingerprint(row) not in matches:return 'url_only_edition_differs'
        return 'same_edition_in_pending_snapshot'
