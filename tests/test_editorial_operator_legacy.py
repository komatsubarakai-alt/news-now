import copy,json,tempfile,sys,unittest
from unittest.mock import patch
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import operator_legacy as l
from pending_triage import group_key

class OperatorLegacyTests(unittest.TestCase):
    def test_finite_sources_are_only_existing_approved_hosts(self):
        db={};now='2026-12-26T00:00:00+09:00'
        self.assertEqual(l.prepare_sources(db,p.merge_rows,now),11)
        self.assertTrue(all(x['operator_manual_source'] for x in db.values()))
        self.assertEqual(l.prepare_sources(db,p.merge_rows,now),0)
        self.assertEqual(len(db),11)
        self.assertFalse(any('news.google.com' in x['row']['url'] for x in db.values()))
    def test_operator_only_cannot_call_paid_ai(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,'operator_fetch_must_be_finite_unpaid'):
                p.run(Path(d),reader=object(),collect=False,allow_ai=True,manual_legacy=True,operator_fetch=True)
    def test_legacy_manual_review_records_are_preserved_and_source_gate_is_explicit(self):
        with tempfile.TemporaryDirectory() as d:
            st=Path(d)
            article={'url':'https://news.google.com/rss/articles/test','title':'旧報道','published':'2026-10-07T12:00:00+09:00','description':'見出しのみ'}
            group={'articles':[article],'event_name':'旧報道','category':'政策・制度','summary':'元の記録'}
            k=group_key(group)
            record={'status':'manual_review','group':group,'reason':'article_identity_unproved'}
            p.atomic_save(st/'tracking_triage.json',{'items':{k:record}})
            actual={'event_id':l.SCHOOL_EVENT,'publication_status':'published','event_name':'札幌で給食無償化後に「給食が少ない」との相談増加','articles':[]}
            with patch.object(l,'SCHOOL_KEYS',(k,)):
                first=l.adjudicate_legacy(st,{},[actual],p.body,'now',repo_root=st)
                self.assertEqual(first['waiting'],1)
                source=l.source_rows()[0]
                q={'feed':source['feed'],'publisher':source['publisher'],'source_url':source['url'],'rss_title':source['title'],'date':source['date'],'body_kind':'publisher_article_body','body':'市長は給食費の無償化に際して基準が変わらず量や献立は変化していないと説明した。'}
                key=p.archive(st,q)
                db={'new':{'row':source,'state':'operator_source_verified','body_key':key}}
                second=l.adjudicate_legacy(st,db,[actual],p.body,'later',repo_root=st)
                self.assertEqual(second['official_evidence_linked'],1);self.assertEqual(second['waiting'],0)
                self.assertEqual(p.load(st/'tracking_triage.json',{})['items'][k],record)
                saved=p.load(st/l.LEDGER,{})['records'][k]
                self.assertEqual(saved['event_id'],l.SCHOOL_EVENT);self.assertEqual(saved['verified_body_keys'],[key])

    def test_finite_duplicate_plan_keeps_sources_and_recovers(self):
        now='2026-12-26T07:39:00+09:00'
        with tempfile.TemporaryDirectory() as d:
            st=Path(d)
            a={'event_id':'a','event_name':'同一案件','category':'政策・制度','publication_status':'published','articles':[{'url':'https://example.test/a','title':'報告'}]}
            b={**copy.deepcopy(a),'event_id':'b','articles':[{'url':'https://example.test/b','title':'続報'}]}
            plan=[('a','b',l._hash(a),l._hash(b),[],[],'verified')]
            base=[a,b];e=copy.deepcopy(base);v=copy.deepcopy(base);out={}
            with patch('merge_safety.validate_saved_update'),patch('publication_safety.publication_issues',return_value=[]):
                self.assertEqual(l.reconcile_public_duplicates(st,e,v,out,now,plan),1)
                self.assertEqual(len(v),1)
                self.assertEqual(e[1]['articles'],b['articles'])
                self.assertEqual(e[1]['merged_into'],'a')
                self.assertEqual(len(e[0]['articles']),2)
                self.assertEqual(l.reconcile_public_duplicates(st,e,v,out,now,plan),0)
                v=copy.deepcopy(base)
                self.assertEqual(l.reconcile_public_duplicates(st,e,v,out,now,plan),1)
                self.assertEqual(v,[e[0]])
                self.assertEqual(l.reconcile_public_duplicates(st,e,v,out,now,plan),0)
                altered=copy.deepcopy(base);altered[1]['event_name']='異なる版'
                self.assertEqual(l.reconcile_public_duplicates(st,altered,copy.deepcopy(altered),{},now,plan),0)

    def test_unapproved_cross_category_merge_is_not_inferred(self):
        with tempfile.TemporaryDirectory() as d:
            st=Path(d)
            a={'event_id':'case-a','event_name':'同一候補','category':'地域・インフラ','articles':[{'url':'https://example.test/a'}]}
            b={'event_id':'case-b','event_name':'同一候補','category':'事件・事故','articles':[{'url':'https://example.test/b'}]}
            base=[a,b]; e=copy.deepcopy(base);v=copy.deepcopy(base);o={}
            plan=[('case-a','case-b',l._hash(a),l._hash(b),[],[],'verified')]
            with patch('merge_safety.validate_saved_update'),patch('publication_safety.publication_issues',return_value=[]):
                self.assertEqual(l.reconcile_public_duplicates(st,e,v,o,'now',plan),0)
                self.assertEqual(v,base)
                with patch.object(l,'_LEGACY_CATEGORY_OVERRIDE',('case-a','case-b',l._hash(a),l._hash(b),a['category'],b['category'])):
                    self.assertEqual(l.reconcile_public_duplicates(st,e,v,o,'now',plan),1)
                    self.assertEqual(v[0]['category'],'地域・インフラ')
                    self.assertEqual(e[1]['category'],'事件・事故')

    def test_exact_group_merges_all_members_or_none(self):
        with tempfile.TemporaryDirectory() as d:
            st=Path(d)
            base=[{'event_id':k,'event_name':'同一案件','category':'政策・制度','articles':[{'url':'https://example.test/'+k,'title':'報告'}]} for k in ('a','b','c')]
            plan=[('a',b['event_id'],l._hash(base[0]),l._hash(b),[],[],'verified') for b in base[1:]]
            altered=copy.deepcopy(base);altered[2]['event_name']='異なる版'
            with patch('merge_safety.validate_saved_update'),patch('publication_safety.publication_issues',return_value=[]):
                self.assertEqual(l.reconcile_public_duplicates(st,altered,copy.deepcopy(altered),{},'now',plan),0)
                self.assertNotIn('merged_into',altered[1])
                e=copy.deepcopy(base);v=copy.deepcopy(base);o={}
                self.assertEqual(l.reconcile_public_duplicates(st,e,v,o,'now',plan),2)
                self.assertEqual(len(v),1);self.assertEqual(len(v[0]['articles']),3)
                self.assertEqual([x['merged_into'] for x in e[1:]],['a','a'])
                self.assertEqual(l.reconcile_public_duplicates(st,e,v,o,'now',plan),0)
                e2=copy.deepcopy(base);v2=copy.deepcopy(base);o2=copy.deepcopy(o)
                p.apply_outbox(e2,v2,o2)
                self.assertEqual(l.reconcile_public_duplicates(st,e2,v2,o2,'now',plan),2)
                self.assertEqual(v2,v)
                self.assertEqual(l.reconcile_public_duplicates(st,e2,v2,o2,'now',plan),0)
    def test_unrelated_revision_cannot_receive_specific_manual_fact_repair(self):
        e={'event_id':'cd3f5f7e-7ba9-4e72-886f-550866a8433d','summary':'different revision'}
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(l.repair_legacy_subject_error(Path(d),[e],[copy.deepcopy(e)],{},'now'),0)

    def test_manual_direct_review_does_not_publish_or_close_changed_group(self):
        from operator_review import review_revision
        with tempfile.TemporaryDirectory() as d:
            st=Path(d)
            article={'url':'https://news.google.com/rss/articles/test','title':'旧報道','published':'2026-10-07T12:00:00+09:00','description':'見出しのみ'}
            group={'articles':[article],'event_name':'旧報道','category':'災害','summary':'元の記録'}
            k=group_key(group)
            record={'status':'manual_review','group':group,'reason':'article_identity_unproved'}
            p.atomic_save(st/'tracking_triage.json',{'items':{k:record}})
            event={'event_id':'one','publication_status':'published','articles':[{'url':'https://example.test/existing'}]}
            original=copy.deepcopy(event)
            with patch.object(l,'_DIRECT_READ_DECISIONS',[((k,),'one',['https://example.test/original'],'verified')]),patch.object(l,'_EXPECTED_REVISION',{k:(l._hash(group),review_revision(record))}):
                self.assertEqual(l.adjudicate_legacy(st,{},[event],p.body,'now',repo_root=st)['waiting'],0)
                self.assertEqual(event,original)
                self.assertEqual(l.adjudicate_legacy(st,{},[event],p.body,'again',repo_root=st)['waiting'],0)
                record['reason']='changed';p.atomic_save(st/'tracking_triage.json',{'items':{k:record}})
                self.assertEqual(l.adjudicate_legacy(st,{},[event],p.body,'later',repo_root=st)['waiting'],1)

    def test_last_manual_reviews_keep_verified_cases_pending_and_only_close_exact_exclusions(self):
        from operator_review import review_revision
        with tempfile.TemporaryDirectory() as d:
            st=Path(d)
            recs={}
            for j in range(2):
                group={'articles':[{'url':'https://news.google.com/rss/articles/'+str(j)}],'event_name':'旧報道','category':'政策・制度','summary':'元の記録'}
                k=group_key(group)
                recs[k]={'status':'manual_review','group':group,'reason':'uncertain_or_invalid_evidence'}
            a,b=recs
            expected={k:(l._hash(v['group']),review_revision(v)) for k,v in recs.items()}
            results={a:('excluded_no_actual_new_change',['https://example.test/forecast'],'verified forecast only'),
                     b:('verified_new_case_publication_pending',['https://example.test/actual'],'verified new event; not yet public')}
            p.atomic_save(st/'tracking_triage.json',{'items':recs})
            with patch.object(l,'_REMAINING_REVIEW_REVISIONS',expected),patch.object(l,'_REMAINING_REVIEW_RESULTS',results):
                first=l.adjudicate_legacy(st,{},[],p.body,'now',repo_root=st)
                self.assertEqual(first['waiting'],1)
                self.assertEqual(first['manual_direct_source_excluded'],1)
                self.assertEqual(first['investigated_waiting'],1)
                saved=p.load(st/l.LEDGER,{})['records']
                self.assertEqual(saved[a]['status'],'manual_direct_source_excluded')
                self.assertEqual(saved[b]['status'],'waiting')
                self.assertEqual(saved[b]['source_review_outcome'],'verified_new_case_publication_pending')
                self.assertNotIn('event_id',saved[b])
                self.assertEqual(p.load(st/'tracking_triage.json',{})['items'],recs)
                l.adjudicate_legacy(st,{},[],p.body,'again',repo_root=st)
                self.assertEqual(p.load(st/l.LEDGER,{})['records'],saved)
                recs[a]['reason']='changed revision'
                p.atomic_save(st/'tracking_triage.json',{'items':recs})
                after=l.adjudicate_legacy(st,{},[],p.body,'later',repo_root=st)
                self.assertEqual(after['waiting'],2)
                self.assertEqual(after['manual_direct_source_excluded'],0)
                self.assertNotIn('source_review_outcome',p.load(st/l.LEDGER,{})['records'][a])

                # A new manual finding on the same revision retains the
                # complete prior review and is idempotent on subsequent runs.
                old=p.load(st/l.LEDGER,{})['records'][b]
                results[b]=('excluded_no_actual_new_change',['https://example.test/actual','https://example.test/official'],'verified no policy decision')
                revised=l.adjudicate_legacy(st,{},[],p.body,'new-finding',repo_root=st)
                self.assertEqual(revised['waiting'],1)
                self.assertEqual(revised['manual_direct_source_excluded'],1)
                new=p.load(st/l.LEDGER,{})['records'][b]
                self.assertEqual(new['source_review_history'],[{f:old[f] for f in ('source_review_outcome','source_review_urls','source_review_note','source_reviewed_at')}])
                self.assertEqual(new['source_review_outcome'],'excluded_no_actual_new_change')
                l.adjudicate_legacy(st,{},[],p.body,'again',repo_root=st)
                self.assertEqual(p.load(st/l.LEDGER,{})['records'][b],new)

    def test_bear_table_requires_exact_observation_row_and_page_revision(self):
        from personal_sources import verified_detail
        r=next(x for x in l.source_rows() if x['url']==l.BEAR_URL)
        html='''<html><head></head><body><main><p>更新日：2026年11月10日</p><h1>札幌市南区ヒグマ出没情報</h1><table><tr><th>No.</th><th>日時</th><th>場所</th><th>地図</th><th>内容</th></tr>
        <tr><td>29</td><td>2026年10月16日（金曜日）16時14分</td><td>南区藤野803番地付近</td><td>地図 （グーグルマップへのリンク）</td><td>ヒグマを目撃</td></tr>
        <tr><td>28</td><td>2026年10月11日（日曜日）06時50分</td><td>南区定山渓無番地（無意根山登山口第2ゲートから東に約500mの道路上）</td><td>地図 （グーグルマップへのリンク）</td><td>ヒグマを目撃</td></tr>
        </table></main></body></html>'''
        def obs(value):return {'data':value.encode(),'status':200,'permitted':True,'url':l.BEAR_URL,'media_type':'text/html','content_type':'text/html;charset=utf-8','observed_at':'2026-12-27T00:00:00+09:00'}
        rec,full=verified_detail(r,lambda url:obs(html))
        self.assertIn(l.BEAR_PROOF,full.splitlines())
        with self.assertRaisesRegex(ValueError,'sapporo_observation_table_identity_unverified'):
            verified_detail(r,lambda url:obs(html.replace('更新日：2026年11月10日','更新日：2026年12月1日')))
        with tempfile.TemporaryDirectory() as d:
            st=Path(d);now=datetime(2026,12,27,tzinfo=timezone.utc);e=[];pub=[];out={}
            def entry(text):
                rec,body=verified_detail(r,lambda url:obs(text))
                q={'feed':rec['feed'],'publisher':rec['publisher'],'source_url':rec['url'],'rss_title':rec['title'],'date':rec['date'],'body_kind':'publisher_article_body','body':body,'source_refs':rec['source_refs']}
                key=p.archive(st,q)
                return {'bear':{'row':r,'state':'ready','operator_manual_source':True,'body_key':key}}
            # Location+time in one row and a sighting in another are not proof.
            bad=html.replace('東に約500mの道路上）</td><td>地図 （グーグルマップへのリンク）</td><td>ヒグマを目撃','東に約500mの道路上）</td><td>地図 （グーグルマップへのリンク）</td><td>足跡を確認')
            self.assertEqual(p.legacy_operator_publications(st,entry(bad),e,pub,out,now),0)
            self.assertEqual(pub,[])
            db=entry(html)
            self.assertEqual(p.legacy_operator_publications(st,db,e,pub,out,now),1)
            self.assertEqual(len(pub),1)
            self.assertEqual(pub[0]['articles'][0]['description'],'')
            self.assertIn('10月11日午前6時50分',pub[0]['summary'])
            self.assertEqual(db['bear']['state'],'accepted')
            self.assertEqual(p.legacy_operator_publications(st,db,e,pub,out,now),0)

    def test_momijidai_manual_source_requires_both_verified_originals(self):
        with tempfile.TemporaryDirectory() as d:
            st=Path(d);now=datetime(2026,12,26,tzinfo=timezone.utc);db={};rows={x['url']:x for x in l.source_rows()}
            data={l.SCHOOL_URL:'もみじ台東公園跡地に市営団地を建設する案。6案を検討し、総戸数を抑え階高を下げる。今後もさらに対話を継続。もみじ台地域土地利用再編方針。', l.MOMIJI_URL:'もみじ台地域土地利用再編方針。第7回検討会議を11月20日に開催。もみじ台東公園に建設する市営住宅レイアウトの方向性。'}
            for url,text in data.items():
                r=rows[url];q={'feed':r['feed'],'publisher':r['publisher'],'source_url':url,'rss_title':r['title'],'date':r['date'],'body_kind':'publisher_article_body','body':text,'source_refs':[url]};key=p.archive(st,q);db[url]={'row':r,'state':'ready','body_key':key,'operator_manual_source':True}
            original=copy.deepcopy(db);e=[];v=[];o={};self.assertEqual(p.legacy_operator_publications(st,{l.MOMIJI_URL:copy.deepcopy(db[l.MOMIJI_URL])},e,v,o,now),0);self.assertEqual(v,[])
            self.assertEqual(p.legacy_operator_publications(st,db,e,v,o,now),1);self.assertEqual(len(v),1);self.assertEqual(v[0]['category'],'地域・インフラ');self.assertEqual(v[0]['article_count'],2);self.assertTrue(all(not a['description'] for a in v[0]['articles']));self.assertEqual(db[l.MOMIJI_URL]['state'],'accepted');self.assertNotEqual(db[l.SCHOOL_URL].get('event_id'),db[l.MOMIJI_URL]['event_id']);self.assertEqual(p.legacy_operator_publications(st,db,e,v,o,now),0)
            existing={'event_id':'existing-momiji','event_name':'もみじ台地域市営住宅再編','category':'地域・インフラ','articles':[]};self.assertEqual(p.legacy_operator_publications(st,original,[existing],[copy.deepcopy(existing)],{},now),0)

    def test_north_safari_one_case_only_with_all_official_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            st=Path(d);now=datetime(2026,12,26,tzinfo=timezone.utc);rows={x['url']:x for x in l.source_rows()};db={}
            data={l.SCHOOL_URL:'ノースサファリサッポロについて。サクセス観光側の請求が棄却された。', l.SAFARI_URLS[0]:'ノースサファリサッポロの運営会社サクセス観光に11月20日付けで履行催告。22棟の建築物が残存。冬期間の移動は現実的に難しい。', l.SAFARI_URLS[1]:'ノースサファリサッポロについて。京極町の動きは実際の動きについては承知しておりません。動物の移送は重要。サクセス観光。'}
            for u,text in data.items():
                r=rows[u];q={'feed':r['feed'],'publisher':r['publisher'],'source_url':u,'rss_title':r['title'],'date':r['date'],'body_kind':'publisher_article_body','body':text,'source_refs':[u]};key=p.archive(st,q);db[u]={'row':r,'state':'ready','body_key':key,'operator_manual_source':True}
            e=[];v=[];o={};self.assertEqual(p.legacy_operator_publications(st,{u:copy.deepcopy(db[u]) for u in l.SAFARI_URLS},e,v,o,now),0)
            self.assertEqual(p.legacy_operator_publications(st,db,e,v,o,now),1);self.assertEqual(len(v),1);self.assertEqual(v[0]['category'],'企業・組織');self.assertEqual(v[0]['article_count'],2);self.assertTrue(all(not a['description'] for a in v[0]['articles']));self.assertEqual(db[l.SAFARI_URLS[0]]['event_id'],db[l.SAFARI_URLS[1]]['event_id']);self.assertNotEqual(db[l.SCHOOL_URL].get('event_id'),db[l.SAFARI_URLS[0]]['event_id']);self.assertEqual(p.legacy_operator_publications(st,db,e,v,o,now),0)

    def test_finance_case_keeps_conditional_projection_and_three_official_sources(self):
        with tempfile.TemporaryDirectory() as d:
            st=Path(d);now=datetime(2026,12,26,tzinfo=timezone.utc);rows={x['url']:x for x in l.source_rows()};db={}
            data=dict(zip(l.FINANCE_URLS,('2026年1月28日 今後10年間の財政推計。なお210億円を要する状況。毎年の予算編成における収支不足を基金で補填し続けた場合、令和13年度には基金が枯渇する見込み。財政状況と建設事業費、令和9年度予算編成。','2026年10月29日 10月14日発表の建設事業費の抑制。財政状況を踏まえ全体の数量はやはり一定程度抑えていく必要。','令和9年度予算要求の概要(令和8年12月9日公表)。令和9年度予算編成方針(令和8年10月14日公表)。')))
            for u,text in data.items():
                r=rows[u];q={'feed':r['feed'],'publisher':r['publisher'],'source_url':u,'rss_title':r['title'],'date':r['date'],'body_kind':'publisher_article_body','body':text,'source_refs':[u]};key=p.archive(st,q);db[u]={'row':r,'state':'ready','body_key':key,'operator_manual_source':True}
            e=[];v=[];out={};partial={u:copy.deepcopy(db[u]) for u in l.FINANCE_URLS[:2]}
            self.assertEqual(p.legacy_operator_publications(st,partial,e,v,out,now),0)
            self.assertEqual(p.legacy_operator_publications(st,db,e,v,out,now),1)
            self.assertEqual(len(v),1);self.assertEqual(v[0]['category'],'政策・制度');self.assertEqual(v[0]['article_count'],3)
            self.assertIn('補い続ければ2031年度に基金が枯渇',v[0]['summary']);self.assertIn('財政破綻が確定したとの発表ではない',v[0]['summary'])
            self.assertTrue(all(not a['description'] for a in v[0]['articles']));self.assertEqual(p.legacy_operator_publications(st,db,e,v,out,now),0)
