import copy,json,os,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial_v4'))
import production as p
import prtimes_system as s
from unittest.mock import patch

def q(title,body,kind='イベント',feed='prtimes'):
 return {'id':'fixture','feed':feed,'publisher':'テスト発行者','rss_title':title,'date':'2026-12-26T03:00:00Z','source_url':'https://prtimes.com/main/html/rd/p/000000001.000000999.html','body_kind':'publisher_article_body','case_candidates':[],'body':title+' テスト発行者  '+body+' '+('通常のご案内です。'*40)+' すべての画像 種類 '+kind+' ビジネスカテゴリ その他 キーワード テスト'}
def item(a):
 return {'row':{'feed':a['feed'],'title':a['rss_title'],'url':a['source_url'],'date':a['date']},'body_key':p.payload_id(a),'state':'ready','first_seen_at':'2026-12-26T03:00:00+00:00','attempts':1}

class PRTimesSystem(unittest.TestCase):
 def test_routine_full_body_evidence_only(self):
  campaign=q('年末限定 半額キャンペーン','キャンペーン実施期間:12月末まで 通常価格から50%OFFで対象商品を購入いただけます。','キャンペーン')
  webinar=q('再放送 ウェビナーを開催します','こちらのウェビナーを再放送します。詳細・参加申込はこちら。')
  lecture=q('広報講座のご案内','実施時期:1月29日 参加費:無料 講師を紹介します。','商品サービス')
  stream=q('ライブ配信決定','視聴ページ:案内です。見逃し配信もあります。月額会員が視聴できます。','商品サービス')
  education=q('看護学生がふれあい体験','授業科目の一環として学生が実施しました。当日の授業の様子。')
  for a in (campaign,webinar,lecture,stream,education):self.assertIsNotNone(s.explain(a))
  # Headline or metadata alone is never enough.
  self.assertIsNone(s.explain(q(campaign['rss_title'],'情報がありません。','キャンペーン')))
  self.assertIsNone(s.explain(campaign|{'body_kind':'rss_summary'}))
  self.assertIsNone(s.explain(campaign|{'feed':'egov_list'}))
  self.assertIsNone(s.explain(campaign|{'body':campaign['body'].replace('種類 キャンペーン','種類 経営情報')}))
 def test_material_disaster_policy_business_facts_never_excluded(self):
  for detail in ('資金調達を実施しました','第三者割当増資を実施しました','市の公共事業を受注しました','協定を締結しました','製品不具合による自主回収','通信障害の復旧','条例改正による正式な制度開始','大規模な災害支援','情報漏えいを発表しました','事業撤退を発表しました'):
   x=q('年末限定 半額キャンペーン','実施期間:12月末まで 通常価格から半額。'+detail,'キャンペーン')
   self.assertIsNone(s.explain(x),detail)
  new=q('新ブランドを立ち上げました','講座とライブ配信を開始。視聴ページ・見逃し配信・月額会員。','商品サービス')
  self.assertIsNone(s.explain(new))
 def test_source_group_protection_and_idempotence(self):
  a=q('年末半額キャンペーン','実施期間:今月まで 通常価格より半額。','キャンペーン')
  row=item(a);db={'one':copy.deepcopy(row),'two':copy.deepcopy(row)}
  protected=copy.deepcopy(db);protected['two']['raw_answer']={'keep':True}
  self.assertEqual(s.triage(protected,lambda _:a,'now')['machine_excluded_this_run'],0)
  bad=copy.deepcopy(db);bad['two']['row']['url']='https://example.org'
  self.assertEqual(s.triage(bad,lambda _:a,'now')['machine_excluded_this_run'],0)
  stats=s.triage(db,lambda _:a,'now');self.assertEqual(stats['machine_excluded_this_run'],2);self.assertEqual(stats['waiting_ai'],0)
  self.assertEqual(db['one']['state'],'excluded');self.assertEqual(db['one']['prtimes_machine']['body_key'],row['body_key'])
  self.assertEqual(s.triage(db,lambda _:a,'later')['machine_excluded_this_run'],0)
 def test_fair_order_without_new_budget_or_starvation(self):
  db={}
  for i,feed in enumerate(('prtimes','prtimes','prtimes','jma_extra','egov_list','stv')):
   db[i]={'row':{'feed':feed},'state':'ready'}
  order=s.general_body_order(db,list(db))
  self.assertEqual(order,[3,4,0,5,1,2])
  self.assertEqual([i for i,v in s.ai_order(db,lambda pair:pair[0])],[3,4,0,5,1,2])
 def test_production_saved_full_body_mechanical_exclusion_no_ai(self):
  a=q('年末半額キャンペーン','実施期間:今月まで 通常価格より半額。','キャンペーン')
  with tempfile.TemporaryDirectory() as d:
   cwd=os.getcwd()
   try:
    os.chdir(d);state=Path('state');key=p.archive(state,a)
    p.atomic_save(state/'queue.json',{'one':item(a)})
    r=p.run(state,collect=False,allow_ai=False,ask_fn=lambda _:self.fail('machine route makes no AI call'))
    saved=json.loads((state/'queue.json').read_text())['one']
    self.assertEqual(saved['state'],'excluded');self.assertEqual(p.body(state,key),a)
    self.assertEqual(r['prtimes_system']['machine_excluded_this_run'],1)
    self.assertEqual(r['prtimes_ai_calls'],0)
    self.assertEqual(r['published_updates'],0)
   finally:os.chdir(cwd)

 def test_mismatched_machine_proof_reopens_not_reexcludes(self):
  a=q('年末半額キャンペーン','実施期間:今月まで 通常価格より半額。','キャンペーン')
  db={'one':item(a)}
  s.triage(db,lambda _:a,'first')
  db['one']['prtimes_machine']['anchors']=['wrong']
  stats=s.triage(db,lambda _:a,'second')
  self.assertEqual(stats['machine_requeued_this_run'],1)
  self.assertEqual(stats['machine_excluded_this_run'],0)
  self.assertEqual(db['one']['state'],'ready')
  self.assertEqual(len(db['one']['prtimes_machine_history']),1)

 def test_official_or_offline_is_not_a_discount_and_new_channel_is_protected(self):
  a=q('オフィシャル先行受付開始','会費・料金は税込。購入いただけます。期間中。')
  self.assertIsNone(s.explain(a))
  b=q('音楽フェス オフィシャル先行受付開始','チケット先行情報、公演概要、会場、料金は税込。')
  self.assertEqual(s.explain(b)['reason'],'routine_entertainment_event')
  for title in ('新店オープン記念10%OFFキャンペーン','新しいECオープン記念10%OFFキャンペーン'):
   x=q(title,'実施期間:期間限定で通常価格より10%OFF。対象商品を購入いただけます。','キャンペーン')
   self.assertIsNone(s.explain(x))

 def test_specific_entertainment_catalogue_or_episode_only(self):
  cases=[
   ('新連載の連載配信スタート','第1話は無料。作品1話URL: https://example.com/episode','漫画・アニメ'),
   ('ドラマ全話見放題配信開始','ドラマ概要、配信ページ、あらすじを掲載。','テレビ・CM 芸能'),
   ('ライブDVDとCD発売決定','発売日: 1月27日、品番: A123、価格: 3000円、収録内容。','音楽 芸能'),
  ]
  for title,body,cat in cases:
   a=q(title,body,'商品サービス')
   a['body']=a['body'].replace('ビジネスカテゴリ その他','ビジネスカテゴリ '+cat)
   self.assertEqual(s.explain(a)['reason'],'routine_media_release')
   for fact in ('新たな配信サービスを開始する。','配信権を取得した。','資金調達を行った。','サービス終了を発表した。','会社を設立した。'):
    self.assertIsNone(s.explain(a|{'body':a['body'].replace('すべての画像',fact+' すべての画像')}))
   self.assertIsNone(s.explain(a|{'body':a['body'].replace('ビジネスカテゴリ '+cat,'ビジネスカテゴリ その他')}))

 def test_routine_merchandise_requires_existing_catalogue_and_no_business_change(self):
  a=q('アニメ作品の限定グッズ発売決定','商品詳細 サイズ:10cm 素材:綿 価格1,000円(税込) 受注期間:今月中 お届け予定日:来月 販売店舗:既存オンラインストア','商品サービス')
  a['body']=a['body'].replace('ビジネスカテゴリ その他','ビジネスカテゴリ 漫画・アニメ EC・通販')
  self.assertEqual(s.explain(a)['reason'],'routine_merchandise_release')
  for phrase in ('商品詳細','サイズ','素材','1,000円(税込)','受注期間','お届け予定日','オンラインストア'):
   self.assertIsNone(s.explain(a|{'body':a['body'].replace(phrase,'')}),phrase)
  for fact in ('通販サイトをオープンした。','オンラインストアを新規開設した。','新たな販路を確立した。','新しい公式オンラインストアで開始した。','通販サイトを新たにオープンした。','市の公共事業を受注した。','ライセンス契約を締結した。','販売権を取得した。','共同開発を開始した。','資金調達を行った。','自主回収を開始した。'):
   self.assertIsNone(s.explain(a|{'body':a['body'].replace('すべての画像',fact+' すべての画像')}),fact)
  self.assertIsNone(s.explain(a|{'rss_title':'新規ECショップオープンとグッズ発売決定'}))

 def test_feed_timestamp_aliases_and_exact_body_deduplication(self):
  a=q('年末半額キャンペーン','実施期間:今月まで 通常価格より半額。','キャンペーン')
  b=a|{'date':'2026-12-27T03:00:00Z'}
  first=item(a);second=item(b);alias=copy.deepcopy(first);alias['row']['date']=b['date']
  bodies={p.payload_id(x):x for x in (a,b)}
  db={'first':first,'second':second,'alias':alias}
  stats=s.triage(db,bodies.get,'now')
  self.assertEqual(stats['machine_excluded_this_run'],3)
  self.assertEqual(stats['exact_body_keys_coalesced_this_run'],1)
  self.assertEqual(stats['waiting_unique_before'],2)
  self.assertEqual(stats['waiting_ai_unique'],0)
  self.assertEqual(second['prtimes_exact_body_aliases'][0]['original_body_key'],p.payload_id(b))
  self.assertEqual(second['body_key'],p.payload_id(a))
  self.assertEqual(s.triage(db,bodies.get,'later')['machine_excluded_this_run'],0)
  self.assertEqual(s.triage(db,bodies.get,'later')['machine_requeued_this_run'],0)
  # No valid archive timestamp anchor means no machine exclusion.
  x=item(a);x['row']['date']=b['date']
  self.assertEqual(s.triage({'x':x},bodies.get,'now')['machine_excluded_this_run'],0)
  # Different body text, publisher, or a previously adjudicated item never merges.
  for variant in (b|{'body':b['body']+'事業を開始する。'},b|{'publisher':'違う企業'},b|{'source_refs':['https://example.org']}):
   d={'a':item(a),'b':item(variant)}
   bs={p.payload_id(z):z for z in (a,variant)}
   self.assertEqual(s.triage(d,bs.get,'now')['exact_body_keys_coalesced_this_run'],0)
  d={'a':item(a),'b':item(b)};d['b']['raw_answer']={'keep':True}
  self.assertEqual(s.triage(d,bodies.get,'now')['exact_body_keys_coalesced_this_run'],0)

 def test_exact_duplicates_reduce_unique_ai_not_rows_when_material(self):
  a=q('新会社設立のお知らせ','新会社を設立しました。','経営情報')
  b=a|{'date':'2026-12-27T03:00:00Z'}
  bs={p.payload_id(z):z for z in (a,b)}
  d={'a':item(a),'b':item(b)}
  stats=s.triage(d,bs.get,'now')
  self.assertEqual(stats['waiting_ai'],2)
  self.assertEqual(stats['waiting_ai_unique'],1)
  self.assertEqual(stats['waiting_ai_duplicate_rows'],1)
  self.assertEqual(stats['machine_excluded_this_run'],0)

 def test_extra_rules_require_verified_content_and_protect_material(self):
  examples=[
   ('英会話の新刊発売','書籍概要 ISBN: 978-1234567890 定価: 1,800円','商品サービス','雑誌・本・出版物','routine_book_release'),
   ('菓子の新商品発売','商品概要 内容量: 100g 価格: 500円 発売日:1月2日','商品サービス','食品・お菓子','routine_consumer_product'),
   ('既存ドラマを放送','番組情報 出演: テスト 視聴はこちら https://example.com','その他','テレビ・CM','routine_media_release'),
   ('ライブ公演を開催','開催日:1月2日 会場:劇場 チケット:販売中','イベント','音楽','routine_entertainment_event'),
  ]
  for title,details,kind,cat,reason in examples:
   a=q(title,details,kind);a['body']=a['body'].replace('ビジネスカテゴリ その他','ビジネスカテゴリ '+cat)
   self.assertEqual(s.explain(a)['reason'],reason)
   for material in ('新会社を設立する。','行政との協定を結ぶ。','新たな事業を始める。','新規契約を交わす。','配信権を取得。','行政処分の発表。','通信障害の復旧。'):
    self.assertIsNone(s.explain(a|{'body':a['body'].replace('すべての画像',material+' すべての画像')}),material)
   self.assertIsNone(s.explain(a|{'body_kind':'rss_summary'}))
