import copy,json,tempfile,unittest,sys,hashlib
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import jma_backfill as b
import production as p

DATE='2026-12-25T12:00:00+09:00'
FIRST='2026-12-25T10:00:00+00:00'
def row(i,kind='VPWW53',title='気象特別警報・警報・注意報',feed='jma_extra'):
 return {'row':{'feed':feed,'publisher':'気象庁','title':title,'url':f'https://www.data.jma.go.jp/developer/xml/data/20261225030000_{i}_{kind}_150000.xml','date':DATE,'summary':'公式'},'state':'waiting_body','first_seen_at':FIRST,'attempts':0}
def db_of(rows):return {b.edition(v['row']):v for v in rows}
def full(title='気象特別警報・警報・注意報'):
 return f'<Report><Control><Title>{title}</Title><DateTime>{DATE}</DateTime><Status>通常</Status><PublishingOffice>新潟地方気象台</PublishingOffice></Control><Head><Title>新潟県</Title><ReportDateTime>{DATE}</ReportDateTime><InfoType>発表</InfoType></Head><Body><Warning type="市町村等"><Item><Kind><Name>波浪注意報</Name><Code>16</Code><Status>発表</Status></Kind><Area><Name>下越</Name><Code>150010</Code></Area></Item></Warning></Body></Report>'
def now():return datetime(2026,12,25,20,30,tzinfo=timezone.utc)
class FakeReader:
 def __init__(self):self.left=120;self.failure_reason={};self.failure_status={};self._backfill_limit=120
class Tests(unittest.TestCase):
 def test_fixed_cohort_and_reservation(self):
  a=row(1);n=row(2);n['first_seen_at']='2026-12-25T20:25:00+00:00';other=row(3,feed='prtimes');done=row(4);done['state']='ready'
  db=db_of([a,n,other,done]);m=b.initial_manifest(db)
  self.assertEqual(m['keys'],[b.edition(a['row'])])
  with tempfile.TemporaryDirectory() as d,patch.object(b,'utc',now):
   state=Path(d);p.atomic_save(state/'jma_backfill_control.json',{'state':'active','keys':m['keys'],'attempted':[],'updated_at':now().isoformat()})
   self.assertEqual(b.reserved(state),set(m['keys']))
   with patch.object(b,'utc',lambda:datetime(2026,12,26,9,0,tzinfo=timezone.utc)):self.assertEqual(b.reserved(state),set())
 def test_fetch_import_and_replay_preserve_records(self):
  db=db_of([row(1),row(2)]);m=b.initial_manifest(db);reader=FakeReader()
  def verify(r,reader):
   reader.left-=1;return r,full()
  with patch.object(b,'verified_detail',verify):
   rec=b.fetch_batch(db,m,reader,lambda *_:[],now=now)
  self.assertEqual(m['state'],'complete');self.assertEqual(m['requests'],2)
  self.assertEqual(len(rec),2);self.assertTrue(all(r['result']=='body_verified' for r in rec))
  packet={'version':1,'baseline':b.BASELINE,'sequence':2,'records':rec}
  with tempfile.TemporaryDirectory() as d:
   state=Path(d);prev=copy.deepcopy(db)
   b.write_batch(state,m,rec)
   path=next((state/'snapshots').glob('*.json'));self.assertEqual(path.stem,hashlib.sha256(path.read_bytes()).hexdigest())
   result=b.import_packet(packet,m,state,db,p.archive)
   self.assertEqual(result,{'body_verified':2})
   self.assertEqual(b.import_packet(packet,m,state,db,p.archive),{'already_processed':2})
   for k,v in db.items():
    self.assertEqual(v['first_seen_at'],prev[k]['first_seen_at'])
    self.assertEqual(v['row'],prev[k]['row'])
    self.assertEqual(v['state'],'ready')
    self.assertIsNotNone(p.body(state,v['body_key']))
   tampered=copy.deepcopy(packet);tampered['records'][0]['q']['body']='wrong'
   with self.assertRaises(ValueError):b.import_packet(tampered,m,state,db,p.archive)
 def test_rate_limit_stops_batch_and_unavailable_is_not_processed(self):
  db=db_of([row(1),row(2),row(3)]);m=b.initial_manifest(db);reader=FakeReader()
  def verify(r,reader):
   reader.left-=1;reader.failure_reason[r['url']]='rate_limited';raise ValueError('body_not_received')
  with patch.object(b,'verified_detail',verify):
   rec=b.fetch_batch(db,m,reader,lambda *_:[],now=now)
  self.assertEqual(m['state'],'stopped')
  self.assertEqual(len(rec),1)
  self.assertEqual(len(m['attempted']),1)
  with tempfile.TemporaryDirectory() as d:
   packet={'version':1,'baseline':b.BASELINE,'sequence':1,'records':rec}
   self.assertEqual(b.import_packet(packet,m,Path(d),db,p.archive),{'failed':1})
   self.assertTrue(all(v['state']=='waiting_body' for v in db.values()))
 def test_nonmatching_titles_held_without_losing_body(self):
  db=db_of([row(1)]);m=b.initial_manifest(db);reader=FakeReader()
  def verify(r,reader):reader.left-=1;return r,full('違う電文種別')
  with patch.object(b,'verified_detail',verify):
   rec=b.fetch_batch(db,m,reader,lambda *_:[],now=now)
  self.assertEqual(rec[0]['result'],'body_identity_review')
  with tempfile.TemporaryDirectory() as d:
   packet={'version':1,'baseline':b.BASELINE,'sequence':1,'records':rec};state=Path(d)
   self.assertEqual(b.import_packet(packet,m,state,db,p.archive),{'body_identity_review':1})
   q=next(iter(db.values()));self.assertEqual(q['state'],'review')
   self.assertIsNotNone(p.body(state,q['body_key']))
