"""Dedicated, deterministic JMA intake lane. No AI, network, or publication.

The official message ID distinguishes fixed forecast products; verified XML
provides warning status, region and warning type. Ambiguous, severe changes,
corrections/cancellations, and observed disaster reports keep the AI route.
Original queue rows and immutable verified bodies remain retrievable.
"""
from collections import Counter,defaultdict
from hashlib import sha256
from urllib.parse import urlsplit
import json,re,unicodedata
from jma_edition import decode_compact,local,child,val
from source_first import time_of
from tracking_v1 import atomic_save

FEEDS={'jma_extra','jma_eqvol'}
WAITING={'waiting_body','ready','classified','review'}
# JMA official product catalogue: fixed ash forecast (VFVO53) vs eruption
# immediate/detailed forecasts VFVO54/55. Early weather prediction VPAW51:
# JMA technical bulletin 499. Neither product reports a new actual disaster.
ROUTINE={'VFVO53':'降灰予報（定時）','VPAW51':'早期天候情報'}
WARN_CODES={'VPWW53','VPWW54','VPWW55','VPWW56','VPWW57','VPWW58','VPWW59','VPWW60','VPWW61'}
DOWNGRADE='警報から注意報'
QUANTITY_ONLY='警報・注意報種別に変化無、量的予想事項等に変化有'
STATUSES={'発表','継続','解除','発表警報・注意報はなし',DOWNGRADE}
NO_WARNING='発表警報・注意報はなし'
PARSER_VERSION=27
# Seven exact original records manually reviewed against official XML; each
# contains only advisory states and no serious warning issuance/downgrade.
OPERATOR_ADVISORY_KEYS={
 'c3642b5b88a20fe117dd6d1d838f567d8ab99bac5f42001aa2ae84b37e76a37d',
 '5cfa550074c4951daab5d531cd4e859223c00dd257713312b62ab40423f29e2d',
 '5bcbfe127c295309e32d8235f8807345c30f24333046efccdfec6b2d9692b788',
 '7ebdc30a738c94a72eb511e8fe9b5c4e7d622348eb4d1ef88b882b4153f287fa',
 'e1ae36a0ebba7352fbffc8f03200625163e2defcf639cf5d2b8baa5850b737f6',
 '78ad2197cf5257c7650fc9a94661b3e580846ebf9aa7f459eef98ed944a660c3',
 '79a56dc85bd6d0f7372b13c628fb180f713704bf3d0f38fa825522e1124e8fd1',
}

def product(feed,url):
    if feed not in FEEDS or not isinstance(url,str):return None
    try:u=urlsplit(url)
    except ValueError:return None
    if (u.scheme,u.netloc)!=('https','www.data.jma.go.jp') or u.query or u.fragment:return None
    m=re.fullmatch(r'/developer/xml/data/(\d{14})_(\d+)_([A-Z]{4}\d{2})_(\d+)\.xml',u.path)
    return m[3] if m else None

def routine_row(row):
    code=product(row.get('feed'),row.get('url'))
    # Two independent official metadata fields, not a free-text guess.
    return row.get('publisher')=='気象庁' and code in ROUTINE and row.get('title')==ROUTINE[code] and time_of(row.get('date')) is not None

def roots(q):
    if q.get('body_kind')!='official_xml' or q.get('publisher')!='気象庁':return []
    blocks=re.findall(r'名前表=.*?\nXML=[^\n]+',q.get('body',''))
    try:return [decode_compact(x) for x in blocks]
    except (ValueError,IndexError,TypeError,KeyError):return []

def forecast_body(q):
    code=product(q.get('feed'),q.get('source_url'))
    if code not in ROUTINE or q.get('rss_title')!=ROUTINE[code]:return False
    rr=roots(q)
    return bool(rr) and all((c:=child(r,'Control')) is not None and (h:=child(r,'Head')) is not None and val(c,'Title')==ROUTINE[code] and val(c,'Status')=='通常' and val(h,'InfoType')=='発表' for r in rr)

# Conservative forecast-only rule: no observed data/status changes are
# discarded. JMA's old/new explanatory formats have typed sections; all
# narrative sentences must match explicit future/advisory language.
_FORECAST_FAMILIES={
 'VPFJ50':('府県気象情報','府県気象解説情報'),
 'VPFJ51':('府県気象情報','府県気象解説情報'),
 'VPCJ50':('地方気象情報','地方気象解説情報'),
 'VPCJ51':('地方気象情報','地方気象解説情報'),
 'VPZJ50':('全般気象情報','全般気象解説情報'),
 'VPZJ51':('全般気象情報','全般気象解説情報')}
_FUTURE_END=re.compile(r'(?:見込みです|見込まれます|でしょう|予想されます|おそれがあります|可能性があります|注意してください|警戒してください|留意してください|備えてください|安全確保に努めてください|注意が必要です|警戒が必要です|発表する予定です|予想される[^。]*多い所で[,、]?|予想される[^。]*[（(]多い所[）)])$')
_NOT_FORECAST=re.compile(r'実況|観測|実測|記録|現在|すでに|既に|発生しました|発生した|発生して|被害が発生|被害が出|被害を確認|警報を発表しました|警報を発表して|警報が発表|発表された|発表されました|警報を解除|解除され|発令|避難指示|負傷者|けが人|死者|浸水した|浸水して|冠水した|冠水して|通行止めとな|運休とな|停電が発生')
_SECTION={'気象概況','防災事項','補足事項','雪の予想','雨の予想','風の予想','波の予想','高潮の予想','潮位の予想','気温の予想'}
_TABLE=re.compile(r'^[^0-9。]{1,50}\s+[0-9]+(?:\.[0-9]+)?\s*(?:センチ|ミリ|メートル|度|ヘクトパスカル|メートル毎秒|メートル/秒)(?:\s+うねりを伴う)?$')

# Exact routine wording observed in both officially paired formats. A
# forecast bulletin's own termination is not an observed disaster ending or
# warning cancellation; no actual warning release may pass this rule.
_FORECAST_LABEL=re.compile(r'^(?:(?:[0-9]{1,2}日に|[0-9]{1,2}日から[0-9]{1,2}日にかけて))?予想される波の高さ$')
_WIND_FORECAST_LABEL=re.compile(r'^(?:(?:[0-9]{1,2}日に|[0-9]{1,2}日から[0-9]{1,2}日にかけて))?予想される(?:風向・)?最大風速\(最大瞬間風速\)$')
_WIND_FORECAST_TABLE=re.compile(r'^[^0-9。]{1,50}\s+[0-9]+(?:\.[0-9]+)?\s*メートル(?:毎秒|/秒)?\s*\([0-9]+(?:\.[0-9]+)?\s*メートル(?:毎秒|/秒)?\)$')
_FORECAST_RISK_END=re.compile(r'^(?:[^。]{1,24}では、)?(?:落雷や竜巻などの激しい突風|落雷|竜巻などの激しい突風|大雪|高波|大雨)のおそれはなくなりました$')
_FORECAST_HANDOVER=re.compile(r'^この情報は、?「[^」]{1,90}気象(?:解説)?情報[^」]{0,60}」を引き継ぐものです$')
_TIDE_HEIGHT_LABEL=re.compile(r'^(?:[0-9]{1,2}日に)?予想される最高潮位$')
_TIDE_TIME_LABEL=re.compile(r'^(?:(?:[0-9]{1,2}月)?[0-9]{1,2}日に)?予想される満潮時刻$')
_TIDE_HEIGHT_TABLE=re.compile(r'^[^0-9。]{1,40}\s+標高\s+-?[0-9]+(?:\.[0-9]+)?メートル$')
_TIDE_TIME_TABLE=re.compile(r'^[^0-9。]{1,40}\s+(?:[01]?[0-9]|2[0-3])時[0-5][0-9]分(?:\s+(?:[01]?[0-9]|2[0-3])時[0-5][0-9]分)?$')
_MOUNTAIN_DEFINITION=re.compile(r'^(?:\(山地は|※山地:)標高[0-9]{2,4}メートルを超える地域\)?$')
_ROUTINE_FORECAST_REFERENCE='市町村毎の早期注意情報(警報級の可能性)、警報・注意報などの詳細については、気象庁ホームページをご覧ください'
_FORECAST_LIMIT=re.compile(r'^(?:「[^」]{1,90}気象(?:解説)?情報[^」]{0,60}」は、本号限りです|これで、?「?[^」]{1,90}気象(?:解説)?情報[^」]{0,60}」?(?:は|を)終了します|[^。]{1,90}気象(?:解説)?情報\([^。]{1,30}\)はこれで終了します)$')
_SNOW_AREA_TABLE=re.compile(r'^[^0-9。]{1,35}\(標高[0-9]{2,4}メートル以上\)\s+[0-9]{1,3}センチ$')
_SNOW_TABLE_SCOPE=re.compile(r'^[0-9]{1,3}センチ以上を予想する地域を記載しています$')
_TRAVEL_ADVICE=re.compile(r'^(?:(?:なお|また)、)?(?:雪による交通機関への影響|交通機関の乱れなど)が予想されますので、?時間に余裕を(?:持った|もった)行動を心がけてください$')
_COMPOUND_RISK_LOWER=re.compile(r'^(?:[^。]{1,20}では、)?落雷や竜巻などの激しい突風が発生するおそれはなくなり、警報級の大雨となる可能性は低くなりました$')
_FORECAST_RISK_LOWER=re.compile(r'^(?:[^。]{1,20}では、?)?警報級の(?:大雪|大雨|高波|高潮|暴風|暴風雪)となる可能性は低くなりました$')
def _forecast_only_clause(x):
    return bool(_FUTURE_END.search(x) or _FORECAST_LABEL.fullmatch(x) or _WIND_FORECAST_LABEL.fullmatch(x) or _FORECAST_RISK_END.fullmatch(x) or _FORECAST_RISK_LOWER.fullmatch(x) or _COMPOUND_RISK_LOWER.fullmatch(x) or _FORECAST_HANDOVER.fullmatch(x) or x in ('年末の移動時期と重なります','これで情報を終了します','この情報は本号限りです','交通機関などは積雪や路面凍結に対する備えが必要です'))

# Ordinary synoptic motion is background for predictions, not an observed
# local incident or measured impact. Keep the original weather explanation.
_SYNOPTIC_MOTION=re.compile(r'^(?:また、)?(?:前線を伴った|前線を伴う)?(?:別の)?(?:低気圧が[^。0-9]{1,24}にあって、?|低気圧は[^。0-9]{1,24}を|[^。0-9]{1,18}には低気圧があって|低気圧が前線を伴って、?[^。0-9]{1,18}を)(?:発達しながら)?(?:北北東|東北東|北東|北西|南東|南西|北|東|西|南)(?:より)?(?:へ|に)進んでいます$')
_FUTURE_LOW_PRESSURE=re.compile(r'今後、(?:別の)?低気圧が[^。0-9]{1,20}で発生して、')
# Explicit forecast time-to-formation and subsequent path in the same
# conditional clause; do not allow actual '発生して' incident narratives.
_DATED_FUTURE_PRESSURE=re.compile(r'(?m)(?:^|(?<=[。\n]))[0-9]{1,2}日(?:夜|朝|昼|夕方|明け方)までに東海道沖に低気圧が発生して(?=(?:北北東|東北東|北東|北西|南東|南西|北|東|西|南)へ進み、[0-9]{1,2}日(?:はじめ|明け方|朝|昼前|夕方|夜)にかけて伊豆諸島付近を通過する見込みです(?:。|$))')
_SYNOPTIC_FORMED_PRESSURE=re.compile(r'(?m)(?:^|(?<=[。\n]))[0-9]{1,2}日(?:夜|朝|昼|夕方|明け方)に対馬海峡(?:で|に)発生した低気圧が、[0-9]{1,2}日にかけて九州北部地方(?:へ|に)進む見込みです(?=。|$)')
def _forecast_text_blocked(text):
    # These exact constructions describe forecast assumptions, not a
    # presently observed impact. Other uses of 現在/発生して remain blocked.
    text=unicodedata.normalize('NFKC',text or '')
    text=text.replace('現在の予想以上','予想以上')
    text=_FUTURE_LOW_PRESSURE.sub('今後、低気圧が発生する予想で、',text)
    text=_DATED_FUTURE_PRESSURE.sub(lambda m:m[0].replace('発生して','発生する予想で、'),text)
    text=_SYNOPTIC_FORMED_PRESSURE.sub(lambda m:m[0].replace('発生した低気圧','形成された低気圧'),text)
    return bool(_NOT_FORECAST.search(text))
# Qualitative present marine conditions from the official forecast report
# are not measurements or confirmed damage. Keep these exact present facts
# separately as machine-tracked weather context, never as future-only text.
_MARINE_CONTEXT={
 '宮古島地方気象台':(re.compile(r'^宮古島地方では、?北の風が強く、沿岸の海域ではうねりを伴いしけています$'),re.compile(r'^宮古島地方では、大陸の高気圧の張り出しに伴い、気圧の傾きが大きくなっています$')),
 '沖縄気象台':(re.compile(r'^沖縄(?:本島)?地方では、大陸の高気圧の張り出しに伴い、?気圧の傾きが大きくなっています$'),re.compile(r'^沖縄本島地方の沿岸の海域では、しけています$'),re.compile(r'^沿岸の海域は、沖縄本島地方と先島諸島ではしけており、大東島地方では波が高く、[0-9]{1,2}日は次第にしけるでしょう$'),re.compile(r'^沿岸の海域では、沖縄本島地方と大東島地方は波が高く、先島諸島ではうねりを伴いしけています$'),re.compile(r'^沖縄本島地方の沿岸の海域では、うねりを伴いしけています$')),
}
def _marine_context_clause(x,office,section):
    return section in ('','気象概況','防災事項') and any(p.fullmatch(x) for p in _MARINE_CONTEXT.get(office,()))

_ATMOSPHERIC_CONTEXT={'沖縄気象台':(re.compile(r'^沖縄本島地方では、前線の影響で大気の状態が非常に不安定となっています$'),re.compile(r'^沖縄本島地方では、激しい雨の降っている所があります$'))}
def _atmospheric_context_clause(x,office,section):
    return section in ('','気象概況','防災事項') and any(p.fullmatch(x) for p in _ATMOSPHERIC_CONTEXT.get(office,()))

def _forecast_narrative(text,section='',marine_office=None,atmospheric_office=None):
    text=unicodedata.normalize('NFKC',text or '').strip()
    text=re.sub(r'山地、平地ともに\s*\n\s*大雪となるおそれがあります', '山地、平地ともに大雪となるおそれがあります',text)
    if not text or _forecast_text_blocked(text):return False
    clauses=[x.strip() for x in re.split(r'[。\n]+',text) if x.strip()]
    return bool(clauses) and all(_forecast_only_clause(x) or (marine_office and _marine_context_clause(x,marine_office,section)) or (atmospheric_office and _atmospheric_context_clause(x,atmospheric_office,section)) or
        (section=='気象概況' and (_SYNOPTIC_MOTION.fullmatch(x) or x=='前線が南西諸島付近から日本の南にのび、前線上の低気圧が日本の南と南西諸島付近にあって、ともに東北東に進んでいます' or re.fullmatch(r'発達した雨雲は、[^。0-9]{1,20}の(?:東|西|南|北)海上に遠ざかっています',x))) or
        (section=='防災事項' and (_TRAVEL_ADVICE.fullmatch(x) or x=='注意事項:積雪や路面凍結による交通障害、農作物や農業施設の管理')) or
        (section=='補足事項' and (x==_ROUTINE_FORECAST_REFERENCE or _FORECAST_LIMIT.fullmatch(x) or x=='今後、注意報級または警報級の可能性を見込む場合は発表します')) or
        (section in ('雪の予想','予想') and (_MOUNTAIN_DEFINITION.fullmatch(x) or _SNOW_TABLE_SCOPE.fullmatch(x) or re.fullmatch(r'※山地は標高[0-9]{2,4}メートル以上の地域です',x))) or
        (section=='潮位の予想' and (_TIDE_HEIGHT_LABEL.fullmatch(x) or _TIDE_TIME_LABEL.fullmatch(x))) for x in clauses)

# Two independently reviewed historical operating-standard notices. A
# new notice, changed text, different office or absent earlier body is not
# silently treated as routine. Both full paired source editions must agree.
_HISTORICAL_FORECAST_NOTES={
 '甲府地方気象台':'c6c15b22b9a7b84470a92846d0b67e3640fbf8fbdf87f9046ad406f7869253bc',
 '銚子地方気象台':'bafdf75ab090e0d4e99f21afef0d15b4e875744b369a65916addccf08c0a7281',
 '長野地方気象台':'60d1684d33b801f96e23904938a418e528e00e825efcb7aebb750674bf048510',
 '金沢地方気象台':'f28ad1292036a58ae32274b6096a7e49c5f432e70bcd90a3bf5ff32c7f046847',
 '鹿児島地方気象台':'2fc655c3d3d9840b63369d738126edb113d546da6711c7e90e4ce8d13ffb3102'}
_NOTICE_HEADING=re.compile(r'^\[お知らせ\]\s*$',re.M)
def forecast_threshold_notice(q):
    if not q or q.get('feed')!='jma_extra' or product(q.get('feed'),q.get('source_url')) not in _FORECAST_FAMILIES:return None
    rr=roots(q)
    if len(rr)!=2:return None
    notes=[];titles=[]
    for r in rr:
        c,h,b=(child(r,k) for k in ('Control','Head','Body'))
        if any(x is None for x in (c,h,b)) or val(c,'Status')!='通常' or val(h,'InfoType')!='発表':return None
        office=val(c,'PublishingOffice');stamp=val(h,'ReportDateTime')
        if office not in _HISTORICAL_FORECAST_NOTES or not time_of(stamp):return None
        title=val(c,'Title');titles.append(title)
        text=''
        if title in ('府県気象情報','地方気象情報','全般気象情報'):
            comment=child(b,'Comment')
            if comment is None:return None
            raw=unicodedata.normalize('NFKC',val(comment,'Text'))
            pieces=_NOTICE_HEADING.split(raw)
            if len(pieces)!=2:return None
            text=pieces[1].strip()
        else:
            candidates=[]
            for info in b:
                if info.get('type')!='付加情報':continue
                for n in info.iter():
                    if val(n,'Type')=='お知らせ':
                        candidates += [unicodedata.normalize('NFKC',(x.text or '').strip()) for x in n if local(x)=='Text']
            if len(candidates)!=1:return None
            text=candidates[0]
        if sha256(text.encode()).hexdigest()!=_HISTORICAL_FORECAST_NOTES[office]:return None
        notes.append((office,stamp,text))
    if notes[0]!=notes[1] or set(titles)!=set(_FORECAST_FAMILIES[product(q.get('feed'),q.get('source_url'))]):return None
    return notes[0]

def _tide_forecast_closure(q):
    # Exact paired product text: the information series ends, but its
    # explicit future coastal inundation risk remains. Not a warning release.
    code=product(q.get('feed'),q.get('source_url'))
    if code not in ('VPFJ50','VPFJ51') or len(roots(q))!=2:return False
    identity=[];sections=[]
    for r in roots(q):
        c,h,b=(child(r,x) for x in ('Control','Head','Body'))
        if any(x is None for x in (c,h,b)) or val(c,'Status')!='通常' or val(h,'InfoType')!='発表':return False
        stamp=val(h,'ReportDateTime');office=val(c,'PublishingOffice');head=child(h,'Headline')
        title=val(c,'Title');text=unicodedata.normalize('NFKC',val(head,'Text')) if head is not None else ''
        if not office or not time_of(stamp) or _forecast_text_blocked(text):return False
        m=re.fullmatch(r'([一-龯]{2,12}県)の沿岸では、(?:[0-9]{1,2}日頃|[0-9]{1,2}日から[0-9]{1,2}日)にかけて、?潮位上昇による海岸や河口付近の低い土地への浸水や冠水のおそれがあります。',text)
        if not m:return False
        area=m[1];expected=('海岸や河口付近の低い土地への浸水や冠水に注意してください。','今後発表する時系列情報に留意してください。\n'+area+'気象解説情報(高い潮位)はこれで終了します。')
        if title=='府県気象情報':
            if val(h,'InfoKind')!='同一現象用平文情報' or any(local(x) not in ('Notice','Comment') for x in b):return False
            notice=child(b,'Notice');comment=child(b,'Comment')
            if notice is not None and ((notice.text or '').strip() or len(notice)):return False
            if comment is None or any(local(x)!='Text' for x in comment):return False
            raw=unicodedata.normalize('NFKC',val(comment,'Text')).strip();parts=re.split(r'\n\s*\[補足事項\]\s*\n',raw)
            if len(parts)!=2 or not parts[0].startswith('[防災事項]'):return False
            actual=(parts[0][len('[防災事項]'):].strip(),parts[1].strip())
        elif title=='府県気象解説情報':
            if val(h,'InfoKind')!='気象解説情報' or len(b)!=2 or any(local(x)!='MeteorologicalInfos' for x in b):return False
            blocks={}
            for x in b:
                if x.get('type') not in ('防災事項','付加情報') or x.get('type') in blocks or any(local(n) not in ('MeteorologicalInfos','MeteorologicalInfo','DateTime','Item','Kind','Property','Type','Text') for n in x.iter()):return False
                vals=[unicodedata.normalize('NFKC',(n.text or '').strip()) for n in x.iter() if local(n)=='Text']
                if len(vals)!=1:return False
                blocks[x.get('type')]=vals[0]
            actual=(blocks.get('防災事項'),blocks.get('付加情報'))
        else:return False
        if actual!=expected and actual!=(expected[0],'今後発表する時系列情報に留意してください。\nこれで、「'+area+'気象解説情報(高い潮位)」は終了します。'):return False
        identity.append((office,stamp,text));sections.append(title)
    return identity[0]==identity[1] and set(sections)=={'府県気象情報','府県気象解説情報'}

def forecast_explanation_only(q,repeated_notice=None,marine_office=None,atmospheric_office=None):
    code=product(q.get('feed'),q.get('source_url'))
    if q.get('feed')!='jma_extra' or code not in _FORECAST_FAMILIES:return False
    if not repeated_notice and _tide_forecast_closure(q):return True
    titles=_FORECAST_FAMILIES[code];rr=roots(q)
    note=forecast_threshold_notice(q) if repeated_notice else None
    if repeated_notice and (not note or note!=repeated_notice):return False
    if not rr:return False
    for r in rr:
        c,h,b=(child(r,k) for k in ('Control','Head','Body'))
        if any(x is None for x in (c,h,b)) or val(c,'Title') not in titles or val(c,'Status')!='通常' or val(h,'InfoType')!='発表':return False
        headline=child(h,'Headline')
        if headline is None or not _forecast_narrative(val(headline,'Text'),marine_office=marine_office,atmospheric_office=atmospheric_office):return False
        title=val(c,'Title')
        if title==titles[0]:
            if val(h,'InfoKind')!='同一現象用平文情報' or any(local(x) not in ('Notice','Comment') for x in b):return False
            notice=child(b,'Notice');comment=child(b,'Comment')
            if notice is not None and ((notice.text or '').strip() or len(notice)):return False
            if comment is None or any(local(x)!='Text' for x in comment):return False
            raw=val(comment,'Text');section='';forecast_seen=False;tide_table=''
            raw=re.sub(r'山地、平地ともに\s*\n\s*大雪となるおそれがあります','山地、平地ともに大雪となるおそれがあります',raw)
            if note:raw=_NOTICE_HEADING.split(unicodedata.normalize('NFKC',raw))[0]
            if not raw or _forecast_text_blocked(raw):return False
            for line in unicodedata.normalize('NFKC',raw).splitlines():
                line=line.strip()
                if not line:continue
                if line.startswith('[') and line.endswith(']'):
                    section=line[1:-1];tide_table=''
                    if section not in _SECTION:return False
                    if section.endswith('の予想'):forecast_seen=True
                elif section=='潮位の予想':
                    if _TIDE_HEIGHT_LABEL.fullmatch(line):tide_table='height'
                    elif _TIDE_TIME_LABEL.fullmatch(line):tide_table='time'
                    elif tide_table=='height' and _TIDE_HEIGHT_TABLE.fullmatch(line):continue
                    elif tide_table=='time' and (_TIDE_TIME_TABLE.fullmatch(line) or re.fullmatch(r'[一-龯ぁ-んァ-ヶー・]{2,20}地方',line)):continue
                    elif not _forecast_narrative(line,section,marine_office,atmospheric_office):return False
                elif section.endswith('の予想') and _TABLE.fullmatch(line):continue
                elif section=='風の予想' and _WIND_FORECAST_TABLE.fullmatch(line):continue
                elif section=='雪の予想' and _SNOW_AREA_TABLE.fullmatch(line):continue
                elif not section or not _forecast_narrative(line,section,marine_office,atmospheric_office):return False
            if not forecast_seen and not (section and ('の見込み' in raw or '見込みです' in raw or 'おそれ' in raw or 'でしょう。' in raw) and _forecast_narrative(val(headline,'Text'),marine_office=marine_office,atmospheric_office=atmospheric_office)):return False
        else:
            if val(h,'InfoKind')!='気象解説情報':return False
            meteor=[x for x in b if local(x)=='MeteorologicalInfos']
            if not meteor or len(meteor)!=len(b):return False
            if any(x.get('type') not in ('概況','予想','防災事項','付加情報') for x in meteor) or not any(x.get('type') in ('予想','概況') for x in meteor):return False
            if any(re.search(r'Observation|Actual|Warning',local(x),re.I) for x in b.iter()):return False
            types=[(x.text or '').strip() for x in b.iter() if local(x)=='Type']
            if not types or any(x not in _SECTION and not (note and x=='お知らせ') for x in types):return False
            texts=[]
            for info in meteor:
                section={'概況':'気象概況','防災事項':'防災事項','付加情報':'補足事項'}.get(info.get('type'),'')
                for node in info.iter():
                    ns=[n for n in node if local(n)=='Text' and (n.text or '').strip()]
                    if not ns:continue
                    local_section=val(node,'Type') or section
                    for n in ns:
                        if note and local_section=='お知らせ' and unicodedata.normalize('NFKC',(n.text or '').strip())==note[2]:continue
                        texts.append(((n.text or '').strip(),local_section))
            if not texts or any(not _forecast_narrative(x,section,marine_office,atmospheric_office) for x,section in texts):return False
            if not any(x.get('type')=='予想' for x in meteor) and not any('見込みです' in x or 'おそれ' in x or 'でしょう。' in x for x,_ in texts):return False
    return True

def _qualitative_forecast_context(q,mode):
    # Both independent official format editions must contain identical
    # qualitative context after only normalizing the optional comma. All
    # other narrative and typed data still pass the existing strict forecast
    # proof; actual observations/impacts and new forms stay queued.
    rr=roots(q)
    if len(rr)!=2:return None
    context_map,matcher=(_MARINE_CONTEXT,_marine_context_clause) if mode=='qualitative_marine_context' else (_ATMOSPHERIC_CONTEXT,_atmospheric_context_clause)
    found=[]
    for r in rr:
        c,h,b=(child(r,x) for x in ('Control','Head','Body'))
        if any(x is None for x in (c,h,b)):return None
        office=val(c,'PublishingOffice');stamp=val(h,'ReportDateTime')
        if office not in context_map or not time_of(stamp):return None
        if q.get('source_url','').rsplit('_',1)[-1] not in ('471000.xml','473000.xml'):return None
        lines=[]
        head=child(h,'Headline')
        if head is not None:lines.append((val(head,'Text'),''))
        com=child(b,'Comment')
        if com is not None:
            section=''
            for x in unicodedata.normalize('NFKC',val(com,'Text')).splitlines():
                x=x.strip()
                if x.startswith('[') and x.endswith(']'):section=x[1:-1]
                elif x:lines.append((x,section))
        else:
            for n in b:
                section={'概況':'気象概況','防災事項':'防災事項'}.get(n.get('type'),'')
                for z in n.iter():
                    t=val(z,'Text')
                    if t:lines.append((t,val(z,'Type') or section))
        facts=set()
        for t,section in lines:
            for x in re.split(r'[。\n]+',unicodedata.normalize('NFKC',t)):
                x=x.strip()
                if matcher(x,office,section):facts.add(x.replace('宮古島地方では北','宮古島地方では、北'))
        if not facts:return None
        found.append((office,stamp,facts))
    if found[0]!=found[1]:return None
    office=found[0][0]
    if not forecast_explanation_only(q,marine_office=office if mode=='qualitative_marine_context' else None,atmospheric_office=office if mode=='qualitative_atmospheric_context' else None):return None
    return [{'office':office,'report_at':found[0][1],'kind':mode,'text':t} for t in sorted(found[0][2])]

def qualitative_marine_forecast_context(q):return _qualitative_forecast_context(q,'qualitative_marine_context')
def qualitative_atmospheric_forecast_context(q):return _qualitative_forecast_context(q,'qualitative_atmospheric_context')

# Observed snow values are NOT forecast-only. The reviewed offices
# have a matching old/new closure bulletin, no confirmed incident, and known
# station/value sets. The reviewed maxima are a safety guard for this
# private routing rule, not official warning thresholds. Larger/unseen
# values, new warnings, actual harm, and unknown text stay on the AI lane.
_SNOW_CONTEXT_OFFICES={
 '前橋地方気象台':('群馬県','100000',{'42121':('草津',28,25),'42046':('みなかみ町藤原',7,4)}),
 '宇都宮地方気象台':('栃木県','090000',{'41166':('奥日光中禅寺湖畔',29,27),'41116':('日光市土呂部',8,5),'41011':('那須高原',4,2),'41277':('宇都宮',4,3)}),
 '長野地方気象台':('長野県','200000',{'48216':('上田市菅平',36,35),'48331':('軽井沢',34,34),'48191':('大町',26,25),'48531':('木曽町開田高原',20,20),'48141':('白馬',19,18),'48061':('信濃町',16,15),'48491':('諏訪',16,15),'48156':('長野市箱清水',14,13),'48361':('松本市沢村',14,13),'48097':('小谷',12,11)})}
_SNOW_OBS_HEADER=re.compile(r'^([0-9]{1,2})日([0-9]{2})時現在の主な地点の実況・解析は以下のとおりです。$')
_SNOW_OBS_LINE=re.compile(r'^([^0-9。]{1,30})[ ]+([0-9]{1,3})センチ$')
_SNOW_OBS_KINDS={'24時間降雪量(アメダスによる速報値)':('SnowfallDepthPart','SnowfallDepth','24時間の降雪深さ',1),'積雪の深さ(アメダスによる速報値)':('SnowDepthPart','SnowDepth','積雪深',2)}
# The official paired regional closure is a finite reviewed exception.
# It includes real observations (not forecasts), but no reported disaster.
# Pin the full immutable body, including all narrative, status, and forecast
# fields, before preserving each typed measurement. Do not generalize to
# later regional reports or treat a forecast bulletin ending as warning lift.
_REGIONAL_SNOW_CLOSURE={
 '1de35af472d3fdcdda1c9b5c8982b1b324addf150512db578f765753cbeaa0e0':
 ('20261220210938','130000','CJPTK260038','7','2026-12-21T06:09:00+09:00',27)
}
def regional_snow_observation_context(q):
    if product(q.get('feed'),q.get('source_url')) not in ('VPCJ50','VPCJ51'):return None
    pin=_REGIONAL_SNOW_CLOSURE.get(sha256(q.get('body','').encode()).hexdigest())
    if not pin:return None
    issued,code,event,serial,stamp,count=pin
    urls={f'https://www.data.jma.go.jp/developer/xml/data/{issued}_0_VPCJ{x}_{code}.xml' for x in ('50','51')}
    if q.get('source_url') not in urls or set(q.get('source_refs',[]))!=urls:return None
    rr=roots(q)
    if len(rr)!=2:return None
    kinds=set();facts=[]
    for r in rr:
        c,h,b=(child(r,x) for x in ('Control','Head','Body'))
        if any(x is None for x in (c,h,b)) or val(c,'PublishingOffice')!='気象庁' or val(c,'Status')!='通常' or val(h,'InfoType')!='発表' or (val(h,'EventID'),val(h,'Serial'),val(h,'ReportDateTime'))!=(event,serial,stamp):return None
        kind=val(c,'Title');kinds.add(kind)
        if kind!='地方気象解説情報':continue
        blocks=[x for x in b if x.get('type')=='観測実況']
        if len(blocks)!=1:return None
        for item in blocks[0].iter():
            if local(item)!='Item':continue
            st=child(item,'Station')
            if st is None:continue
            k=child(item,'Kind');pr=child(k,'Property') if k is not None else None
            if pr is None or val(pr,'Type')!='雪の実況':return None
            part=next((x for x in pr if local(x) in ('SnowfallDepthPart','SnowDepthPart')),None)
            if part is None:return None
            elem=next((x for x in part if local(x) in ('SnowfallDepth','SnowDepth')),None)
            if elem is None or elem.get('unit')!='cm' or not re.fullmatch(r'[0-9]+',elem.text or ''):return None
            facts.append({'kind':'snow_observation_context','office':'気象庁','report_at':stamp,'observed_at':val(part,'Time'),'station':val(st,'Name'),'station_code':val(st,'Code'),'location':val(st,'Location'),'element':unicodedata.normalize('NFKC',elem.get('type','')),'value_cm':int(elem.text)})
    if kinds!={'地方気象情報','地方気象解説情報'} or len(facts)!=count:return None
    return facts

# Exact prefectural risk-lowered bulletins reviewed against both complete
# official forms. A caution about remaining snow is not confirmed harm;
# actual measured depths are preserved, never treated as future predictions.
_PREFECTURE_SNOW_CLOSURES={
 '51fcebef4b5c01538e2cda17b41726d77adccf5c0988e964f694c1ec2f811e03':('20261221005426','140000','横浜地方気象台','FJPTF260029','8','2026-12-21T09:54:00+09:00',0),
 '5f1493e1439b762517e4cb275f6e81c4c09593223b94933da118ff5e753ae033':('20261220212714','110000','熊谷地方気象台','FJPTC260024','7','2026-12-21T06:27:00+09:00',3),
 '972f573de55078d9453360f53111a0450b472fa3a98ebf35548915f6fa54269e':('20261220205412','080000','水戸地方気象台','FJPTD260021','6','2026-12-21T05:54:00+09:00',0),
 '09112c6c8975c57ac8dc5387a416ff6e8f94ff6ce6b196dee237a77381bc841c':('20261220202815','220000','静岡地方気象台','FJPGA260027','6','2026-12-21T05:28:00+09:00',1),
}
def reviewed_prefecture_snow_context(q):
    if product(q.get('feed'),q.get('source_url')) not in ('VPFJ50','VPFJ51'):return None
    pin=_PREFECTURE_SNOW_CLOSURES.get(sha256(q.get('body','').encode()).hexdigest())
    if not pin:return None
    issued,code,office,event,serial,stamp,count=pin
    refs={f'https://www.data.jma.go.jp/developer/xml/data/{issued}_0_VPFJ{x}_{code}.xml' for x in ('50','51')}
    if q.get('source_url') not in refs or set(q.get('source_refs',[]))!=refs:return None
    rr=roots(q)
    if len(rr)!=2:return None
    heads=[];kinds=set();facts=[]
    for r in rr:
        c,h,b=(child(r,x) for x in ('Control','Head','Body'))
        if any(x is None for x in (c,h,b)) or val(c,'PublishingOffice')!=office or val(c,'Status')!='通常' or val(h,'InfoType')!='発表' or (val(h,'EventID'),val(h,'Serial'),val(h,'ReportDateTime'))!=(event,serial,stamp):return None
        head=child(h,'Headline')
        if head is None:return None
        heads.append(val(head,'Text'));kind=val(c,'Title');kinds.add(kind)
        if kind!='府県気象解説情報':continue
        blocks=[x for x in b if x.get('type')=='観測実況']
        if len(blocks)!=(1 if count else 0):return None
        for block in blocks:
            for item in block.iter():
                if local(item)!='Item':continue
                st=child(item,'Station')
                if st is None:continue
                k=child(item,'Kind');pr=child(k,'Property') if k is not None else None
                if pr is None or val(pr,'Type')!='雪の実況':return None
                part=next((x for x in pr if local(x) in ('SnowfallDepthPart','SnowDepthPart')),None)
                if part is None:return None
                elem=next((x for x in part if local(x) in ('SnowfallDepth','SnowDepth')),None)
                when=val(part,'Time')
                if elem is None or elem.get('unit')!='cm' or not re.fullmatch(r'[0-9]+',elem.text or '') or not time_of(when):return None
                facts.append({'kind':'snow_observation_context','office':office,'report_at':stamp,'observed_at':when,'station':val(st,'Name'),'station_code':val(st,'Code'),'location':val(st,'Location'),'element':unicodedata.normalize('NFKC',elem.get('type','')),'value_cm':int(elem.text)})
    if kinds!={'府県気象情報','府県気象解説情報'} or len(facts)!=count or len(heads)!=2 or heads[0]!=heads[1] or not heads[0]:return None
    facts.append({'kind':'snow_advisory_context','office':office,'report_at':stamp,'official_event_id':event,'text':heads[0]})
    return facts

def snow_observation_context(q,repeated_notice=None):
    if product(q.get('feed'),q.get('source_url')) not in ('VPFJ50','VPFJ51'):return None
    rr=roots(q)
    if len(rr)!=2:return None
    norm=lambda v:unicodedata.normalize('NFKC',v or '').strip()
    plain=None;structured=None;identity=[]
    note=forecast_threshold_notice(q) if repeated_notice else None
    if repeated_notice and note!=repeated_notice:return None
    for r in rr:
        c,h,b=(child(r,x) for x in ('Control','Head','Body'))
        if any(x is None for x in (c,h,b)) or val(c,'Status')!='通常' or val(h,'InfoType')!='発表':return None
        office=val(c,'PublishingOffice');stamp=val(h,'ReportDateTime')
        if office not in _SNOW_CONTEXT_OFFICES or not time_of(stamp):return None
        area,code,stations=_SNOW_CONTEXT_OFFICES[office]
        if not q.get('source_url','').endswith('_'+code+'.xml'):return None
        title=val(c,'Title');event=val(h,'EventID');serial=val(h,'Serial')
        head=child(h,'Headline');headline=norm(val(head,'Text')) if head is not None else ''
        end_risk=area+'では、警報級の大雪となる可能性は低くなりました'
        if office=='長野地方気象台':
            if not note or not re.fullmatch(r'長野県の警報級の可能性は低くなりましたが、[0-9]{1,2}日明け方にかけて、引き続き大雪や路面の凍結による交通障害に注意してください。',headline):return None
        elif not (headline==end_risk+'。' or re.fullmatch(re.escape(end_risk)+r'が、[0-9]{1,2}日はなだれに注意してください。',headline)):return None
        if not event or not serial or norm(val(h,'Title'))!=area+'気象解説情報(大雪)':return None
        identity.append((office,stamp,event,serial,headline))
        if title=='府県気象情報':
            if plain is not None or val(h,'InfoKind')!='同一現象用平文情報' or any(local(x) not in ('Notice','Comment') for x in b):return None
            notice=child(b,'Notice');comment=child(b,'Comment')
            if (notice is not None and ((notice.text or '').strip() or len(notice))) or comment is None or [local(x) for x in comment]!=['Text']:return None
            sections={};section=None
            raw=norm(val(comment,'Text'))
            if note:raw=_NOTICE_HEADING.split(raw)[0]
            for line in raw.splitlines():
                line=line.strip()
                if not line:continue
                if line.startswith('[') and line.endswith(']'):
                    section=line[1:-1]
                    if section in sections or section not in ('気象概況','雪の実況','防災事項','補足事項'):return None
                    sections[section]=[]
                elif section is None:return None
                else:sections[section].append(line)
            if not all(k in sections for k in ('気象概況','雪の実況','補足事項')):return None
            obs=sections.pop('雪の実況');items=set();moment=None;kind=None
            for line in obs:
                if m:=_SNOW_OBS_HEADER.fullmatch(line):
                    moment=(int(m[1]),int(m[2]));kind=None
                elif line in _SNOW_OBS_KINDS and moment is not None and kind is None:kind=line
                elif (m:=_SNOW_OBS_LINE.fullmatch(line)) and kind:
                    rec=(moment,kind,m[1].strip(),int(m[2]))
                    if rec in items:return None
                    items.add(rec)
                else:return None
            plain=(sections,items)
        elif title=='府県気象解説情報':
            if structured is not None or val(h,'InfoKind')!='気象解説情報':return None
            sections={};items={};obs_seen=False
            mapping={'概況':'気象概況','防災事項':'防災事項','付加情報':'補足事項'}
            allowed={'MeteorologicalInfos','MeteorologicalInfo','DateTime','Item','Kind','Property','Type','Text','SnowfallDepthPart','SnowfallDepth','Sentence','Time','Station','Name','Code','Location','SnowDepthPart','SnowDepth'}
            for info in b:
                typ=info.get('type')
                if local(info)!='MeteorologicalInfos' or any(local(n) not in allowed for n in info.iter()):return None
                if typ in mapping:
                    sec=mapping[typ]
                    if sec in sections or any(local(n) in ('Station','SnowfallDepthPart','SnowDepthPart') for n in info.iter()):return None
                    props=[n for n in info.iter() if local(n)=='Property']
                    if note and typ=='付加情報':
                        notices=[n for n in props if val(n,'Type')=='お知らせ']
                        if len(notices)!=1 or [local(n) for n in notices[0]]!=['Type','Text'] or norm(val(notices[0],'Text'))!=note[2]:return None
                        props=[n for n in props if n not in notices]
                    if len(props)!=1 or val(props[0],'Type')!=sec or [local(n) for n in props[0]]!=['Type','Text']:return None
                    sections[sec]=[x.strip() for x in norm(val(props[0],'Text')).splitlines() if x.strip()]
                    continue
                if typ!='観測実況' or obs_seen:return None
                obs_seen=True
                for m in info:
                    if local(m)!='MeteorologicalInfo' or val(m,'DateTime')!=stamp:return None
                    records=[x for x in m if local(x)=='Item']
                    if len(records)<3 or any(local(x) not in ('DateTime','Item') for x in m):return None
                    def prop(item):
                        k=child(item,'Kind')
                        return child(k,'Property') if k is not None else None
                    first=prop(records[0]);tail=prop(records[-1])
                    if first is None or tail is None or val(first,'Type')!='雪の実況' or val(tail,'Type')!='雪の実況' or [local(x) for x in first]!=['Type','Text','Text'] or [local(x) for x in tail]!=['Type','Text']:return None
                    header,kind=(norm(x.text) for x in first if local(x)=='Text')
                    match=_SNOW_OBS_HEADER.fullmatch(header)
                    if not match or kind not in _SNOW_OBS_KINDS or norm(val(tail,'Text')) or any(child(x,'Station') is not None for x in (records[0],records[-1])):return None
                    moment=(int(match[1]),int(match[2]))
                    partname,elementname,elementtype,limitidx=_SNOW_OBS_KINDS[kind]
                    for rec in records[1:-1]:
                        pr=prop(rec);station=child(rec,'Station')
                        if pr is None or station is None or val(pr,'Type')!='雪の実況' or [local(x) for x in pr]!=['Type',partname] or [local(x) for x in rec]!=['Kind','Station'] or [local(x) for x in station]!=['Name','Code','Location']:return None
                        part=child(pr,partname);elem=child(part,elementname)
                        if elem is None or [local(x) for x in part]!=['Sentence',elementname,'Time'] or elem.get('unit')!='cm' or norm(elem.get('type'))!=elementtype or not re.fullmatch(r'[0-9]{1,3}',norm(elem.text)):return None
                        v=int(norm(elem.text));name=val(station,'Name');stationcode=val(station,'Code');when=val(part,'Time');dt=time_of(when)
                        tm=re.search(r'T([0-9]{2}):00:00\+09:00$',when)
                        if not dt or not tm or int(when[8:10])!=moment[0] or int(tm[1])!=moment[1] or not 0<=(time_of(stamp)-dt).total_seconds()<3600:return None
                        if stationcode not in stations or name!=stations[stationcode][0] or v>stations[stationcode][limitidx] or val(station,'Location')!=area or child(station,'Code').get('type')!='アメダス地点番号':return None
                        if norm(val(part,'Sentence'))!=str(v)+'センチ' or norm(elem.get('description'))!=str(v)+'センチ':return None
                        k=(moment,kind,name,v)
                        if k in items:return None
                        items[k]={'kind':'snow_observation_context','office':office,'report_at':stamp,'observed_at':when,'station':name,'station_code':stationcode,'element':elementtype,'value_cm':v}
            structured=(sections,items)
        else:return None
    if len(identity)!=2 or identity[0]!=identity[1] or not plain or not structured or not plain[1] or plain[0]!=structured[0] or plain[1]!=set(structured[1]):return None
    sec=plain[0];area=_SNOW_CONTEXT_OFFICES[identity[0][0]][0]
    if not all(k in sec for k in ('気象概況','補足事項')) or not all(_forecast_narrative('\n'.join(t),k) for k,t in sec.items()):return None
    lowered=any(area+'では、警報級の大雪となる可能性は低くなりました。' in t for t in sec['気象概況']) or (area=='長野県' and any(re.fullmatch(r'長野県の警報級の可能性は低くなりましたが、[0-9]{1,2}日明け方にかけて、断続的に雪が降るでしょう。',t) for t in sec['気象概況']))
    if not lowered or sec['補足事項']!=['今後発表する防災気象情報に留意してください。','これで、「'+area+'気象解説情報(大雪)」は終了します。']:return None
    if {x[1] for x in plain[1]}!=set(_SNOW_OBS_KINDS):return None
    return [structured[1][k] for k in sorted(structured[1])]

# The JMA technical specification distinguishes forecast-risk notices from
# witnessed tornadoes. Only the exact non-witnessed form and its code 1,
# short validity and every recognised area/status are archived privately.
_TORNADO_AREA_TYPES={'竜巻注意情報（発表細分）','竜巻注意情報（一次細分区域等）','竜巻注意情報（市町村等をまとめた地域等）','竜巻注意情報（市町村等）'}
_TORNADO_CAUTION_TEXT={'空の様子に注意してください','雷や急な風の変化など積乱雲が近づく兆しがある場合には、頑丈な建物内に移動するなど、安全確保に努めてください','落雷、ひょう、急な強い雨にも注意してください'}
def tornado_risk_only(q):
    if q.get('feed')!='jma_extra' or product(q.get('feed'),q.get('source_url')) not in ('VPHW50','VPHW51') or q.get('rss_title') not in ('竜巻注意情報','竜巻注意情報（目撃情報付き）'):return None
    rr=roots(q)
    if not rr:return None
    facts=[]
    for r in rr:
        c,h,b=(child(r,k) for k in ('Control','Head','Body'))
        if any(x is None for x in (c,h,b)) or val(c,'Title')!=q.get('rss_title') or val(c,'Status')!='通常' or val(h,'InfoKind')!='竜巻注意情報' or val(h,'InfoType')!='発表':return None
        if not re.fullmatch(r'.{0,32}(?:竜巻注意情報|気象防災速報[（(]竜巻注意[）)])',val(h,'Title')):return None
        office=val(c,'PublishingOffice');stamp=val(h,'ReportDateTime');valid=val(h,'ValidDateTime')
        if not office or not time_of(stamp) or not time_of(valid) or not time_of(q.get('date')) or not 0<(time_of(valid)-time_of(stamp)).total_seconds()<=7200 or abs((time_of(q['date'])-time_of(stamp)).total_seconds())>180:return None
        he=child(h,'Headline');raw=unicodedata.normalize('NFKC',val(he,'Text') if he is not None else '')
        if re.search(r'目撃|発生した|発生しました|観測|被害|確認された',raw):return None
        clauses=[x.strip() for x in raw.split('。') if x.strip()]
        if not clauses or not re.fullmatch(r'.{1,100}は、竜巻などの激しい突風が発生しやすい気象状況になっています',clauses[0]) or any(x not in _TORNADO_CAUTION_TEXT for x in clauses[1:]):return None
        for k in h.iter():
            if local(k)=='Kind' and (val(k,'Name'),val(k,'Code')) not in (('竜巻注意情報','1'),('なし','0')):return None
        if not len(b) or any(local(w)!='Warning' or w.get('type') not in _TORNADO_AREA_TYPES for w in b):return None
        for w in b:
            for item in w:
                if local(item)!='Item' or any(local(n) not in ('Kind','Area') for n in item):return None
                area=child(item,'Area');kind=child(item,'Kind')
                if area is None or kind is None or sum(local(n)=='Kind' for n in item)!=1:return None
                name,code=val(area,'Name'),val(area,'Code');kn,kc,st=(val(kind,t) for t in ('Name','Code','Status'))
                if not name or not code.isdigit() or (kn,kc,st) not in (('竜巻注意情報','1','発表'),('なし','0','なし')) or any(local(n) not in ('Name','Code','Status') for n in kind):return None
                f={'office':office,'report_at':stamp,'valid_until':valid,'area_type':w.get('type'),'area_code':code,'area':name,'kind':kn,'kind_code':kc,'status':st,'phenomenon':'竜巻注意情報（発生予測）'}
                if st=='発表':f['track_key']=track_key(f)
                facts.append(f)
    if not facts or not any(f['status']=='発表' for f in facts):return None
    return list({json.dumps(f,ensure_ascii=False,sort_keys=True):f for f in facts}.values())

def phenomenon(name):
    # A level/category change must stay in the same exact region/phenomenon
    # timeline. Different hazards and regions never share the same key.
    n=unicodedata.normalize('NFKC',name)
    n=re.sub(r'^レベル[1-5][ 　]*','',n)
    return re.sub(r'(特別警報|危険警報|警報|注意報)(?=の|[（(]|$)','',n).strip() or n

def warning_facts(q):
    if q.get('feed')!='jma_extra' or product(q.get('feed'),q.get('source_url')) not in WARN_CODES:return None
    rr=roots(q)
    if not rr:return None
    facts=[];unknown=False
    for r in rr:
        c,h,b=(child(r,x) for x in ('Control','Head','Body'))
        if any(x is None for x in (c,h,b)) or val(c,'Status')!='通常' or val(h,'InfoType')!='発表':return None
        if not val(c,'Title').startswith(('気象警報・注意報','気象特別警報・警報・注意報')):return None
        office=val(c,'PublishingOffice');stamp=val(h,'ReportDateTime')
        if not office or not time_of(stamp):return None
        warnings=[w for w in b if local(w)=='Warning']
        if not warnings:return None
        for w in warnings:
            typ=w.get('type','')
            if not typ:return None
            for item in w:
                if local(item)!='Item':return None
                area=child(item,'Area')
                if area is None:return None
                region,code=val(area,'Name'),val(area,'Code')
                if not region or not code or not code.isdigit():return None
                kinds=[k for k in item if local(k)=='Kind']
                if not kinds:return None
                for k in kinds:
                    name,status,kcode=(val(k,x) for x in ('Name','Status','Code'))
                    if not status or status not in STATUSES:return None
                    if status==NO_WARNING:
                        # Explicit no-warning is archived as source fact; never
                        # infer a release or overwrite earlier individual alerts.
                        if kcode and not kcode.isdigit():return None
                    elif not name or not kcode or not kcode.isdigit() or not re.search(r'警報|注意報',name):return None
                    facts.append({'office':office,'report_at':stamp,'area_type':typ,'area_code':code,'area':region,'kind':name,'kind_code':kcode,'phenomenon':phenomenon(name) if status!=NO_WARNING else '', 'status':status,'change_status':val(item,'ChangeStatus')})
    if not facts:return None
    unique={json.dumps(v,sort_keys=True,ensure_ascii=False):v for v in facts}
    facts=list(unique.values())
    # An item with official change indicator but no explicit change anywhere
    # may be a new or changed format: keep AI rather than silently drop it.
    changes=any(f['status'] in ('発表','解除',DOWNGRADE) for f in facts)
    # Explicit quantity-only forecast updates do not change the warning kind.
    # Preserve the full report and its exact state without sending to AI.
    unknown=not changes and any('変化有' in f['change_status'] and f['change_status']!=QUANTITY_ONLY for f in facts)
    # Serious warning issue/release retained for AI; routine advisory changes
    # are recorded by exact area, phenomenon, kind and original report time.
    serious=any(f['status']==DOWNGRADE or (f['status'] in ('発表','解除') and '警報' in f['kind'] and '注意報' not in f['kind']) for f in facts)
    return facts,'ai' if unknown or serious else 'system'

# The source is a warning status report, not proof of new disaster damage.
# Only explicit downward transitions with no newly issued kind are eligible.
_TRANSITION_IMPACT=re.compile(r'被害が発生|被害が出|被害を確認|冠水した|冠水して|浸水した|浸水して|地震が発生|竜巻が発生|土砂災害が発生|負傷者|けが人|死者|避難指示が発令')
def parallel_warning_signature(q):
    """Exact same official issue and status facts, independent product editions.

    The longer H27 bulletin may add typed quantitative forecasts. Preserve
    its full body; only the same status-change adjudication is shared.
    """
    code=product(q.get('feed'),q.get('source_url'))
    if code not in ('VPWW53','VPWW54'):return None
    result=warning_facts(q)
    if not result or result[1]!='ai':return None
    rr=roots(q)
    if len(rr)!=1:return None
    r=rr[0];c,h,b=(child(r,x) for x in ('Control','Head','Body'))
    expected='気象特別警報・警報・注意報' if code=='VPWW53' else '気象警報・注意報（Ｈ２７）'
    if q.get('rss_title')!=expected or val(c,'Title')!=expected or val(h,'InfoKind')!='気象警報・注意報':return None
    if not time_of(q.get('date')) or abs((time_of(q['date'])-time_of(val(h,'ReportDateTime'))).total_seconds())>180:return None
    head=child(h,'Headline');notice=child(b,'Notice')
    if head is None or notice is None or len(notice):return None
    text=val(head,'Text');ntext=unicodedata.normalize('NFKC',(notice.text or '').strip())
    if not text or _TRANSITION_IMPACT.search(text):return None
    plain_notice=bool(re.fullmatch(r'\[危険警報・氾濫特別警報の発表状況\]\s*なし(?:\s*\[お知らせ\]\s*なし)?',ntext))
    # These exact historical threshold notices were verified
    # in both official status editions. The entire notice remains part of
    # the matching signature, and the canonical full body is never discarded.
    notice_digest=sha256(ntext.encode()).hexdigest()
    same_known_notice=(
        val(c,'PublishingOffice') in ('青森地方気象台','盛岡地方気象台') and notice_digest=='90251f1c6c1bf12342fa68a91f9506deebf19e7a7d999f56fbbe933abc231980'
        or val(c,'PublishingOffice')=='長野地方気象台' and notice_digest=='2276348bf26336cfd5aa2f222d940dbdc505327dfa950df2c9089a6d019e30fa'
        or val(c,'PublishingOffice')=='松江地方気象台' and notice_digest=='f86160caf7c793d65ee6d1971e58c77038cd3f594bd76d7cf5f656cfce026a2e'
        or val(c,'PublishingOffice')=='帯広測候所' and notice_digest=='53a2bafeb564145aaa5040fd6c22e6d3426f24db251879ebd6de32cb3734e828'
        or val(c,'PublishingOffice')=='鳥取地方気象台' and notice_digest=='ce507b02e6cc26664177eb3ff08e6cd75424c4ec3d9ab0f6c9a0b662f57b5d19'
        or val(c,'PublishingOffice')=='金沢地方気象台' and notice_digest=='f126810e83b1080dc1616ee2bfd7e7df53776c54abd4e60c836dd1e16671b14b'
        or val(c,'PublishingOffice')=='名瀬測候所' and notice_digest=='b7da83c2d24aabab04faf74d349e4dbbce8fdd7ff57f32e2eff583c5e047e237'
    )
    if not (plain_notice or same_known_notice):return None
    if any(local(n) not in ('Warning','Notice','MeteorologicalInfos') for n in b):return None
    if any(local(n)=='MeteorologicalInfos' and not (n.get('type') or '').startswith('量的予想時系列') for n in b):return None
    if any(local(n) in ('Observation','Observed','Actual') for n in b.iter()):return None
    if any((n.text or '').strip() and (local(n)=='Text' or local(n)=='Sentence' and (n.text or '').strip() not in ('以後も注意報級','以後も警報級','以後も注意報級未満')) for n in b.iter()):return None
    encoded=json.dumps(sorted(json.dumps(f,sort_keys=True,ensure_ascii=False) for f in result[0]),ensure_ascii=False)
    return (val(c,'PublishingOffice'),val(h,'ReportDateTime'),val(h,'Title'),text,ntext,sha256(encoded.encode()).hexdigest())

# R06 hazard-specific editions can duplicate the corresponding subset of
# the same VPWW53 issuance. Require exact coverage and known product pairs;
# preserve every supplementary original (including quantitative details).
_SPECIFIC_EDITION_COMMON={'Body','Warning','Item','Area','Name','Code','Kind','Status','ChangeStatus','Base','Local','AreaName','Property','Type','Significancy','SignificancyPart','LastKind','FullStatus','EditingMark'}
_SPECIFIC_EDITIONS={
 'VPWW58':('暴風','暴風（雪）',r'暴風|強風|風雪',{('暴風警報','05'),('強風注意報','15'),('暴風雪警報','02'),('風雪注意報','13')},{'WindDirection','WindDirectionPart','WindSpeed','WindSpeedPart'}),
 'VPWW59':('波浪','波浪',r'波浪|高波',{('波浪警報','07'),('波浪注意報','16')},{'WaveHeight','WaveHeightPart'}),
 'VPWW60':('大雪','大雪',r'大雪',{('大雪警報','06'),('大雪注意報','12')},{'SnowfallDepth','SnowfallDepthPart','Addition','Note'}),
}

def specific_warning_identity(q,specific):
    code=product(q.get('feed'),q.get('source_url'))
    if specific not in _SPECIFIC_EDITIONS or code not in ('VPWW53',specific):return None
    label,suffix,hazard,kinds,tags=_SPECIFIC_EDITIONS[specific]
    result=warning_facts(q)
    if not result or result[1]!='ai':return None
    rr=roots(q)
    if len(rr)!=1:return None
    r=rr[0];c,h,b=(child(r,x) for x in ('Control','Head','Body'))
    title=val(h,'Title');head=child(h,'Headline');headline=val(head,'Text') if head is not None else ''
    if not headline or _TRANSITION_IMPACT.search(headline):return None
    if not time_of(q.get('date')) or abs((time_of(q['date'])-time_of(val(h,'ReportDateTime'))).total_seconds())>180:return None
    if val(h,'InfoKind')!='気象警報・注意報' or val(h,'ReportDateTime')!=val(h,'TargetDateTime'):return None
    if code=='VPWW53':
        if not parallel_warning_signature(q) or not title.endswith('気象警報・注意報'):return None
        region=title[:-len('気象警報・注意報')]
        if any(re.search(hazard,f['kind']) and (f['kind'],f['kind_code']) not in kinds for f in result[0]):return None
    else:
        expected='気象警報・注意報（Ｒ０６）（'+label+'）';ending=suffix+'警報・注意報'
        if q.get('rss_title')!=expected or val(c,'Title')!=expected or not title.endswith(ending):return None
        region=title[:-len(ending)]
        if not all(local(n)=='Warning' for n in b):return None
        if any(local(n) not in _SPECIFIC_EDITION_COMMON|tags or _TRANSITION_IMPACT.search(n.text or '') for n in b.iter()):return None
        if any(f['status']!=NO_WARNING and (f['kind'],f['kind_code']) not in kinds for f in result[0]):return None
        if any((val(n,'Name'),val(n,'Code')) not in kinds for n in b.iter() if local(n)=='LastKind'):return None
        if any((n.text or '').strip()!='降雪による交通障害' for n in b.iter() if local(n)=='Note'):return None
    if not region:return None
    def area(f):return (f['area_type'],f['area_code'],f['area'])
    areas={area(f) for f in result[0]};facts={(*area(f),f['kind'],f['kind_code'],f['status']) for f in result[0] if (f['kind'],f['kind_code']) in kinds}
    if not facts:return None
    if code==specific:
        absent={area(f) for f in result[0] if f['status']==NO_WARNING};present={f[:3] for f in facts}
        if absent&present or (absent|present)!=areas:return None
    sig=sha256(json.dumps([sorted(areas),sorted(facts)],ensure_ascii=False).encode()).hexdigest()
    return (val(c,'PublishingOffice'),val(h,'ReportDateTime'),region,headline,sig)

def rain_specific_warning_signature(q):
    """Strict official R06 ordinary level-two/three rain status. This is
    not a general cross-edition equality predicate; a later fully verified
    downward source must cover the exact active area keys."""
    if not q or product(q.get('feed'),q.get('source_url'))!='VPWW55':return None
    result=warning_facts(q)
    if not result or result[1]!='ai':return None
    rr=roots(q)
    if len(rr)!=1:return None
    r=rr[0];c,h,b=(child(r,x) for x in ('Control','Head','Body'))
    title='気象警報・注意報（Ｒ０６）（大雨）'
    if q.get('rss_title')!=title or val(c,'Title')!=title or not val(h,'Title').endswith('大雨警報・注意報') or val(h,'InfoKind')!='気象警報・注意報' or val(h,'ReportDateTime')!=val(h,'TargetDateTime'):return None
    stamp=time_of(val(h,'ReportDateTime'))
    if not stamp or not time_of(q.get('date')) or abs((time_of(q['date'])-stamp).total_seconds())>180:return None
    allowed={('レベル２大雨注意報','10'),('レベル３大雨警報','03')}
    head=child(h,'Headline');text=val(head,'Text') if head is not None else ''
    if not text or _TRANSITION_IMPACT.search(text) or not all(local(n)=='Warning' for n in b):return None
    if any(local(n) not in _SPECIFIC_EDITION_COMMON or _TRANSITION_IMPACT.search(n.text or '') for n in b.iter()):return None
    if any(f['status']!=NO_WARNING and (f['kind'],f['kind_code']) not in allowed for f in result[0]) or any((val(n,'Name'),val(n,'Code')) not in allowed for n in b.iter() if local(n)=='LastKind'):return None
    return (val(c,'PublishingOffice'),val(h,'ReportDateTime'),sha256(json.dumps(sorted(json.dumps(f,sort_keys=True,ensure_ascii=False) for f in result[0]),ensure_ascii=False).encode()).hexdigest())

def wind_edition_identity(q):return specific_warning_identity(q,'VPWW58')

def historical_threshold_notice(q):
    """A narrow structural recognition of an existing earthquake-related
    threshold operation notice, not a new quake or changed threshold."""
    if not q or '暫定基準で運用しています。' not in q.get('body','') or not warning_facts(q):return None
    out=[]
    for r in roots(q):
        c,h,b=(child(r,k) for k in ('Control','Head','Body'))
        if any(x is None for x in (c,h,b)):return None
        notice=child(b,'Notice')
        if notice is None or len(notice):return None
        text=unicodedata.normalize('NFKC',(notice.text or '').strip())
        pat=r'\[危険警報・氾濫特別警報の発表状況\]\s*なし\s*\[お知らせ\]\s*令和[0-9]+年(?:[0-9]+月[0-9]+日に発生した[^。]{1,24}の地震で、揺れの大きかった[^。]{1,24}については、|[^。]{1,16}地震に伴い、揺れの大きかった[^。]{1,24}では、)土砂災害に関する警報等の発表基準について通常より引き下げた暫定基準で運用しています。'
        if not re.fullmatch(pat,text):return None
        office=val(c,'EditorialOffice');report=val(h,'ReportDateTime')
        if not office or not time_of(report):return None
        out.append((office,report,text))
    if not out or any(x!=out[0] for x in out):return None
    return out[0]

def warning_downward_transition(q,repeated_notice=None):
    result=warning_facts(q)
    if not result:return None
    facts,mode=result
    if mode!='ai' or any(f['status']=='発表' for f in facts):return None
    changes=[f for f in facts if f['status']==DOWNGRADE or f['status']=='解除' and '警報' in f['kind'] and '注意報' not in f['kind']]
    if not changes:return None
    # Reject any warning-kind change that isn't accounted for by an explicit
    # status in that exact office/geographical level/code group.
    groups=defaultdict(list)
    for f in facts:groups[(f['office'],f['report_at'],f['area_type'],f['area_code'])].append(f)
    for g in groups.values():
        if any('変化有' in f['change_status'] and f['change_status']!=QUANTITY_ONLY for f in g) and not any(f['status'] in ('解除',DOWNGRADE) for f in g):return None
    for r in roots(q):
        b=child(r,'Body')
        if b is None or any(local(n) not in ('Warning','Notice','MeteorologicalInfos') for n in b):return None
        for n in b:
            if local(n)!='Notice':continue
            t=unicodedata.normalize('NFKC',(n.text or '').strip())
            if len(n):return None
            if t and not re.fullmatch(r'\[危険警報・氾濫特別警報の発表状況\]\s*なし(?:\s*\[お知らせ\]\s*なし)?',t):
                if not repeated_notice or historical_threshold_notice(q)!=repeated_notice:return None
        if any(local(n)=='MeteorologicalInfos' and not (n.get('type') or '').startswith('量的予想時系列') for n in b):return None
        if any(local(n) in ('Observation','Actual','Observed') for n in b.iter()):return None
        if any(_TRANSITION_IMPACT.search((n.text or '').strip()) for n in r.iter() if local(n)=='Text'):return None
    return {'facts':facts,'changes':changes,'track_keys':sorted({track_key(f) for f in changes})}

def explicit_prior_wind_warning_keys(q):
    """Prior warning keys only when a hazard-specific original names LastKind.
    Wind warning and advisory names differ lexically; never guess a mapping
    from text or region alone. Existing stored track keys remain unchanged."""
    if not q or product(q.get('feed'),q.get('source_url'))!='VPWW58' or not specific_warning_identity(q,'VPWW58'):return set()
    detail=warning_downward_transition(q)
    if not detail:return set()
    rr=roots(q);r=rr[0];c,h,b=(child(r,x) for x in ('Control','Head','Body'))
    allowed={('風雪注意報','13'):('暴風雪警報','02'),('強風注意報','15'):('暴風警報','05')}
    keys=set();count=0
    for w in b:
        for item in w:
            area=child(item,'Area')
            for k in item:
                if local(k)!='Kind' or val(k,'Status')!=DOWNGRADE:continue
                count+=1
                previous=[(val(n,'Name'),val(n,'Code')) for n in k if local(n)=='LastKind']
                expected=allowed.get((val(k,'Name'),val(k,'Code')))
                if not expected or previous!=[expected] or area is None:return set()
                keys.add(track_key({'office':val(c,'PublishingOffice'),'area_type':w.get('type'),'area_code':val(area,'Code'),'phenomenon':phenomenon(expected[0])}))
    if not count or count!=len(keys) or count!=sum(f['status']==DOWNGRADE for f in detail['changes']):return set()
    return keys

def warning_secondary_expansion(q,repeated_notice=None):
    """A lower-area expansion of an existing ordinary prefectural warning.
    Never treat it as a new separate incident. Initial prefectural issuance,
    severe release, special alerts, impact narratives and unknown formats stay."""
    if not q or product(q.get('feed'),q.get('source_url')) not in ('VPWW53','VPWW54'):return None
    result=warning_facts(q)
    if not result:return None
    facts,mode=result
    if mode!='ai':return None
    serious=lambda f:'警報' in f['kind'] and '注意報' not in f['kind']
    if any(f['status']==DOWNGRADE or serious(f) and (f['status']=='解除' or '特別' in f['kind'] or '危険' in f['kind']) for f in facts):return None
    added=[f for f in facts if serious(f) and f['status']=='発表']
    if not added:return None
    tops=[f for f in facts if '府県予報区等' in f['area_type'] and serious(f)]
    if not tops or any(f['status']!='継続' or f['change_status'] not in ('',QUANTITY_ONLY) and '変化有' in f['change_status'] for f in tops):return None
    related=[]
    for f in added:
        if '府県予報区等' in f['area_type']:return None
        matching=[top for top in tops if top['office']==f['office'] and top['kind']==f['kind'] and top['kind_code']==f['kind_code'] and top['report_at']==f['report_at']]
        if len(matching)!=1:return None
        related+=matching
    for r in roots(q):
        b=child(r,'Body')
        if b is None or any(local(n) not in ('Warning','Notice','MeteorologicalInfos') for n in b):return None
        for n in b:
            if local(n)!='Notice':continue
            t=unicodedata.normalize('NFKC',(n.text or '').strip())
            if len(n):return None
            if t and not re.fullmatch(r'\[危険警報・氾濫特別警報の発表状況\]\s*なし(?:\s*\[お知らせ\]\s*なし)?',t):
                if not repeated_notice or historical_threshold_notice(q)!=repeated_notice:return None
        if any(local(n)=='MeteorologicalInfos' and not (n.get('type') or '').startswith('量的予想時系列') for n in b):return None
        if any(local(n) in ('Observation','Actual','Observed') for n in b.iter()):return None
        if any(_TRANSITION_IMPACT.search((n.text or '').strip()) for n in r.iter() if local(n)=='Text'):return None
    proof={(track_key(f),f['kind'],f['kind_code']) for f in related}
    return {'facts':facts,'changes':added,'track_keys':sorted({track_key(f) for f in added+related}),'required_prior_top':sorted(proof)}

def earthquake_fact(q):
    # Only observed, ordinary, complete VXSE53, not predictions, tsunami
    # bulletins, distant-quake formats, corrections or cancellations.
    if q.get('feed')!='jma_eqvol' or product(q.get('feed'),q.get('source_url'))!='VXSE53':return None
    rr=roots(q)
    if len(rr)!=1:return None
    r=rr[0];c,h,b=(child(r,x) for x in ('Control','Head','Body'))
    if any(x is None for x in (c,h,b)) or val(c,'Status')!='通常' or val(c,'Title')!='震源・震度に関する情報' or val(h,'InfoType')!='発表' or val(h,'InfoKind')!='地震情報':return None
    if q.get('rss_title')!='震源・震度に関する情報':return None
    eid=val(h,'EventID');stamp=val(h,'ReportDateTime')
    e=child(b,'Earthquake');intensity=child(b,'Intensity')
    if e is None or intensity is None:return None
    if sum(local(x)=='Earthquake' for x in b)!=1:return None
    origin=val(e,'OriginTime');hyp=child(e,'Hypocenter')
    area=child(hyp,'Area') if hyp is not None else None
    obs=child(intensity,'Observation');m=child(e,'Magnitude')
    if any(x is None for x in (area,obs,m)):return None
    name,code=val(area,'Name'),val(area,'Code');maxint=val(obs,'MaxInt');mag=(m.text or '').strip()
    if not re.fullmatch(r'\d{14}',eid) or not code.isdigit() or not name or not re.fullmatch(r'\d(?:\.\d)?|10(?:\.0)?',mag) or m.get('type')!='Mj' or maxint not in ('1','2','3','4','5-','5+','6-','6+','7'):return None
    if not time_of(origin) or not time_of(stamp) or time_of(origin)>time_of(stamp):return None
    if not time_of(q.get('date')) or abs((time_of(q['date'])-time_of(stamp)).total_seconds())>180:return None
    return {'event_id':eid,'origin':origin,'report_at':stamp,'area':name,'area_code':code,'magnitude':mag,'max_intensity':maxint}

def earthquake_bulletin_fact(q):
    """Exact ordinary VXSE51: observed intensity, not a new guessed hypocenter."""
    if q.get('feed')!='jma_eqvol' or product(q.get('feed'),q.get('source_url'))!='VXSE51' or q.get('rss_title')!='震度速報':return None
    rr=roots(q)
    if len(rr)!=1:return None
    r=rr[0];c,h,b=(child(r,x) for x in ('Control','Head','Body'))
    if any(x is None for x in (c,h,b)) or val(c,'Status')!='通常' or val(c,'Title')!='震度速報' or val(h,'Title')!='震度速報' or val(h,'InfoType')!='発表' or val(h,'InfoKind')!='震度速報':return None
    eid=val(h,'EventID');stamp=val(h,'ReportDateTime');target=val(h,'TargetDateTime')
    intensity=child(b,'Intensity');obs=child(intensity,'Observation') if intensity is not None else None
    headline=child(h,'Headline')
    if obs is None or headline is None or not re.fullmatch(r'\d{14}',eid) or not val(headline,'Text') or '地震' not in val(headline,'Text'):return None
    mx=val(obs,'MaxInt')
    if mx not in ('3','4','5-','5+','6-','6+','7'):return None
    if not time_of(target) or not time_of(stamp) or time_of(target)>time_of(stamp):return None
    if not time_of(q.get('date')) or abs((time_of(q['date'])-time_of(stamp)).total_seconds())>180:return None
    return {'event_id':eid,'report_at':stamp,'target':target,'max_intensity':mx}

def earthquake_variant_fact(q):
    """Validate official single-event source, long-period observation or minor forecast.
    Forecast content never becomes a new observed fact or warning."""
    if not q or q.get('feed')!='jma_eqvol':return None
    code=product(q.get('feed'),q.get('source_url'))
    variants={'VXSE52':('震源に関する情報','震源に関する情報','震源速報'),
              'VXSE62':('長周期地震動に関する観測情報','長周期地震動に関する観測情報','長周期地震動に関する観測情報'),
              'VTSE41':('津波警報・注意報・予報a','津波予報','津波警報・注意報・予報')}
    if code not in variants:return None
    rr=roots(q)
    if len(rr)!=1:return None
    r=rr[0];c,h,b=(child(r,x) for x in ('Control','Head','Body'))
    if any(x is None for x in (c,h,b)) or val(c,'Status')!='通常' or val(h,'InfoType')!='発表':return None
    title,head,kind=variants[code]
    if (q.get('rss_title'),val(c,'Title'),val(h,'Title'),val(h,'InfoKind'))!=(title,title,head,kind):return None
    eid=val(h,'EventID');stamp=val(h,'ReportDateTime');e=child(b,'Earthquake')
    if e is None or sum(local(x)=='Earthquake' for x in b)!=1 or not re.fullmatch(r'\d{14}',eid):return None
    origin=val(e,'OriginTime');hyp=child(e,'Hypocenter');area=child(hyp,'Area') if hyp is not None else None;m=child(e,'Magnitude')
    if area is None or m is None:return None
    name,ac=val(area,'Name'),val(area,'Code');mag=(m.text or '').strip()
    if not name or not ac.isdigit() or not re.fullmatch(r'\d(?:\.\d)?|10(?:\.0)?',mag) or m.get('type')!='Mj':return None
    if not time_of(origin) or not time_of(stamp) or time_of(origin)>time_of(stamp) or not time_of(q.get('date')) or abs((time_of(q['date'])-time_of(stamp)).total_seconds())>180:return None
    f={'product':code,'event_id':eid,'report_at':stamp,'origin':origin,'area':name,'area_code':ac,'magnitude':mag}
    if code=='VXSE52':
        if set(local(n) for n in b)-{'Earthquake','Comments'}:return None
        # Only a previously covered hypocenter bulletin; actual uncertain
        # comments are not interpreted as confirmed damage.
        comments=child(b,'Comments')
        if comments is None or any(local(n)!='ForecastComment' for n in comments):return None
        allowed={('0212','この地震により、日本の沿岸では若干の海面変動があるかもしれませんが、被害の心配はありません。'),('0215','この地震による津波の心配はありません。')}
        if not list(comments) or any((val(n,'Code'),val(n,'Text')) not in allowed or n.get('codeType')!='固定付加文' or set(local(x) for x in n)!={'Text','Code'} for n in comments):return None
        headline=child(h,'Headline')
        if headline is None or not re.fullmatch(r'(?:きょう)?[０-９]+日[０-９]+時[０-９]+分ころ、地震がありました。',val(headline,'Text')):return None
        return f
    if code=='VXSE62':
        if set(local(n) for n in b)-{'Earthquake','Intensity','Comments'}:return None
        intensity=child(b,'Intensity');obs=child(intensity,'Observation') if intensity is not None else None
        if obs is None:return None
        mx=val(obs,'MaxInt');lg=val(obs,'MaxLgInt')
        prefs=[(val(n,'Name'),val(n,'MaxLgInt')) for n in obs if local(n)=='Pref']
        if mx not in ('1','2','3','4','5-','5+','6-','6+','7') or lg not in ('1','2','3','4') or not prefs or any(not name or v not in ('0','1','2','3','4') for name,v in prefs) or max(int(v) for _,v in prefs)!=int(lg):return None
        if any(not re.fullmatch(r'[一-龯ぁ-んァ-ヶー]+(?:都|道|府|県)',name) for name,_ in prefs):return None
        return f|{'max_intensity':mx,'max_long_period':lg,'top_areas':[name for name,v in prefs if v==lg]}
    if set(local(n) for n in b)-{'Tsunami','Earthquake','Text','Comments'}:return None
    ts=child(b,'Tsunami');forecast=child(ts,'Forecast') if ts is not None else None
    if forecast is None or set(local(x) for x in ts)!={'Forecast'}:return None
    items=[n for n in forecast if local(n)=='Item']
    if not items:return None
    for n in items:
        cat=child(n,'Category');kind0=child(cat,'Kind') if cat is not None else None;last=child(cat,'LastKind') if cat is not None else None
        mh=child(n,'MaxHeight');height=child(mh,'TsunamiHeight') if mh is not None else None
        ar=child(n,'Area')
        if any(x is None for x in (kind0,last,height,ar)) or (val(kind0,'Name'),val(kind0,'Code'),val(last,'Name'),val(last,'Code'))!=('津波予報（若干の海面変動）','71','津波なし','00'):return None
        if height.text!='0.2' or height.get('unit')!='m' or height.get('description')!='０．２ｍ未満' or not val(ar,'Code').isdigit() or not val(ar,'Name'):return None
        if set(local(x) for x in n)-{'Area','Category','MaxHeight'}:return None
    text_values=[(n.text or '').strip() for n in r.iter() if local(n)=='Text' and (n.text or '').strip()]
    allowed={'津波予報（若干の海面変動）を発表しました。','これらの沿岸では今後半日程度は若干の海面変動が継続する可能性が高いと考えられます。','＜津波予報（若干の海面変動）＞\n若干の海面変動が予想されますが、被害の心配はありません。'}
    if set(text_values)!=allowed:return None
    return f

def earthquake_revision_fact(q):
    """Official revision of an observed hypocenter, not an independent quake."""
    if not q or q.get('feed')!='jma_eqvol' or product(q.get('feed'),q.get('source_url'))!='VXSE61' or q.get('rss_title')!='顕著な地震の震源要素更新のお知らせ':return None
    rr=roots(q)
    if len(rr)!=1:return None
    r=rr[0];c,h,b=(child(r,x) for x in ('Control','Head','Body'))
    if any(x is None for x in (c,h,b)) or val(c,'Status')!='通常' or val(c,'Title')!=q['rss_title'] or val(h,'Title')!=q['rss_title'] or val(h,'InfoType')!='発表' or val(h,'InfoKind')!='震源要素更新のお知らせ':return None
    eid=val(h,'EventID');stamp=val(h,'ReportDateTime');e=child(b,'Earthquake')
    if e is None or sum(local(x)=='Earthquake' for x in b)!=1 or not re.fullmatch(r'\d{14}',eid):return None
    origin=val(e,'OriginTime');hyp=child(e,'Hypocenter');area=child(hyp,'Area') if hyp is not None else None;m=child(e,'Magnitude')
    if area is None or m is None:return None
    name,ac,mag=val(area,'Name'),val(area,'Code'),(m.text or '').strip()
    if not name or not ac.isdigit() or not re.fullmatch(r'\d(?:\.\d)?|10(?:\.0)?',mag) or m.get('type')!='Mj':return None
    if not time_of(origin) or not time_of(stamp) or time_of(origin)>time_of(stamp) or not time_of(q.get('date')) or abs((time_of(q['date'])-time_of(stamp)).total_seconds())>180:return None
    return {'event_id':eid,'origin':origin,'area':name,'area_code':ac,'magnitude':mag,'report_at':stamp}

def earthquake_identity(q):
    if not q:return None
    f=earthquake_fact(q) or earthquake_bulletin_fact(q) or earthquake_variant_fact(q) or earthquake_revision_fact(q)
    return f['event_id'] if f else None

def track_key(f):
    # Scope is area-code scheme and phenomenon; do not merge administrative
    # aggregate levels or unrelated hazards. The history preserves separate
    # Kind/Code, report timestamps and source evidence, including reissues.
    return sha256(json.dumps([f['office'],f['area_type'],f['area_code'],f['phenomenon']],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def waiting_hit(db):
    return sum(v.get('state') in WAITING for v in db.values())
def jma_waiting(db):
    return sum(v.get('state') in WAITING and v.get('row',{}).get('feed') in FEEDS for v in db.values())

def prefilter_routines(db,now):
    count=0
    # Type-only forecast exclusion is not a claim of verified full text.
    for row in db.values():
        if row.get('state')=='waiting_body' and not row.get('body_key') and routine_row(row.get('row',{})):
            row.update(state='jma_routine',reason='jma_official_forecast_type',jma_system={'mode':'official_feed_type_only','at':now})
            count+=1
    return count

def triage(state,db,body,*,now,prefiltered=0):
    stats=Counter()
    stats['waiting_before']=waiting_hit(db)+prefiltered
    stats['jma_waiting_before']=jma_waiting(db)+prefiltered
    stats['routine_feed_only']=prefiltered+prefilter_routines(db,now)
    groups=defaultdict(list)
    for row in db.values():
        # Reconsider only these precisely identified, unedited reviews under
        # a new parser. Other held/rejected/corrected cases stay untouched.
        reconsider=(row.get('state')=='review' and row.get('reason') in
                    ('prior_case_missing','jma_large_verified_body_needs_structured_adjudication')
                    and not any(row.get(k) for k in ('editorial_correction','previous_event_id','event_id'))
                    and row.get('jma_system',{}).get('parser_version',0)<PARSER_VERSION)
        manual_advisory=(row.get('state')=='review' and row.get('body_key') in OPERATOR_ADVISORY_KEYS and not row.get('event_id'))
        if (row.get('state')=='ready' or reconsider or manual_advisory) and row.get('body_key') and row.get('row',{}).get('feed') in FEEDS:
            groups[row['body_key']].append(row)
    # Cache repeated note evidence by full original body hash; the first
    # known issue remains on the ordinary path unless independently proved.
    notes_by_key={};earliest={}
    for k in {v.get('body_key') for v in db.values() if v.get('body_key') and v.get('row',{}).get('feed')=='jma_extra' and
              re.search(r'_VPFJ5[01]_(?:120000|170000|190000|200000|460100)\.xml$',v.get('row',{}).get('url',''))}:
        original=body(state,k)
        note=forecast_threshold_notice(original)
        if not note:continue
        notes_by_key[k]=note;match=(note[0],note[2])
        if match not in earliest or time_of(note[1])<time_of(earliest[match][0]):earliest[match]=(note[1],k)
    # Append-only per verified body; replays cannot overwrite a prior archived
    # record. A small private index references immutable per-body records.
    path=state/'jma_system_index.json'
    index=json.loads(path.read_text()) if path.exists() else {}
    if not isinstance(index,dict):raise ValueError('jma_system_index_invalid')
    records=state/'jma_system_records';records.mkdir(parents=True,exist_ok=True)
    for key,group in groups.items():
        q=body(state,key)
        if q is None:raise ValueError('jma_private_body_missing')
        if key in index and index[key].get('parser_version')==PARSER_VERSION:
            recpath=records/(key+'.v'+str(PARSER_VERSION)+'.json')
            if not recpath.exists():raise ValueError('jma_system_record_missing')
            rec=json.loads(recpath.read_text())
            if rec.get('body_key')!=key:raise ValueError('jma_system_record_invalid')
        else:
            outcome=warning_facts(q)
            if forecast_body(q):rec={'mode':'routine_full','facts':[]}
            elif forecast_explanation_only(q):rec={'mode':'forecast_explanation','facts':[]}
            elif (note:=notes_by_key.get(key)) and (prior:=earliest[(note[0],note[2])]) and time_of(prior[0])<time_of(note[1]) and forecast_explanation_only(q,note):
                rec={'mode':'forecast_explanation','facts':[],'historical_notice_prior_body_key':prior[1],'historical_notice_digest':sha256(note[2].encode()).hexdigest()}
            elif (marine:=qualitative_marine_forecast_context(q)):rec={'mode':'qualitative_marine_context','facts':marine}
            elif (atmosphere:=qualitative_atmospheric_forecast_context(q)):rec={'mode':'qualitative_atmospheric_context','facts':atmosphere}
            elif (snow:=regional_snow_observation_context(q) or reviewed_prefecture_snow_context(q) or snow_observation_context(q)):rec={'mode':'snow_observation_context','facts':snow}
            elif (note:=notes_by_key.get(key)) and (prior:=earliest[(note[0],note[2])]) and time_of(prior[0])<time_of(note[1]) and (snow:=snow_observation_context(q,note)):
                rec={'mode':'snow_observation_context','facts':snow,'historical_notice_prior_body_key':prior[1],'historical_notice_digest':sha256(note[2].encode()).hexdigest()}
            elif (tornado:=tornado_risk_only(q)):rec={'mode':'tornado_risk','facts':tornado}
            elif (quake:=earthquake_fact(q)):rec={'mode':'earthquake_machine_candidate','facts':[],'earthquake':quake}
            elif outcome:
                facts,mode=outcome
                for f in facts:
                    if f['status']!=NO_WARNING:f['track_key']=track_key(f)
                rec={'mode':'warning_system' if mode=='system' else 'warning_ai','facts':facts}
            else:rec={'mode':'ai','facts':[]}
            rec.update(body_key=key,source_url=q['source_url'],source_refs=q.get('source_refs',[q['source_url']]),feed=q['feed'],article_date=q['date'],recorded_at=now,parser_version=PARSER_VERSION)
            # Re-evaluate previously AI-routed bodies under the corrected
            # parser, but retain the immutable v1 record and original body.
            record_path=records/(key+'.v'+str(PARSER_VERSION)+'.json')
            if key in index:stats['reconsidered_verified_bodies']+=1
            else:stats['new_verified_bodies']+=1
            if record_path.exists():
                saved=json.loads(record_path.read_text())
                if saved.get('body_key')!=key or saved.get('parser_version')!=PARSER_VERSION or saved.get('mode')!=rec['mode'] or saved.get('facts')!=rec['facts']:raise ValueError('jma_system_record_conflict')
                rec=saved
            else:atomic_save(record_path,rec)
            index[key]={'mode':rec['mode'],'track_keys':sorted({f['track_key'] for f in rec['facts'] if 'track_key' in f}),'parser_version':PARSER_VERSION}
        mode=rec['mode']
        for row in group:
            # Never touch already published, manually corrected, or held rows.
            was_review=row.get('state')=='review'
            row['jma_system']={'mode':mode,'body_key':key,'at':rec['recorded_at'],'parser_version':PARSER_VERSION}
            if was_review and mode=='earthquake_machine_candidate' and row.get('reason')=='jma_large_verified_body_needs_structured_adjudication' and not any(row.get(k) for k in ('answer','raw_answer','editorial_correction','previous_event_id','event_id')):
                row['jma_machine_review_resolved_from']=row.get('reason')
                row['state']='ready'
                stats['earthquake_machine_candidates']+=1
                continue  # publish only via the existing quake identity gate
            if was_review and mode not in ('routine_full','warning_system','forecast_explanation','tornado_risk','qualitative_marine_context','qualitative_atmospheric_context','snow_observation_context'):
                continue  # still held, no repeated paid retry or guessed new case
            if mode in ('routine_full','warning_system','forecast_explanation','tornado_risk','qualitative_marine_context','qualitative_atmospheric_context','snow_observation_context'):
                if was_review:
                    row['jma_machine_review_resolved_from']=row.get('reason')
                    if key in OPERATOR_ADVISORY_KEYS:row['operator_review']={'at':now,'decision':'official_advisory_private','source_body_key':key}
                row.update(state='jma_routine' if mode in ('routine_full','forecast_explanation') else 'jma_system_tracked',reason='jma_'+mode)
                if row.get('jma_ai_lane'):row['jma_ai_ever']=True
                row.pop('jma_ai_lane',None)
                stats[mode]+=1
            elif mode=='earthquake_machine_candidate':
                stats['earthquake_machine_candidates']+=1
            else:
                row['jma_ai_lane']=True
                row['jma_ai_ever']=True
                stats['ai_candidates']+=1
    atomic_save(path,index)
    stats['jma_waiting_after']=jma_waiting(db)
    stats['waiting_after']=waiting_hit(db)
    stats['reduced']=stats['waiting_before']-stats['waiting_after']
    tracks=defaultdict(list)
    for key,rec in index.items():
        for track in rec.get('track_keys',[]):tracks[track].append(key)
    atomic_save(state/'jma_tracks.json',{k:sorted(v) for k,v in tracks.items()})
    stats['tracked_case_keys']=len(tracks)
    stats['cumulative_routine']=sum(v.get('state')=='jma_routine' for v in db.values())
    stats['cumulative_system_tracked']=sum(v.get('state')=='jma_system_tracked' for v in db.values())
    return dict(stats)

def separate_body_order(db,order,limit,*,jma_limit=None,other_limit=None):
    # Honor configured per-source and total reader request limits. Separate quotas prevent
    # JMA backfill and general-news collection from starving one another.
    if limit<=0:return []
    weather=[k for k in order if db[k].get('row',{}).get('feed') in FEEDS]
    other=[k for k in order if db[k].get('row',{}).get('feed') not in FEEDS]
    # Prefer actual/changed-disaster product families within the weather lane,
    # with an old-backlog slot as well as fresh entries at the same retry tier.
    def jkey(k):
        row=db[k]['row'];kind=product(row.get('feed'),row.get('url'))
        urgent=row.get('feed')=='jma_eqvol' or kind not in WARN_CODES
        return db[k].get('attempts',0),not urgent
    weather.sort(key=jkey)
    # Within equal retry/urgency tiers, alternate newest and oldest rows.
    tiers=defaultdict(list)
    for k in weather:tiers[jkey(k)].append(k)
    weather=[]
    for tier in sorted(tiers):
        pool=tiers[tier];lo=0;hi=len(pool)-1
        while lo<=hi:
            weather.append(pool[lo]);lo+=1
            if lo<=hi:weather.append(pool[hi]);hi-=1
    if jma_limit is not None and other_limit is not None:
        take_w=min(len(weather),jma_limit,limit)
        take_o=min(len(other),other_limit,limit-take_w)
    else:
        take_w=min(len(weather),(limit*2+2)//3)
        take_o=min(len(other),limit-take_w);take_w=min(len(weather),limit-take_o)
    # Preserve retry fairness; body requests cannot exceed either source
    # cap or total cap. One guarded transport and the existing feeds.
    # A continuous influx of zero-attempt bulletins otherwise starves older
    # attempted records forever. Reserve at most one fifth of weather slots
    # for records whose first-seen time is six hours older than the newest
    # queued record. Rotate by attempts; keep four normal slots per old one.
    # This changes scheduling only, never the request cap or source decision.
    seen={k:time_of(db[k].get('first_seen_at')) for k in weather}
    known=[v for v in seen.values() if v is not None]
    if take_w>=5 and known:
        newest=max(known)
        older=[k for k in weather if seen[k] is not None and (newest-seen[k]).total_seconds()>=6*3600]
        older.sort(key=lambda k:(db[k].get('attempts',0),seen[k],k))
        reserve=older[:take_w//5]
        reserved=set(reserve)
        ordinary=iter(k for k in weather if k not in reserved)
        old_iter=iter(reserve)
        chosen=[]
        for i in range(take_w):
            if i%5==4 and reserve:
                chosen.append(next(old_iter));reserve=reserve[1:]
            else:
                k=next(ordinary,None)
                if k is not None:chosen.append(k)
                elif reserve:chosen.append(next(old_iter));reserve=reserve[1:]
        return chosen+other[:take_o]
    return weather[:take_w]+other[:take_o]

def separate_ai_order(db,keyfn):
    # One eligible JMA candidate, followed by two ordinary ones. All still
    # share the existing production AI request/budget gate; no second billing
    # counter. Only one per body is actually processed by production.
    items=sorted(db.items(),key=keyfn)
    w=[x for x in items if x[1].get('row',{}).get('feed') in FEEDS and x[1].get('state') in ('ready','classified')]
    o=[x for x in items if x[1].get('row',{}).get('feed') not in FEEDS and x[1].get('state') in ('ready','classified')]
    result=[]
    for i in range(max(len(w),(len(o)+1)//2)):
        if i<len(w):result.append(w[i])
        result.extend(o[i*2:i*2+2])
    return result
