"""Official paired-bulletin identity and lossless compact XML for private intake.
See JMA technical spec https://www.data.jma.go.jp/suishin/shiyou/pdf/no10101#page=2
VPWW53 and VPWW54 share the warning issuance, but each full source is retained.
"""
from xml.etree import ElementTree as ET
from hashlib import sha256
import json, re
XML='{http://xml.kishou.go.jp/jmaxml1/}'
HEAD='{http://xml.kishou.go.jp/jmaxml1/informationBasis1/}'
types={'気象特別警報・警報・注意報':'VPWW53','気象警報・注意報（Ｈ２７）':'VPWW54'}

def local(n):return n.tag.split('}')[-1]
def child(n,k):return next((x for x in n if local(x)==k),None)
def val(n,k):
 c=child(n,k);return (c.text or '').strip() if c is not None else ''
def root_of(full):
 b=full.encode() if isinstance(full,str) else full
 if len(b)>2_000_000 or b'<!DOCTYPE' in b.upper() or b'<!ENTITY' in b.upper():raise ValueError('invalid XML')
 return ET.fromstring(b)

def compact_xml(full):
 """Retain every element, qualified tag, attribute, nonblank text and tail."""
 root=root_of(full);names={}
 def idx(s):
  if s not in names:names[s]=str(len(names))
  return names[s]
 def quote(s):return json.dumps(s,ensure_ascii=False,separators=(',',':'))
 def enc(n):
  tag=idx(n.tag);t=(n.text or '').strip();tail=(n.tail or '').strip()
  attrs=''.join('@'+idx(k)+'='+quote(v) for k,v in sorted(n.attrib.items()))
  kids=','.join(enc(c) for c in n)
  return tag+attrs+('='+quote(t) if t else '')+('['+kids+']' if kids else '')+('~'+quote(tail) if tail else '')
 encoded=enc(root)
 return '名前表='+quote(list(names))+'\nXML='+encoded

def decode_compact(text):
 """Used for deterministic verification; no external entities or evaluation."""
 names_s,encoded=text.split('\nXML=',1);names=json.loads(names_s.removeprefix('名前表='));i=0;decoder=json.JSONDecoder()
 def number():
  nonlocal i
  m=re.match(r'\d+',encoded[i:])
  if not m:raise ValueError('bad index')
  i+=len(m.group());return names[int(m.group())]
 def quoted():
  nonlocal i
  s,n=decoder.raw_decode(encoded,i);i=n
  if not isinstance(s,str):raise ValueError('bad text')
  return s
 def parse():
  nonlocal i
  node=ET.Element(number())
  while i<len(encoded) and encoded[i]=='@':
   i+=1;k=number()
   if encoded[i]!='=':raise ValueError('bad attribute')
   i+=1;node.set(k,quoted())
  if i<len(encoded) and encoded[i]=='=':i+=1;node.text=quoted()
  if i<len(encoded) and encoded[i]=='[':
   i+=1
   while True:
    node.append(parse())
    if encoded[i]==']':i+=1;break
    if encoded[i]!=',':raise ValueError('bad child delimiter')
    i+=1
  if i<len(encoded) and encoded[i]=='~':i+=1;node.tail=quoted()
  return node
 root=parse()
 if i!=len(encoded):raise ValueError('trailing data')
 return root

def node_signature(n):
 return (n.tag,sorted(n.attrib.items()),(n.text or '').strip(),(n.tail or '').strip(),tuple(node_signature(c) for c in n))

def pair_identity(full,url):
 """Only official 53/54 forms with the same full *current* warning projection.
 Different revisions, office, region, warning kind/status, or forecast time
 do not pair. Full content differences are stored, not thrown away.
 """
 try:
  r=root_of(full)
  c,h=r.find(XML+'Control'),r.find(HEAD+'Head')
  if c is None or h is None or val(c,'Status')!='通常':return None
  kind=types.get(val(c,'Title'))
  if not kind or '_'+kind+'_' not in url:return None
  common=(val(c,'EditorialOffice'),val(c,'PublishingOffice'),val(h,'Title'),
          val(h,'ReportDateTime'),val(h,'TargetDateTime'),val(h,'EventID'),val(h,'Serial'),
          val(h,'InfoType'),val(h,'InfoKind'),val(h,'ValidDateTime'))
  if not all(common[i] for i in (0,1,2,3,4,7,8)) or common[7]!='発表':return None
  headline=child(h,'Headline')
  if headline is None:return None
  # Head common text + current warning items including source-defined area,
  # warning code/name/status, and state fields. Extra Property/Forecast
  # subtrees stay in their respective complete XML; never infer equivalence
  # between two documents of the same variant.
  facts=[]
  for w in r.iter():
   if local(w)!='Warning':continue
   for item in w:
    if local(item)!='Item':return None
    area=child(item,'Area')
    if area is None:return None
    kinds=[]
    for k in item:
     if local(k)=='Kind':
      kinds.append(tuple(val(k,x) for x in ('Name','Code','Status','Condition')))
    if not kinds:return None
    facts.append((w.get('type',''),val(area,'Code'),val(area,'Name'),tuple(sorted(kinds)),
                  tuple(val(item,k) for k in ('ChangeStatus','FullStatus','EditingMark'))))
  if not facts:return None
  basis=[common, node_signature(headline), sorted(facts)]
  return {'kind':kind,'key':sha256(json.dumps(basis,ensure_ascii=False,sort_keys=True).encode()).hexdigest(),'fact_count':len(facts)}
 except (ET.ParseError,TypeError,ValueError,AttributeError):return None
