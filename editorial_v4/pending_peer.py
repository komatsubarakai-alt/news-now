"""Private full-body peer comparisons, reusable across interrupted production runs."""
import copy
import hashlib
import json
import re
import unicodedata
from urllib.parse import urlsplit, parse_qs
from datetime import datetime, timezone
from pathlib import Path

import classifier_v4 as c
from source_first import time_of
from tracking_v1 import atomic_save
from connected_cases import grams_for_case

_POLICY = hashlib.sha256((c.PAIR_PROMPT + "\npeer-v1-proof-gate").encode()).hexdigest()
_ELIGIBLE = {"ready", "classified", "review", "accepted"}

def _digest(obj):
    return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()

# e-Gov publishes a stable consultation identifier in the verified detail URL
# and its body. Distinct official consultations with disjoint specific legal
# subjects are not plausible peer candidates merely because the common
# public-comment boilerplate is long. Retain all ambiguous, same-subject,
# same-ID and cross-provider candidates for the existing AI full-body gate.
def _egov_case(q):
    if q.get("feed") not in ("egov_list","egov_result") or q.get("body_kind")!="publisher_article_body":
        return None
    try:
        u=urlsplit(q.get("source_url",""))
        params=parse_qs(u.query)
    except (ValueError,TypeError):
        return None
    ids=params.get("id",[])
    if (u.scheme,u.netloc,u.path)!=("https","public-comment.e-gov.go.jp","/servlet/Public") or len(ids)!=1:
        return None
    if params.get("CLASSNAME") not in (["PCMMSTDETAIL"],["PCM1040"]) or not re.fullmatch(r"[0-9]{9}",ids[0]):
        return None
    body=q.get("body","")
    if re.findall(r"案件番号\s*([0-9]+)",body)!=[ids[0]]:
        return None
    title=re.search(r"定めようとする命令などの題名\s+(.+?)\s+(?:根拠法令条項|行政手続法に基づく手続か)",body)
    if title and title[1].strip() not in ("－","-","—",""):
        named=title[1]
    else:
        # Some result notices explicitly omit the legal-name field but lead
        # with an exact quoted instrument name in the verified original text.
        # Only use this narrow official structure, not a general RSS headline.
        rss=q.get("rss_title","")
        quoted=re.match(r'^「([^」]{12,})」(?:に関する|に対する|について)',rss)
        if q.get("feed")!="egov_result" or not quoted or not body.startswith(rss+" "):
            return ids[0],None
        named=quoted[1]
    subject=unicodedata.normalize("NFKC",named)
    # Remove standard amendment wording, gazette numbering and purely
    # syntactic glue, preserving the named instruments and substantive topic.
    subject=re.sub(r"\([^)]*(?:令和|平成|昭和)[^)]*第[^)]*号[^)]*\)"," ",subject)
    # Formal dated departmental document references and the words describing
    # the procedure are not the legal subject. Remove only the complete
    # specific official reference forms before building topic grams.
    subject=re.sub(r"\([^)]*(?:令和|平成|昭和)[0-9]+年[0-9]+月[0-9]+日付[^)]*\)"," ",subject)
    subject=re.sub(r"(?:令和|平成|昭和)[0-9]+年[0-9]+月[0-9]+日付[一-龯ぁ-んァ-ヶー0-9]+[-−ー][0-9]+(?:ほか[0-9]+課共同)?"," ",subject)
    generic=("厚生労働大臣が指定する","厚生労働大臣の指定する","厚生労働大臣が定める","厚生労働大臣の定める","厚生労働省","法令解釈通達","関係通達","基本通達","の制定","の取扱い","の一部を改正する","の一部改正","に関する法律","法律施行規則","法律施行令","施行規則","施行令",
             "内閣府令","厚生労働省令","デジタル庁令","総務省令","省令","政令","告示","命令",
             "に規定する","を定める","に関する","及び","について","案")
    for token in generic:subject=subject.replace(token," ")
    chunks=re.findall(r"[一-龯ぁ-んァ-ヶーa-zA-Z0-9]+",subject)
    grams={chunk[i:i+4] for chunk in chunks for i in range(len(chunk)-3)}
    # Explicit short legal instrument names such as 医療法 remain a complete
    # official subject even when they have fewer than two four-character grams.
    law_names={chunk for chunk in chunks if re.fullmatch(r"[一-龯]{2,14}法",chunk)}
    grams.update("law:"+law for law in law_names)
    # Preserve all candidates where the official name is absent or ambiguous.
    return ids[0],grams if len(grams)>=2 or law_names else None

def _egov_distinct_subject(q):
    """Independent official identity/category/legal anchors. The own ID is
    the first official labeled field; referenced earlier IDs are preserved
    so a re-publication is never mechanically declared unrelated."""
    if q.get("feed") not in ("egov_list","egov_result") or q.get("body_kind")!="publisher_article_body":return None
    try:
        u=urlsplit(q.get("source_url",""));params=parse_qs(u.query)
    except (ValueError,TypeError):return None
    ids=params.get("id",[])
    if (u.scheme,u.netloc,u.path)!=("https","public-comment.e-gov.go.jp","/servlet/Public") or len(ids)!=1 or not re.fullmatch(r"[0-9]{9}",ids[0]) or params.get("CLASSNAME") not in (["PCMMSTDETAIL"],["PCM1040"]):return None
    body=q.get("body","");rss=q.get("rss_title","")
    if not rss or not body.startswith(rss+" "):return None
    first=re.search(r"カテゴリー\s+([^。]{1,40}?)\s+案件番号\s*([0-9]{9})\s+定めようとする命令などの題名",body)
    if not first or first[2]!=ids[0]:return None
    cats=set(first[1].split())
    if len(cats)!=1:return None
    refs=set(re.findall(r"(?<![0-9])[0-9]{9}(?![0-9])",body))
    field=re.search(r"根拠法令条項\s+(.+?)\s+行政手続法に基づく手続か",body)
    if not field:return None
    lawtext=unicodedata.normalize("NFKC",field[1])
    laws=set(re.findall(r"([一-龯ぁ-んァ-ヶー]{2,30}法)(?=施行令|施行規則|[（(]|第|\s|$)",lawtext))
    topic=unicodedata.normalize("NFKC",rss)
    topic=re.sub(r"(?:に関する|に対する|についての)?(?:御|ご)?意見(?:の)?(?:募集|公募)(?:の実施|の結果|結果)?(?:について)?$","",topic)
    topic=re.sub(r"に関する|の一部を改正する|法令解釈通達|施行規則|施行令|省令案|省令|改訂案|取りまとめ|に係る|について|\（案\）|\(案\)"," ",topic)
    terms=set()
    for chunk in re.findall(r"[一-龯ぁ-んァ-ヶーA-Za-z0-9]+",topic):
        terms.update(chunk[i:i+4] for i in range(len(chunk)-3))
    terms.update('law:'+x for x in laws)
    return ids[0],refs,cats,laws,terms

def _egov_distinct_pair(a,b):
    left,right=_egov_distinct_subject(a),_egov_distinct_subject(b)
    if not left or not right:return None
    i,refs,cat,laws,topic=left;j,rrefs,rcat,rlaws,rtopic=right
    if i==j or i in rrefs or j in refs or (refs-{i})&(rrefs-{j}):return None
    if not topic or not rtopic or topic&rtopic:return None
    # Same legal subject is deliberately left for AI, even with distinct
    # case IDs/clauses. Unrelated law names or independently named topics
    # in different official categories support a conservative negative.
    if laws and rlaws:return False if not laws&rlaws else None
    if cat.isdisjoint(rcat):return False
    return None

def _egov_pair_hint(a,b):
    left_detail,right_detail=_egov_distinct_subject(a),_egov_distinct_subject(b)
    if left_detail and right_detail:
        i,refs=left_detail[:2];j,rrefs=right_detail[:2]
        if i==j:return True
        if i in rrefs or j in refs or (refs-{i})&(rrefs-{j}):return None
    left,right=_egov_case(a),_egov_case(b)
    if left is None or right is None:return _egov_distinct_pair(a,b)
    if left[0]==right[0]:return True
    if left[1] is not None and right[1] is not None and not left[1]&right[1]:return False
    return _egov_distinct_pair(a,b)

def _docomo_incident_start(q):
    """Exact official occurrence field, not the report or RSS timestamp."""
    if q.get("feed")!="docomo_network" or q.get("body_kind")!="publisher_article_body":return None
    try:u=urlsplit(q.get("source_url",""))
    except (ValueError,TypeError):return None
    if (u.scheme,u.netloc)!=("https","www.docomo.ne.jp") or not re.fullmatch(r"/info/network/[^/]+/pages/\d{6}_\d+_m\.html",u.path):return None
    txt=unicodedata.normalize("NFKC",q.get("body",""))
    # Read the first date in the exact 発生日時 section. A later report
    # can have a different publication date but the same occurrence date.
    spans=re.findall(r"1[.．]\s*発生日時\s*(\d{4})年(\d{1,2})月(\d{1,2})日",txt)
    if len(spans)!=1:return None
    try:start=datetime(*map(int,spans[0])).date()
    except ValueError:return None
    # Only a positively confirmed full restoration before another explicit
    # occurrence establishes non-overlap; a later corrected date or a
    # multi-day continuing outage must still reach the full-body AI gate.
    ends=re.findall(r"1[.．]\s*発生日時\s*\d{4}年\d{1,2}月\d{1,2}日[^\n]{0,100}?から\s*(\d{4})年(\d{1,2})月(\d{1,2})日[^\n]{0,40}?まで",txt)
    end=None
    if len(ends)==1 and "完全復旧" in txt and "正常にご利用いただけることを確認" in txt:
        try:end=datetime(*map(int,ends[0])).date()
        except ValueError:return None
        if end<start:return None
    return start,end

def _docomo_distinct_incidents(a,b):
    x,y=_docomo_incident_start(a),_docomo_incident_start(b)
    if x and y and ((x[1] and x[1]<y[0]) or (y[1] and y[1]<x[0])):return True
    # Two official numbered same-service report chains with different
    # explicit occurrence dates and each report issued on its own incident
    # day are not a single continuing outage. Never infer from RSS dates.
    p,r=_docomo_report_key(a),_docomo_report_key(b)
    if not p or not r or p[2]!=r[2] or p[0]==r[0]:return False
    if not all(not re.search(r'訂正|発生日時を修正|発生日時の誤り',q.get('body','')) for q in (a,b)):return False
    # A confirmed restoration report on its own explicitly different
    # occurrence day also establishes the separate numbered incident chain.
    # Require each reported day to match the occurrence day, plus either
    # continuing status or verified same-day complete restoration.
    if not all('から継続中' in q.get('body','') or (d and d[1] and d[0]==d[1]) for q,d in ((a,x),(b,y))):return False
    return all(re.sub(r'^\d{4}年','',z[0])==z[3] for z in (p,r))

def _docomo_report_key(q):
    if not _docomo_incident_start(q):return None
    t=unicodedata.normalize('NFKC',q.get('body',''))
    start=re.search(r'1\.\s*発生日時\s*(\d{4}年\d{1,2}月\d{1,2}日)[^ ]{0,16}?(午前|午後)(\d{1,2})時(\d{1,2})分から',t)
    stamp=re.search(r'【(?:第[一二三四五六七八九十]+報|お詫び/復旧)】(.+?)について[（(](\d{1,2}月\d{1,2}日)(午前|午後)(\d{1,2})時(?:(\d{1,2})分)?時点[）)]',t)
    if not start or not stamp or not all(x in t for x in ('対象サービスと影響','影響エリア 全国','5G SA','音声通話','データ通信','SMS')):return None
    def mins(ap,h,m):return (int(h)%12+(12 if ap=='午後' else 0))*60+int(m or 0)
    # Official explicit occurrence day, clock, identical normalized service
    # and report date must all match before correcting ordering.
    return (start[1],mins(*start.groups()[1:]),stamp[1],stamp[2],mins(stamp[3],stamp[4],stamp[5]))

def _docomo_initial_chain(a,b):
    # The first official outage notice may explicitly leave its start time
    # and affected services unconfirmed; a numbered report narrows those facts.
    # Same date alone is insufficient: require the issuer's exact chain URL,
    # incident field, first-notice marker, service and area in both bodies.
    for start,later in ((a,b),(b,a)):
        x,y=_docomo_incident_start(start),_docomo_incident_start(later)
        if not x or not y or x[0]!=y[0] or x[1] or not _docomo_report_key(later):continue
        su,lu=urlsplit(start['source_url']),urlsplit(later['source_url'])
        day=x[0].strftime('%y%m%d');prefix=su.path.rsplit('/',1)[0]+'/'
        if su.path!=prefix+day+'_00_m.html' or not re.fullmatch(re.escape(prefix+day)+r'_0[1-9]_m\.html',lu.path):continue
        st,lt=start['body'],later['body']
        if not all(t in st for t in ('【障害発生】','※発生時刻は確認中','影響の詳細につきましては、確認がとれ次第','影響エリア 全国','携帯電話サービス','音声通話','データ通信','SMS')):continue
        if not all(t in lt for t in ('影響エリア 全国','携帯電話サービス','音声通話','データ通信','SMS','5G SA','ドコモ回線利用MVNOには影響ございません')):continue
        if re.search(r'別の障害|新たな障害|再発|発生日時の誤り|発生日時を修正|訂正',st+lt):continue
        return start,later
    return None


def docomo_verified_pair(a,b,pr):
    # Only independently proved, substantive transitions. Evidence numbers
    # follow input order A/B, not report chronology. Don't invent references.
    initial=_docomo_initial_chain(a,b)
    if initial:
        earlier,later=initial
        hints={earlier['id']:('発生日時','発生時刻は確認中'),later['id']:('発生日時','5G SA')}
        if '完全復旧' in later['body'] and '正常にご利用いただけることを確認' in later['body']:
            hints[later['id']]=('完全復旧','正常にご利用いただけることを確認')
    else:
        x,y=_docomo_report_key(a),_docomo_report_key(b)
        if not x or not y or x[:4]!=y[:4] or x[4]==y[4]:return None
        earlier,later=(a,b) if x[4]<y[4] else (b,a)
        # Changed customer guidance matters even if last report repeated it.
        def guidance(q):
            m=re.search(r'５[.．]お客さまへのご案内(.*?)６[.．]お問い合わせ',q['body'])
            return m[1] if m else ''
        eg,lg=guidance(earlier),guidance(later)
        # Same verified occurrence date/time, official service and report day.
        # A full restoration or newly reported investigation finding is a
        # substantive transition even if a nonadjacent report says no update.
        restoration=('完全復旧','正常にご利用いただけることを確認')
        finding='不正アクセスの形跡やサイバー攻撃を示す事象は確認されておりません'
        if ('から継続中' in earlier['body'] and all(t in later['body'] for t in restoration)
                and _docomo_incident_start(later)[1]):
            hints={earlier['id']:('発生日時','から継続中'),later['id']:restoration}
        elif ('原因 調査中' in earlier['body'] and finding not in earlier['body'] and finding in later['body']):
            hints={earlier['id']:('原因','調査中'),later['id']:('原因',finding)}
        elif eg and lg and '4G' in eg and '4G' not in lg and all(t in lg for t in ('再起動','機内モード')):
            hints={earlier['id']:('お客さまへのご案内','4G'),later['id']:('お客さまへのご案内','再起動')}
        else:return None
    def ids(q):
        return [i for i,t in pr[q['id']].items() if all(k in t for k in hints[q['id']])][:1]
    v={'same_event':'yes','relation':'changed','earlier_id':earlier['id'],'later_id':later['id'],'evidence_a':ids(a),'evidence_b':ids(b)}
    return v if c.accept_pair(v,a,b,pr) else None

def _docomo_verified_initial_negative(a,b):
    # Only for an AI negative verdict: independent official initial report,
    # dated occurrence field and a numbered earlier chain of a different day.
    # Do not infer from RSS dates, and do not overturn a positive verdict.
    for initial,prior in ((a,b),(b,a)):
        x,y=_docomo_incident_start(initial),_docomo_incident_start(prior)
        k=_docomo_report_key(prior)
        if not x or not y or not k or x[0]<=y[0] or x[1]:continue
        t=initial.get('body','');u=urlsplit(initial['source_url']);v=urlsplit(prior['source_url'])
        if u.path.rsplit('/',1)[0]!=v.path.rsplit('/',1)[0] or not u.path.endswith('/'+x[0].strftime('%y%m%d')+'_00_m.html'):continue
        if not all(z in t for z in ('【障害発生】','※発生時刻は確認中','影響の詳細につきましては、確認がとれ次第','影響エリア 全国','携帯電話サービス')):continue
        if not all(z in prior.get('body','') for z in ('から継続中','5G SA')):continue
        if re.search(r'訂正|発生日時を修正|発生日時の誤り|再発',t+prior.get('body','')):continue
        return True
    return False

def normalize_docomo_pair(v,a,b,pr):
    if not isinstance(v,dict):return None
    if verified:=docomo_verified_pair(a,b,pr):return verified
    if _docomo_distinct_incidents(a,b) or (v.get('same_event')=='no' and _docomo_verified_initial_negative(a,b)):
        out=dict(v,same_event='no',relation='different',earlier_id='',later_id='')
        # The independently verified official incident dates settle identity.
        # Preserve the raw journal, but remove repeated identical references
        # from the normalized verdict; unknown/malformed references stay invalid.
        for field in ('evidence_a','evidence_b'):
            ids=out.get(field)
            if not isinstance(ids,list) or not all(isinstance(i,str) for i in ids):return None
            out[field]=list(dict.fromkeys(ids))
        return out if c.accept_pair(out,a,b,pr) else None
    if v.get('same_event')!='yes' or v.get('relation') not in ('changed','unchanged','context'):return None
    x,y=_docomo_report_key(a),_docomo_report_key(b)
    if not x or not y or x[:4]!=y[:4] or x[4]==y[4]:return None
    earlier,later=(a,b) if x[4]<y[4] else (b,a)
    # Only repair absent ordering, never contradictory explicit IDs.
    if v.get('earlier_id') not in ('',earlier['id']) or v.get('later_id') not in ('',later['id']):return None
    out=dict(v,earlier_id=earlier['id'],later_id=later['id'])
    clue='不正アクセスの形跡やサイバー攻撃を示す事象は確認されておりません'
    if out['relation']=='unchanged' and clue not in earlier.get('body','') and clue in later.get('body',''):out['relation']='changed'
    partial='一部のお客さまを除きサービス'
    if partial not in earlier.get('body','') and partial in later.get('body','') and '復旧しております' in later.get('body',''):out['relation']='changed'
    # Same independently identified official occurrence and exact ordering.
    # De-duplicate repeated valid references without accepting unknown IDs.
    for field in ('evidence_a','evidence_b'):
        ids=out.get(field)
        if not isinstance(ids,list) or not all(isinstance(i,str) for i in ids):return None
        out[field]=list(dict.fromkeys(ids))
    # The same explicit occurrence, same report service and identical
    # complete substantive sections establish an unchanged report, even
    # if nonadjacent report numbers have changed.
    def facts(q):
        t=unicodedata.normalize('NFKC',q.get('body',''))
        m=re.search(r'1\.\s*発生日時',t)
        if not m or not all(k in t[m.start():] for k in ('影響エリア','対象サービスと影響','原因','お客さまへのご案内','お問い合わせ')):return None
        return re.sub(r'\s+','',t[m.start():])
    ef,lf=facts(earlier),facts(later)
    if ef and ef==lf and re.search(r'第[一二三四五六七八九十]+報からの更新情報はありません',later.get('body','')):
        out['relation']='unchanged'
    return out if c.accept_pair(out,a,b,pr) else None

def _candidate(a,b):
    # URL identity is only a retrieval hint. All matched pairs still need
    # independently validated body evidence, never heading-only merging.
    if a.get("source_url") and a.get("source_url") == b.get("source_url"): return True
    if set(a.get("source_refs", ())) & set(b.get("source_refs", ())): return True
    if _docomo_distinct_incidents(a,b):return False
    hint=_egov_pair_hint(a,b)
    if hint is not None:return hint
    # Original verified isolation heuristics (XML excluded from generic title match).
    if a.get("body_kind") == b.get("body_kind") == "official_xml": return False
    try:
        if any(c.compare_candidates([a,b])): return True
    except (KeyError, ValueError, TypeError): pass
    # Broader cross-format / changed-heading lexical retrieval, with no top-N cutoff.
    da,db=time_of(a.get("date")),time_of(b.get("date"))
    if not da or not db or abs((da-db).total_seconds()) > 7*86400: return False
    x,y=grams_for_case(a.get("rss_title","")),grams_for_case(b.get("rss_title",""))
    return len(x&y)>=4 and len(x&y)/len(x|y)>=.10

def _keytime(date):
    return time_of(date) or datetime.max.replace(tzinfo=timezone.utc)

def _scs_distinct_designations(a,b):
    # Narrow official-issuer proof. Both announcements concern their own
    # separate IPA designation, not the implementation of the entire scheme.
    def own(q):
        if q.get("feed")!="prtimes" or q.get("body_kind")!="publisher_article_body":return None
        issuer=q.get("issuer",""); text=q.get("body",""); title=q.get("rss_title","")
        if issuer not in ("株式会社GRCS","INTLOOP株式会社"):return None
        if not all(x in text for x in (issuer,"情報処理推進機構","SCS評価制度","指定を受け","評価機関")):return None
        if "評価機関" not in title or "指定" not in title:return None
        other="INTLOOP" if issuer=="株式会社GRCS" else "GRCS"
        if other in text or "共同指定" in text or not q.get("source_url"):return None
        return issuer
    x,y=own(a),own(b)
    return bool(x and y and x!=y and a["source_url"]!=b["source_url"] and not set(a.get("source_refs",[]))&set(b.get("source_refs",[])))

class PendingPeers:
    def __init__(self,state,db,body,compare_fn,ask_fn,*,persist=lambda:None):
        self.state=Path(state);self.db=db;self.body=body;self.compare_fn=compare_fn
        self.ask_fn=ask_fn;self.persist=persist;self.bodies={}
        self.cache_dir=self.state/"peer_comparisons"

    def order_key(self,item):
        # Supports both (key,row) from sorted(db.items()) and standalone rows.
        key,row=item if isinstance(item,tuple) else ("",item)
        return (_keytime(row.get("row",{}).get("date")),row.get("first_seen_at",""),key)

    def _rows(self):
        result={}
        for row in self.db.values():
            k=row.get("body_key")
            if k and row.get("state") in _ELIGIBLE and row.get("answer",{}).get("route")!="out_of_scope":
                result.setdefault(k,[]).append(row)
        return result

    def _q(self,k):
        if k not in self.bodies:
            x=self.body(self.state,k)
            if x is None:raise ValueError("peer_verified_body_missing")
            self.bodies[k]=dict(x,id="peer_"+k)
        return self.bodies[k]

    def _compare(self,k,l):
        left,right=sorted((k,l))
        a,b=self._q(left),self._q(right)
        if _docomo_distinct_incidents(a,b) or _scs_distinct_designations(a,b):return {"same_event":"no","earlier_id":"","later_id":"","relation":"different","evidence_a":[],"evidence_b":[]}
        # Both complete inputs and exact proof contract are part of the identity.
        identity=_digest([_POLICY,left,right,a,b])
        path=self.cache_dir/(identity+".json")
        pr={q["id"]:c.proof_candidates(q) for q in (a,b)}
        if verified:=docomo_verified_pair(a,b,pr):return verified
        if path.exists():
            record=json.loads(path.read_text())
            v=record.get("verdict")
            if record.get("pair")!=[left,right] or record.get("input_digest")!=identity or not c.accept_pair(v,a,b,pr):
                raise ValueError("peer_comparison_cache_integrity")
            return normalize_docomo_pair(v,a,b,pr) or v
        # Existing compare_full(q,old,ask_fn) passes old as evidence_a.
        # Budget and response journal remain in the shared caller; failure is
        # not cached and never treated as a negative comparison.
        v=self.compare_fn(b,a,self.ask_fn)
        if not c.accept_pair(v,a,b,pr):
            raise ValueError("peer_comparison_evidence_invalid")
        path.parent.mkdir(parents=True,exist_ok=True)
        atomic_save(path,{"pair":[left,right],"input_digest":identity,"verdict":v})
        self.persist()
        return v

    def repair_audited_negatives(self):
        # Only the nine independently reviewed malformed responses from the
        # first paid independent run. The original raw journal is immutable.
        run="51789225123-1"
        directory=self.state/"ai_audit"/run
        marker=self.state/"pair_audit_repairs"/(run+".json")
        if marker.exists() or not directory.exists():return {"pairs":0,"requeued":0}
        targets=(2,4,7,9,11,13,15,17,20)
        corrected=set();affected=set();replayed=[]
        for n in targets:
            matches=list(directory.glob(f"{n:04d}-*.json"))
            if len(matches)!=1:continue
            r=json.loads(matches[0].read_text())
            if r.get("run_id")!="51789225123" or r.get("attempt")!="1" or r.get("sequence")!=n or r.get("stage")!="comparison":continue
            req=r["request"]
            if req.get("instructions")!=c.PAIR_PROMPT:continue
            inp=json.loads(req["input"])
            if len(inp)!=2 or any(not x.get("id","").startswith("peer_") for x in inp):continue
            left,right=[x["id"][5:] for x in inp]
            if left>=right:continue
            try:a,b=self._q(left),self._q(right)
            except ValueError:continue
            pr={q["id"]:c.proof_candidates(q) for q in (a,b)}
            if inp!=[q|{"evidence_candidates":pr[q["id"]]} for q in (a,b)]:continue
            response=r["response"]
            if response.get("status")!="completed":continue
            outputs=[x["text"] for o in response.get("output",[]) for x in o.get("content",[]) if x.get("type")=="output_text"]
            if len(outputs)!=1:continue
            v=json.loads(outputs[0]);fixed=c.normalize_negative_pair(v,a,b,pr)
            if fixed is None or fixed==v:continue
            identity=_digest([_POLICY,left,right,a,b]);path=self.cache_dir/(identity+".json")
            if path.exists():
                old=json.loads(path.read_text())
                if old.get("pair")!=[left,right] or old.get("input_digest")!=identity or not c.accept_pair(old.get("verdict"),a,b,pr):continue
                if old["verdict"]["same_event"]!="no":continue
            else:
                path.parent.mkdir(parents=True,exist_ok=True)
                atomic_save(path,{"pair":[left,right],"input_digest":identity,"verdict":fixed,"audit_repair":{"run":run,"sequence":n}})
            corrected.add(identity);affected.update((left,right));replayed.append(n)
        # Both saved classification and its original raw reply remain intact.
        # Only retry the downstream decision that failed validation, not the AI
        # classification again. Unrelated holds and terminal rows are untouched.
        requeued=set()
        from review_retry import PROTECTED
        for k,group in self._rows().items():
            if k not in affected or any(v.get("editorial_correction") or v.get("previous_event_id") or v.get("state") in ("accepted","excluded") or v.get("reason") in PROTECTED for v in group):continue
            if not group or not all(v.get("state")=="review" and v.get("reason")=="retry_format" and v.get("format_error") in ("pair_format_or_evidence_invalid","peer_comparison_evidence_invalid") and v.get("answer") and v.get("raw_answer") for v in group):continue
            for v in group:
                v.setdefault("pair_audit_repair_history",[]).append({"run":run,"reason":v["reason"],"format_error":v["format_error"]})
                v["state"]="classified";v.pop("format_error",None);v.pop("reason",None)
            requeued.add(k)
        # A partial journal is not treated as complete; never overwrite a valid
        # contradictory cache. All records and queue changes persist together.
        stats={"pairs":len(corrected),"responses":len(replayed),"requeued":len(requeued)}
        if replayed:
            atomic_save(self.state/"queue.json",self.db)
            if len(replayed)==len(targets):
                marker.parent.mkdir(parents=True,exist_ok=True);atomic_save(marker,stats)
            self.persist()
        return stats

    def audit_docomo_distinct_pairs(self):
        # Keep the original model response and old cache intact. The narrow
        # official-date proof takes precedence before retrieving that cache.
        # Record the independently reviewed verdicts, with the exact inputs.
        run="52132531081-1"
        marker=self.state/"pair_audit_repairs"/(run+".json")
        if marker.exists():return 0
        pairs=[]
        for seq in (17,18):
            matches=list((self.state/"ai_audit"/run).glob(f"{seq:04d}-*.json"))
            if len(matches)!=1:continue
            try:
                r=json.loads(matches[0].read_text())
                if (r.get("run_id"),r.get("attempt"),r.get("sequence"),r.get("stage"))!=("52132531081","1",seq,"comparison"):continue
                inp=json.loads(r["request"]["input"])
                if len(inp)!=2 or any(not x.get("id","").startswith("peer_") for x in inp):continue
                a,b=[self._q(x["id"][5:]) for x in inp]
                if any(any(x.get(k)!=q.get(k) for k in ("body","source_url","date","rss_title","feed")) for x,q in zip(inp,(a,b))):continue
                out=json.loads(next(v["text"] for o in r["response"]["output"] for v in o.get("content",[]) if v.get("type")=="output_text"))
                if out.get("same_event")!="yes" or out.get("relation")!="changed" or not _docomo_distinct_incidents(a,b):continue
                pairs.append({"sequence":seq,"original_response":out,"input_body_ids":[a["id"],b["id"]],"corrected_verdict":{"same_event":"no","relation":"different","earlier_id":"","later_id":""},"proof":"confirmed_restoration_precedes_distinct_occurrence_date"})
            except (OSError,ValueError,KeyError,TypeError,StopIteration):continue
        if len(pairs)!=2:return 0
        marker.parent.mkdir(parents=True,exist_ok=True);atomic_save(marker,{"run":run,"pairs":pairs});self.persist()
        return len(pairs)

    def resolve(self,k,answer,*,resolve_relation=False):
        result={"answer":copy.deepcopy(answer),"reason":"","required_event_id":"","prior_body_keys":[]}
        if answer.get("route")=="out_of_scope" or (answer.get("route")=="unresolved" and not resolve_relation):return result
        q=self._q(k);rows=self._rows()
        possible=[]
        for other,rr in rows.items():
            if other==k:continue
            v=self._q(other)
            if _candidate(q,v):possible.append((other,v))
        possible.sort(key=lambda p:(_keytime(p[1].get("date")),p[0]))
        prior=[];held=[];events=set();relations=set()
        for other,v in possible:
            verdict=self._compare(k,other)
            if verdict["same_event"]=="no":continue
            if verdict["same_event"]=="unknown" or verdict["relation"]=="unknown":
                held.append("peer_identity_or_order_unknown");continue
            accepted={x["event_id"] for x in rows[other] if x.get("state")=="accepted" and x.get("event_id")}
            if verdict["earlier_id"]==q["id"]:
                # When the later story has already become an event, do not
                # incorrectly use this older story as a new event or progression.
                if accepted:held.append("peer_later_already_published")
                continue
            prior.append(other)
            if not accepted:
                held.append("peer_prior_unresolved");continue
            if len(accepted)!=1:
                held.append("peer_prior_multiple_events");continue
            events.update(accepted);relations.add(verdict["relation"])
        result["prior_body_keys"]=prior
        if held:
            result["reason"]=held[0];return result
        if len(events)>1 or len(relations)>1:
            result["reason"]="peer_prior_ambiguous";return result
        if events:
            event_id=next(iter(events));relation=next(iter(relations))
            if answer.get("case_id") and answer["case_id"]!=event_id:
                result["reason"]="peer_case_conflict";return result
            result["required_event_id"]=event_id
            result["answer"].update(case_id=event_id,link="existing_case",
                 route="continuation_candidate" if relation=="changed" else "related_candidate",
                 progress=relation,source="sufficient")
        return result
