import copy,json,tempfile,unittest,sys
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import jma_system as j
import production as p
from jma_edition import compact_xml

DATE='2026-12-25T12:00:00+09:00'
NOW='2026-12-25T13:00:00+09:00'
def make_q(kind='VPWW53',name='波浪注意報',status='発表',code='16',area='150010',idx=0,info='発表',title=None,extra=''):
    title=title or ('気象特別警報・警報・注意報' if kind=='VPWW53' else '気象警報・注意報（Ｈ２７）')
    url=f'https://www.data.jma.go.jp/developer/xml/data/20261225030000_{idx}_{kind}_150000.xml'
    raw=f'<Report><Control><Title>{title}</Title><Status>通常</Status><PublishingOffice>新潟地方気象台</PublishingOffice></Control><Head><Title>新潟県</Title><ReportDateTime>{DATE}</ReportDateTime><InfoType>{info}</InfoType></Head><Body><Warning type="市町村等"><Item><Kind><Name>{name}</Name><Code>{code}</Code><Status>{status}</Status></Kind><Area><Name>下越</Name><Code>{area}</Code></Area>{extra}</Item></Warning></Body></Report>'
    return {'feed':'jma_extra','source_url':url,'rss_title':title,'body_kind':'official_xml','publisher':'気象庁','date':DATE,'body':compact_xml(raw),'source_refs':[url]}
def meta(q):return {'feed':q['feed'],'title':q['rss_title'],'url':q['source_url'],'date':DATE,'publisher':'気象庁'}
def row(q,key=None):
    return {'row':meta(q),'state':'ready' if key else 'waiting_body','first_seen_at':'original','attempts':0,**({'body_key':key} if key else {})}

class Tests(unittest.TestCase):
    def test_formula_and_source_scope(self):
        q=make_q(kind='VFVO53',title='降灰予報（定時）')
        self.assertTrue(j.routine_row(meta(q)))
        self.assertTrue(j.forecast_body(q))
        for changed in (dict(meta(q),url=q['source_url'].replace('VFVO53','VFVO54')),dict(meta(q),url='https://example.com'+q['source_url'].split('.jp')[1]),dict(meta(q),title='降灰予報（速報）'),dict(meta(q),publisher='not official')):
            self.assertFalse(j.routine_row(changed))
        self.assertFalse(j.forecast_body(make_q(kind='VFVO53',title='降灰予報（定時）',info='訂正')))
    def test_system_alert_phenomenon_tracking_and_severity_gate(self):
        a=make_q()
        f,mode=j.warning_facts(a);self.assertEqual(mode,'system')
        b=make_q(name='波浪警報',status='発表',code='05',idx=1)
        g,mode=j.warning_facts(b);self.assertEqual(mode,'ai')
        self.assertEqual(j.track_key(f[0]),j.track_key(g[0]))
        for status in ['解除','継続']:
            c=make_q(status=status,idx=2)
            h,mode=j.warning_facts(c);self.assertEqual(mode,'system');self.assertEqual(j.track_key(h[0]),j.track_key(f[0]))
        self.assertNotEqual(j.track_key(j.warning_facts(make_q(area='150020'))[0][0]),j.track_key(f[0]))
        self.assertNotEqual(j.track_key(j.warning_facts(make_q(name='大雪注意報',code='11'))[0][0]),j.track_key(f[0]))
        self.assertEqual(j.warning_facts(make_q(name='波浪警報',status='解除',code='05'))[1],'ai')
        self.assertEqual(j.warning_facts(make_q(status='継続',extra='<ChangeStatus>警報・注意報種別に変化有</ChangeStatus>'))[1],'ai')
        self.assertIsNone(j.warning_facts(make_q(info='訂正')))
        self.assertIsNone(j.warning_facts(make_q(info='取消')))
        self.assertIsNone(j.warning_facts(make_q(status='想定外')))
        self.assertIsNone(j.warning_facts(make_q(code='')))
    def test_triage_preserves_full_sources_waiting_clocks_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            state=Path(d);a=make_q();b=make_q(name='波浪警報',code='05',idx=1);c=make_q(kind='VFVO53',title='降灰予報（定時）',idx=2);e=make_q(kind='VFVO53',title='降灰予報（定時）',idx=3);f=make_q(kind='VFVO54',title='降灰予報（速報）',idx=4)
            db={}
            for i,q in enumerate([a,b,c,e,f]):
                key=p.archive(state,q) if i in (0,1,2,4) else None
                db[str(i)]=row(q,key)
            protected=copy.deepcopy(db['0']);protected.update(state='review',editorial_correction='manual')
            db['protected']=protected
            prior=copy.deepcopy(db)
            stats=j.triage(state,db,p.body,now=NOW)
            self.assertEqual(stats['reduced'],3)
            self.assertEqual(stats['warning_system'],1)
            self.assertEqual(stats['routine_feed_only'],1)
            self.assertEqual(stats['routine_full'],1)
            self.assertEqual(stats['ai_candidates'],2)
            self.assertEqual(db['1']['state'],'ready')
            self.assertTrue(db['1']['jma_ai_lane'])
            self.assertEqual(db['4']['state'],'ready')
            self.assertEqual(db['protected'],prior['protected'])
            self.assertEqual(db['0']['first_seen_at'],'original')
            self.assertEqual(db['3']['row'],prior['3']['row'])
            self.assertEqual(p.body(state,db['0']['body_key']),a)
            tracks=json.loads((state/'jma_tracks.json').read_text())
            self.assertEqual(len(tracks),1)
            self.assertEqual(len(next(iter(tracks.values()))),2)
            self.assertEqual(j.triage(state,db,p.body,now=NOW)['reduced'],0)
    def test_split_body_and_ai_order_no_starvation_or_budget_increase(self):
        db={}
        for i in range(12):
            db[str(i)]={'state':'waiting_body','row':{'feed':'jma_extra' if i<10 else 'prtimes','url':make_q()['source_url'],'date':DATE},'attempts':0}
        order=list(db)
        ids=j.separate_body_order(db,order,6)
        self.assertEqual(len(ids),6)
        self.assertEqual(len(set(ids)),6)
        self.assertEqual(sum(db[k]['row']['feed']=='prtimes' for k in ids),2)
        for v in db.values():v['state']='ready'
        keys=[k for k,v in j.separate_ai_order(db,lambda x:int(x[0]))]
        self.assertEqual(keys[:4],['0','10','11','1'])
        self.assertEqual(set(keys),set(db))

    def test_weather_old_attempts_get_bounded_share_during_fresh_surge(self):
        db={}
        for i in range(40):
            db[str(i)]={'state':'waiting_body','row':{'feed':'jma_extra','url':make_q()['source_url'],'date':DATE},'attempts':0,'first_seen_at':'2026-12-26T08:00:00Z'}
        for i in range(40,60):
            db[str(i)]={'state':'waiting_body','row':{'feed':'jma_extra','url':make_q()['source_url'],'date':DATE},'attempts':3+(i%2),'first_seen_at':'2026-12-25T20:00:00Z'}
        for i in range(60,70):
            db[str(i)]={'state':'waiting_body','row':{'feed':'prtimes','url':'https://prtimes.com/index.rdf','date':DATE},'attempts':0}
        ids=j.separate_body_order(db,list(db),25,jma_limit=20,other_limit=5)
        self.assertEqual(len(ids),25)
        self.assertEqual(len(set(ids)),25)
        older=[k for k in ids[:20] if int(k)>=40]
        self.assertEqual(len(older),4)
        self.assertEqual([ids[i] for i in (4,9,14,19)],older)
        self.assertTrue(all(db[k]['attempts']==3 for k in older))
        self.assertEqual(ids[20:],list(map(str,range(60,65))))
        self.assertEqual(j.separate_body_order(db,list(db),5,jma_limit=0,other_limit=5),ids[20:])
        for k in older:db[k]['attempts']+=1
        later=j.separate_body_order(db,list(db),25,jma_limit=20,other_limit=5)
        self.assertEqual(len(set(later)&set(older)),0)
        self.assertEqual(len(later),25)

    def test_dedicated_request_limits_and_weather_pacing(self):
        from unittest.mock import patch
        from personal_reader import DedicatedJMAReader,PersonalReader
        clock=[0.0];sleeps=[]
        def sleep(v):sleeps.append(v);clock[0]+=v
        r=DedicatedJMAReader(live=True,sleep=sleep,clock=lambda:clock[0])
        w=make_q()['source_url'];other='https://prtimes.com/index.rdf'
        # Stub only transport, not per-bucket budget guard or rate pacing.
        def base_request(self,url,limit):
            self.left-=1;return 200,{},b'<xml/>'
        with patch.object(PersonalReader,'_request',base_request):
            self.assertEqual(r._request(w,10)[0],200)
            self.assertEqual(r._request(other,10)[0],200)
            self.assertEqual(r._request(w,10)[0],200)
            self.assertEqual(sleeps,[1.0])
            self.assertEqual((r.jma_left,r.other_left,r.left),(118,119,237))
            r.jma_left=0
            self.assertEqual(r._request(w,10)[0],0)
            self.assertEqual(r.other_left,119)
            self.assertEqual(r._request(other,10)[0],200)
        mock={'a':{'row':{'feed':'jma_extra','url':w},'attempts':0},'b':{'row':{'feed':'prtimes','url':other},'attempts':0}}
        self.assertEqual(j.separate_body_order(mock,list(mock),2,jma_limit=0,other_limit=2),['b'])

    def test_official_no_warning_kind_omits_name_and_code(self):
        # Actual VPWW53/VPWW59 format: explicit no-warning Status, empty
        # Name and Code are valid and are not an implicit release.
        q=make_q(name='',code='',status='発表警報・注意報はなし')
        facts,mode=j.warning_facts(q)
        self.assertEqual(mode,'system')
        self.assertEqual(facts[0]['phenomenon'],'')
        self.assertEqual(facts[0]['status'],'発表警報・注意報はなし')
        # Missing names/codes for a real alert still fail.
        self.assertIsNone(j.warning_facts(make_q(name='',code='',status='発表')))
        with tempfile.TemporaryDirectory() as d:
            state=Path(d);key=p.archive(state,q);db={'a':row(q,key)}
            db['a']['jma_ai_lane']=True
            original=state/'jma_system_records';original.mkdir()
            old={'mode':'ai','facts':[],'body_key':key,'recorded_at':NOW}
            (original/(key+'.json')).write_text(json.dumps(old))
            (state/'jma_system_index.json').write_text(json.dumps({key:{'mode':'ai','track_keys':[]}}))
            stats=j.triage(state,db,p.body,now=NOW)
            self.assertEqual(stats['reduced'],1)
            self.assertEqual(stats['reconsidered_verified_bodies'],1)
            self.assertEqual(db['a']['state'],'jma_system_tracked')
            self.assertNotIn('jma_ai_lane',db['a'])
            self.assertEqual(json.loads((original/(key+'.json')).read_text()),old)
            self.assertEqual(stats['tracked_case_keys'],0)
            self.assertTrue((original/(key+'.v'+str(j.PARSER_VERSION)+'.json')).exists())

    def test_quantity_only_and_explicit_warning_downgrade(self):
        q=make_q(status='継続',extra='<ChangeStatus>'+j.QUANTITY_ONLY+'</ChangeStatus>')
        f,mode=j.warning_facts(q);self.assertEqual(mode,'system')
        self.assertEqual(f[0]['change_status'],j.QUANTITY_ONLY)
        downgrade=make_q(status='警報から注意報',idx=1)
        f,mode=j.warning_facts(downgrade);self.assertEqual(mode,'ai')
        self.assertEqual(f[0]['status'],'警報から注意報')
        with tempfile.TemporaryDirectory() as d:
            state=Path(d);a=p.archive(state,q);b=p.archive(state,downgrade)
            db={'a':row(q,a),'b':row(downgrade,b),'protected':row(q,a)}
            db['a'].update(state='review',reason='prior_case_missing',raw_answer={'old':'preserve'},jma_ai_ever=True)
            db['b'].update(state='review',reason='jma_large_verified_body_needs_structured_adjudication')
            db['protected'].update(state='review',reason='prior_case_missing',editorial_correction='manual')
            protected=copy.deepcopy(db['protected'])
            stats=j.triage(state,db,p.body,now=NOW)
            self.assertEqual(stats['reduced'],1)
            self.assertEqual(db['a']['state'],'jma_system_tracked')
            self.assertEqual(db['a']['raw_answer'],{'old':'preserve'})
            self.assertTrue(db['a']['jma_ai_ever'])
            self.assertEqual(db['b']['state'],'review')
            self.assertEqual(db['protected'],protected)
            self.assertEqual(j.triage(state,db,p.body,now=NOW)['reduced'],0)

    def test_explicit_operator_advisory_keeps_previous_correction(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            state=Path(d);q=make_q(status='解除');key=p.archive(state,q)
            prior=row(q,key);prior.update(state='review',reason='jma_warning_release_not_new',editorial_correction='old-audit',previous_event_id='withdrawn')
            db={'x':prior}
            with patch.object(j,'OPERATOR_ADVISORY_KEYS',{key}):
                self.assertEqual(j.triage(state,db,p.body,now=NOW)['reduced'],1)
            self.assertEqual(prior['state'],'jma_system_tracked')
            self.assertEqual(prior['editorial_correction'],'old-audit')
            self.assertEqual(prior['previous_event_id'],'withdrawn')
            self.assertEqual(prior['operator_review']['decision'],'official_advisory_private')

    def test_machine_earthquake_exact_event_id_and_publication_guard(self):
        from datetime import datetime,timezone
        def quake(idx=1,mag='2.6',maxint='1',report='2026-12-25T17:11:00+09:00',eid='20261225170909',origin='2026-12-25T17:09:00+09:00',area='熊本県天草・芦北地方',info='発表'):
            raw=f'<Report><Control><Title>震源・震度に関する情報</Title><Status>通常</Status><PublishingOffice>気象庁</PublishingOffice></Control><Head><Title>震源・震度情報</Title><ReportDateTime>{report}</ReportDateTime><EventID>{eid}</EventID><InfoType>{info}</InfoType><InfoKind>地震情報</InfoKind></Head><Body><Earthquake><OriginTime>{origin}</OriginTime><Hypocenter><Area><Name>{area}</Name><Code>743</Code></Area></Hypocenter><Magnitude type="Mj">{mag}</Magnitude></Earthquake><Intensity><Observation><MaxInt>{maxint}</MaxInt></Observation></Intensity></Body></Report>'
            url=f'https://www.data.jma.go.jp/developer/xml/data/20261225081137_{idx}_VXSE53_270000.xml'
            return {'feed':'jma_eqvol','source_url':url,'rss_title':'震源・震度に関する情報','body_kind':'official_xml','publisher':'気象庁','date':report,'body':compact_xml(raw),'source_refs':[url]}
        now=datetime(2026,12,25,10,tzinfo=timezone.utc)
        q=quake();f=j.earthquake_fact(q)
        self.assertEqual(f['event_id'],'20261225170909')
        self.assertEqual(f['max_intensity'],'1')
        self.assertIsNone(j.earthquake_fact(quake(info='訂正')))
        self.assertIsNone(j.earthquake_fact(quake(info='取消')))
        self.assertIsNone(j.earthquake_fact(quake(maxint='不明')))
        with tempfile.TemporaryDirectory() as d:
            state=Path(d);db={};events=[];public=[];outbox={}
            a=p.archive(state,q);db['a']=row(q,a)
            j.triage(state,db,p.body,now=NOW)
            self.assertEqual(db['a']['jma_system']['mode'],'earthquake_machine_candidate')
            self.assertFalse(db['a'].get('jma_ai_lane'))
            rc=p.machine_quake_publications(state,db,events,public,outbox,now)
            self.assertEqual(rc['published_rows'],1)
            self.assertEqual(len(public),1)
            self.assertTrue(db['a']['jma_system_publication'])
            self.assertEqual(public[0]['jma_quake_id'],'20261225170909')
            self.assertIn('M2.6',public[0]['summary'])
            self.assertEqual(public[0]['articles'][0]['description'],'')
            self.assertEqual(public[0]['lifecycle'],'active')
            q2=quake(idx=2,mag='2.8',maxint='2',report='2026-12-25T17:13:00+09:00')
            db['b']=row(q2,p.archive(state,q2))
            j.triage(state,db,p.body,now=NOW)
            rc=p.machine_quake_publications(state,db,events,public,outbox,now)
            self.assertEqual(rc['published_rows'],1)
            self.assertEqual(len(public),1)
            self.assertEqual(len(public[0]['articles']),2)
            self.assertIn('M2.8',public[0]['summary'])
            self.assertEqual(public[0]['progress_count'],1)
            q3=quake(idx=3,mag='3.5',report='2026-12-25T17:15:00+09:00',area='熊本県熊本地方')
            db['c']=row(q3,p.archive(state,q3));j.triage(state,db,p.body,now=NOW)
            rc=p.machine_quake_publications(state,db,events,public,outbox,now)
            self.assertEqual(rc['published_rows'],0)
            self.assertEqual(rc['ai_fallback_rows'],1)
            self.assertEqual(db['c']['state'],'ready')
            self.assertIn('M2.8',public[0]['summary'])
            self.assertEqual(len(public),1)
