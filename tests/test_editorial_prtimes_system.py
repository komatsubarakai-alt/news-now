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
 def test_v9_routine_whole_title_preserves_material_and_source(self):
  cases=(
   ('魔法のパスタ伊集院店、年末年始の7日間は11時から22時まで通し営業','title_seasonal_food_v9'),
   ('大阪・蛍池から石橋、豊中へ！市をまたいだ阪急沿線3駅で、70店舗がつながる79日間の飲み歩きイベント「飲みにいきたい！2027」が１月12日に開幕','title_leisure_event_v9'),
   ('谷口悟朗監督プロデュース『パリに咲くエトワール』美術展 開催決定！','title_fan_content_v9'),
   ('【ANNA SUI】2027 NEW YEAR COLLECTION','title_consumer_catalogue_v9'),
   ('【おうちにプロ】カーペット・ラグの汚れと清掃実態に関するアンケート調査','title_consumer_poll_v9'),
   ('写真教室「EOS学園」でオンデマンド配信講座を開始　プロ写真家の撮影テクニックを自分のペースで繰り返し学べる機会を提供','title_routine_promotion_v9'),
  )
  facts=('新会社設立','資金調達','業務提携','事故が発生','自治体と連携','政策制度改正','自主回収','災害支援','鉄道運休','通信障害','新サービス提供開始','価格改定','医療','研究成果','新工場','株式取得','行政処分','警察','新たな販路')
  for title,reason in cases:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],reason,title)
   for fact in facts:
    for combined in (fact+'／'+title,title+'／'+fact):
     self.assertIsNone(s.routine_v9_proof(s.normalize(combined)),combined)
     self.assertIsNone(s.title_proof(row|{'title':combined}),combined)
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key')
   db={'a':a,'b':b};old=copy.deepcopy(db);r=s.title_triage(db,'now')
   self.assertEqual((r['title_ai_wait_removed'],r['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],old[k]['row']);self.assertEqual(db[k].get('body_key'),old[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage(db,'again')['title_requeued_this_run'],0)
   for peer in (copy.deepcopy(old['a'])|{'raw_answer':{'keep':True}},copy.deepcopy(old['a'])|{'state':'accepted','event_id':'prior'},copy.deepcopy(old['a'])|{'row':row|{'title':'新会社設立と'+title}}):
    self.assertEqual(s.title_triage({'a':copy.deepcopy(old['a']),'b':peer},'now')['title_excluded_this_run'],0)
  for title in ('飲み歩きイベント中に事故が発生','医療機器の自主回収','災害時の臨時営業のお知らせ','上場企業の新規事業開始','市の政策制度についてアンケート調査','鉄道運行再開','新サービスを公開 オープニングキャンペーンで永久無料','新工場竣工の映像公開'):
   self.assertIsNone(s.routine_v9_proof(s.normalize(title)),title)

 def test_v8_exact_routine_context_never_masks_real_announcement(self):
  examples=(
   ('洋上風力・海底ケーブルの地質・地盤リスクを産総研の海底地質図で把握【1月19日、21日/無料セミナー再配信】','title_existing_course_v8'),
   ('『SCS評価制度×ひとり情シス、EDR導入・運用の壁をどう乗り越える？』というテーマのウェビナーを開催','title_existing_course_v8'),
   ('見込み顧客情報308件から30社のアポイントを獲得！「展示会DX」の自社実証で商談創出の成果を確認！','title_cultural_award_v8'),
   ('日興アイ・アール「2026年度全上場企業ホームページ充実度ランキング」にて最優秀サイトに選出','title_cultural_award_v8'),
   ('【関東初出店】濃厚抹茶スイーツブランド「MAMIDORI」が日本橋三越本店の「あんこ博覧会(R)」に2027年1月27日から期間限定出店！','title_temporary_retail_v8'),
   ('地上波タブーのニューメディア『NoBorder』最新回公開 #78','title_routine_show_v8'),
   ('Webサイト運営担当者必見！「【12月号】AI Search Magazine」を公開','title_routine_article_poll_v8'))
  for title,reason in examples:
   self.assertEqual(s.routine_v8_proof(s.normalize(title))[0],reason,title)
   for fact in (' 新工場を設立',' 自主回収を発表',' 政策制度改正',' 株式取得',' 新規事業開始',' 新店舗オープン',' 常設店を開業',' 通信障害が発生',' 業務提携'):
    self.assertIsNone(s.routine_v8_proof(s.normalize(title+fact)),(title,fact))
  for title in ('『法改正が決定しました』というテーマのウェビナーを開催','【関東初出店】スイーツブランドが常設店をオープン','社名が新規上場しホームページを公開','新技術の実証実験'):
   self.assertIsNone(s.routine_v8_proof(s.normalize(title)),title)

 def test_v7_specific_promotion_and_material_veto(self):
  examples=[
   ('広告 Amazon スマイルセール 対象製品発表','title_seasonal_discount_v7'),
   ('コラボパーカー限定予約開始','title_catalogue_v7'),
   ('バレンタインシーズンのアフタヌーンティーセットを発売','title_seasonal_food_v7'),
   ('500人調査 婚約指輪に関する意識調査','title_hobby_poll_v7'),
   ('ラジオ番組の放送300回','title_show_v7'),
   ('社内クリスマスパーティー開催','title_routine_gathering_v7')]
  for title,expected in examples:
   self.assertEqual(s.routine_v7_proof(title)[0],expected,title)
   for fact in (' 新会社を設立',' 自主回収を発表',' 道路通行止め',' 政策制度改正',' 株式取得',' 新規事業開始',' 警察の防犯情報',' 初出店',' 新サービス提供開始'):
    self.assertIsNone(s.routine_v7_proof(title+fact),(title,fact))
  for title in ('半額の新サービス提供開始','無料公開','国の制度変更について','新店舗をオープン','ウェビナーを開催','公式YouTubeで重要な事業提携を発表'):
   self.assertIsNone(s.routine_v7_proof(title),title)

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

 def test_reemitted_exact_body_recovers_previously_moved_anchor(self):
  a=q('新会社設立のお知らせ','新会社を設立しました。','経営情報')
  b=a|{'date':'2026-12-27T03:00:00Z'}
  ak,bk=p.payload_id(a),p.payload_id(b)
  bodies={ak:a,bk:b}
  db={'a':item(a),'b':item(b)}
  self.assertEqual(s.triage(db,bodies.get,'first')['exact_body_keys_coalesced_this_run'],1)
  self.assertEqual(db['b']['body_key'],ak)
  # The feed emits the same body again after its original timestamp row was
  # consolidated; the new row itself cannot anchor the old archive date.
  new=item(b);new['row']['date']='2026-12-28T03:00:00Z'
  db['new']=new
  baseline=copy.deepcopy(db)
  result=s.triage(db,bodies.get,'second')
  self.assertEqual(result['exact_body_keys_coalesced_this_run'],1)
  self.assertEqual(result['waiting_ai_unique'],1)
  self.assertEqual(result['waiting_ai'],3)
  self.assertEqual(result['machine_excluded_this_run'],0)
  self.assertEqual(db['new']['body_key'],ak)
  self.assertEqual(s.triage(db,bodies.get,'third')['exact_body_keys_coalesced_this_run'],0)
  # Missing/altered receipt or original timestamp, changed actual body or
  # publisher, and previous adjudication must all preserve separate queues.
  for altered in ('missing','digest','wrong_key','date','canonical','protected','version','publisher','refs'):
   d=copy.deepcopy(baseline);bs=copy.deepcopy(bodies)
   rec=d['b']['prtimes_exact_body_aliases'][0]
   if altered=='missing':d['b'].pop('prtimes_exact_body_aliases')
   if altered=='digest':rec['body_digest']='bad'
   if altered=='wrong_key':rec['original_body_key']='bad'
   if altered=='date':d['b']['row']['date']='2026-12-29T03:00:00Z'
   if altered=='canonical':rec['canonical_body_key']='bad'
   if altered=='protected':d['new']['raw_answer']={'keep':True}
   if altered=='version':bs[bk]['body']+='新たな業務提携を実施。'
   if altered=='publisher':bs[bk]['publisher']='別企業'
   if altered=='refs':bs[bk]['source_refs']=['https://example.org']
   self.assertEqual(s.triage(d,bs.get,'later')['exact_body_keys_coalesced_this_run'],0,altered)
   self.assertEqual(d['new']['body_key'],bk)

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

 def test_v6_verified_catalogue_specific_items_and_protection(self):
  def cat(a,name):
   return a|{'body':a['body'].replace('ビジネスカテゴリ その他','ビジネスカテゴリ '+name)}
  book=cat(q('新刊絵本発売','定価:1,540円 発売日:2026年12月28日 判型:200mm ISBN:978-4-123456-00-1 発行所:テスト書店株式会社','商品サービス'),'雑誌・本・出版物')
  book2=cat(q('エッセイ最新刊を発売','書誌情報 タイトル:新刊 著者:架空 定価:1870円 発売日:2026年12月24日 発行元:テスト出版','商品サービス'),'雑誌・本・出版物')
  food=cat(q('限定菓子が新発売','商品概要 【商品名】お菓子 【価 格】1,495円(税込) 【内 容】4枚入 【発売日】2027年1月2日 常設店舗情報 店名:テスト店 営業時間:9時〜20時 会社概要 株式会社テスト 設立:2011年12月15日 本社所在地:東京都','商品サービス'),'食品・お菓子 ギフト・花')
  color=cat(q('クロスの新色が登場','サイズ15cm×15cm の新色を含めた4カラー Amazonで詳細を見る 楽天市場で詳細を見る https://www.amazon.co.jp/stores/test https://www.rakuten.ne.jp/test','商品サービス'),'日用品・生活雑貨')
  package=cat(q('HY商品1kgサイズ発売','新しい1kgサイズを発売。1kg・588gのすべての味。商品概要 内容量 1kg 価格 5480円 発売日 2026年12月22日 公式オンラインストア 栄養成分 会社概要 会社名:株式会社テスト 設立:2020年12月21日','商品サービス'),'ダイエット・健康食品・サプリメント')
  for a,reason in [(book,'routine_book_catalogue_v6'),(book2,'routine_book_catalogue_v6'),(food,'routine_packaged_food_v6'),(color,'routine_colour_variant_v6'),(package,'routine_package_size_v6')]:
   self.assertEqual(s.explain(a)['reason'],reason)
   for fact in ('新店舗を開設しました。','市の公共事業を受注しました。','資金調達を実施。','自主回収を発表。','病気の治療を開始。','行政との協定を締結。','新しいストアを開設。','サービスの提供開始。','会社を設立した。','事業拡大を発表。','株式取得を行った。','新たな販路を確立。','不正アクセスを受けた。'):
    # Material fact anywhere in the full body overrides the routine purpose.
    modified=a|{'body':a['body'].replace('すべての画像',fact+' すべての画像')}
    self.assertIsNone(s.explain(modified), (reason,fact))
   self.assertIsNone(s.explain(a|{'body_kind':'rss_summary'}))
   self.assertIsNone(s.explain(a|{'source_url':'https://other.example/main/html/rd/p/000000001.000000999.html'}))
  for phrase in ('常設店舗情報','営業時間','4枚入','1,495円','発売日','商品名'):
   self.assertIsNone(s.explain(food|{'body':food['body'].replace(phrase,'')}),phrase)
  self.assertIsNone(s.explain(food|{'body':food['body'].replace('2011年12月15日','2026年12月15日')}))
  self.assertIsNone(s.explain(food|{'body':food['body'].replace('会社概要','発表内容')}))
  for phrase in ('定価','ISBN','発行所','発売日'):
   self.assertIsNone(s.explain(book|{'body':book['body'].replace(phrase,'')}),phrase)
  for phrase in ('楽天市場で詳細を見る','15cm×15cm'):
   self.assertIsNone(s.explain(color|{'body':color['body'].replace(phrase,'')}),phrase)
  self.assertIsNone(s.explain(package|{'body':package['body'].replace('1kg・588gのすべての味','新規処方の味')}))
  # Integration: archive and queue remain intact; paid API is unavailable.
  db={'one':item(food),'two':copy.deepcopy(item(food))}
  stats=s.triage(db,lambda _:food,'now')
  self.assertEqual(stats['machine_excluded_this_run'],2)
  self.assertEqual(stats['waiting_ai_unique'],0)
  self.assertEqual(s.triage(db,lambda _:food,'later')['machine_excluded_this_run'],0)
  self.assertEqual(s.triage(db,lambda _:food,'later')['machine_requeued_this_run'],0)

class PRTimesTitleOnly(unittest.TestCase):
 def test_title_proof_four_categories(self):
  for title,expected in (
   ('年末年始セール開催','title_promotion'),
   ('アニメ作品全話見放題配信開始','title_entertainment'),
   ('無料ウェビナー開催のお知らせ','title_routine_event'),
   ('人気商品ランキングを発表','title_routine_ranking')):
   a=q(title,'本文は未取得')
   row=item(a)['row']
   self.assertEqual(s.title_proof(row)['reason'],expected)
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://other.test/'}))
 def test_important_and_ambiguous_titles_preserved(self):
  for title in (
   '新店舗オープンのお知らせ',
   '新しいECオープン記念10%OFFキャンペーン',
   '新規サービス開始と無料ウェビナー開催',
   '企業買収を発表、人気商品ランキングを公開',
   '自治体主催の無料セミナー開催',
   '群馬県主催「空モビリティセミナー」に登壇',
   '系統用蓄電所のプロジェクトを読み解くウェビナーを開催',
   '医師アンケート調査の提供を開始',
   '新型端末の自主回収とタイムセール',
   '鉄道運休のお知らせと特別キャンペーン',
   '新しい製品を発売',
   'ウェビナー開催予定と事業参入',
   '商品ランキングに掲載された会社が破産'):
   self.assertIsNone(s.title_proof(item(q(title,'本文'))['row']),title)
 def test_approved_additional_title_rules(self):
  examples=(('新しい保護フィルムが新登場','title_consumer_goods_v2'),('人気作品のファンイベント開催決定','title_routine_event_v2'),('製品紹介のレビュー動画公開','title_ads_content_v2'),('デザインアワードで優秀賞を受賞','title_routine_award_v2'),('年末年始限定の福箱を予約開始','title_more_content_v2'))
  for title,reason in examples:
   row=item(q(title,'本文'))['row'];self.assertEqual(s.title_proof(row)['reason'],reason)
   for material in ('新会社設立','資本業務提携','事業参入','自治体主催','新技術','医療','通信障害','自主回収','価格改定','公式な制度改正','新規契約','公表した経済統計'):
    self.assertIsNone(s.title_proof(row|{'title':title+'／'+material}),(title,material))
   for mode in ('ready','waiting_body'):
    one=item(q(title,'保存原文'));one['state']=mode
    if mode=='waiting_body':one.pop('body_key')
    original=copy.deepcopy(one);db={'one':one}
    self.assertEqual(s.title_triage(db,'now')['title_excluded_this_run'],1)
    self.assertEqual(one['row'],original['row']);self.assertEqual(one.get('body_key'),original.get('body_key'))
    self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
    self.assertEqual(s.title_triage(db,'again')['title_requeued_this_run'],0)
  # Generic advertisements and new business functionality do not pass alone.
  self.assertIsNone(s.title_proof(item(q('新しいMCPサーバーも提供 ― 業界誌に広告掲載','本文'))['row']))
 def test_opening_campaign_only_and_material_protection(self):
  examples=('新店舗オープン記念 半額キャンペーン','新店オープンキャンペーン開催','開店記念キャンペーン実施','冬のごちそうは、やっぱり蟹！北海道市場の33品が楽天市場に登場。オープン記念10％OFFキャンペーン開催！')
  for title in examples:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_opening_campaign_v3',title)
   for fact in ('地域初','新工場','新会社設立','新規事業','海外進出','事業拡大','大型商業施設','医療','クリニック','公共施設','鉄道','通信障害','自治体','開発提携','雇用','新しいEC','店舗網','全国初','第2号店'):
    self.assertIsNone(s.title_proof(row|{'title':fact+'／'+title}),(title,fact))
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://other.test/'}))
   a=item(q(title,'保存原文')); b=copy.deepcopy(a); b['state']='waiting_body';b.pop('body_key')
   db={'one':a,'two':b};before=copy.deepcopy(db)
   stats=s.title_triage(db,'now')
   self.assertEqual((stats['title_ai_wait_removed'],stats['title_body_wait_removed']),(1,1))
   self.assertEqual(a['row'],before['one']['row']);self.assertEqual(a['body_key'],before['one']['body_key'])
   self.assertEqual(s.title_triage(db,'later')['title_excluded_this_run'],0)
  for title in ('オープン記念キャンペーン','新店オープン予定','開業記念のお知らせ','新しいECオープン記念10%OFFキャンペーン','公共施設オープン記念10%OFFキャンペーン','新店オープン記念・資金調達・キャンペーン'):
   self.assertIsNone(s.title_proof(item(q(title,'本文'))['row']),title)
  a=item(q('新店舗オープンキャンペーン開催','保存原文'))
  other=copy.deepcopy(a);other['row']['title']='新店舗オープン 事業拡大'
  db={'one':a,'other':other}
  self.assertEqual(s.title_triage(db,'now')['title_excluded_this_run'],0)
 def test_routine_consumer_store_advertisements(self):
  samples=('トランクルーム「スペラボ南福岡店」が1月1日にオープン！','アパレルブランドのポップアップストアが期間限定オープン！','ラーメン専門店「○○店」が新規オープン！','フィットネスジム「○○店」がリニューアルオープン')
  for title in samples:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_store_v3',title)
   for fact in ('地域初','事業参入','新会社設立','大型商業施設','自治体連携','新技術','事故発生','公共施設','医療','開業支援','新拠点','新規事業','雇用','AI','無人決済','初出店','複数店舗'):
    self.assertIsNone(s.title_proof(row|{'title':fact+'／'+title}),(title,fact))
  for title in ('新しい店舗オープン予定','カフェでゴルフオープン選手権開催','ラーメン専門店の新会社設立','ラーメン専門店の新事業で初出店'):
   self.assertIsNone(s.title_proof(item(q(title,'本文'))['row']),title)
 def test_new_rules_preserve_prior_adjudication_and_ambiguous_revision(self):
  a=item(q('新しい保護フィルムが新登場','本文'))
  for peer in (copy.deepcopy(a)|{'raw_answer':{'keep':True}},copy.deepcopy(a)|{'state':'accepted','event_id':'prior'},copy.deepcopy(a)|{'row':a['row']|{'title':'新工場を建設する'}}):
   db={'one':copy.deepcopy(a),'peer':peer};self.assertEqual(s.title_triage(db,'now')['title_excluded_this_run'],0)
  old=item(q('年末年始セール開催','本文'));db={'old':old};s.title_triage(db,'old');proof=copy.deepcopy(old['prtimes_title_machine']);s.title_triage(db,'later');self.assertEqual(old['prtimes_title_machine'],proof)
 def test_preserve_preexisting_archive_and_recheck(self):
  a=q('年末年始セール開催','本文保全')
  one=item(a);two=copy.deepcopy(one);two.pop('body_key');two['state']='waiting_body'
  db={'one':one,'two':two}
  before=one['body_key']
  result=s.title_triage(db,'now')
  self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed'],result['title_ai_unique_removed']),(1,1,1))
  self.assertEqual(one['body_key'],before);self.assertEqual(two['row']['title'],a['rss_title'])
  self.assertEqual(s.title_triage(db,'later')['title_excluded_this_run'],0)
  two['prtimes_title_machine']['anchor']='bad'
  self.assertEqual(s.title_triage(db,'later')['title_requeued_this_run'],1)
  self.assertEqual(two['state'],'waiting_body')
  self.assertEqual(s.title_triage(db,'next')['title_excluded_this_run'],0)
 def test_protect_ambiguous_revision_and_prior_answer(self):
  a=q('年末年始セール開催','本文')
  one=item(a);two=copy.deepcopy(one);two['row']['title']='新店舗開業'
  for protected in (two,copy.deepcopy(one)|{'state':'classified'},copy.deepcopy(one)|{'raw_answer':{'keep':True}}):
   db={'one':copy.deepcopy(one),'other':protected}
   self.assertEqual(s.title_triage(db,'now')['title_excluded_this_run'],0)
 def test_production_title_exclusion_no_paid_call(self):
  a=q('年末年始セール開催','本文未取得')
  with tempfile.TemporaryDirectory() as d:
   cwd=os.getcwd()
   try:
    os.chdir(d);state=Path('state');key=p.archive(state,a)
    p.atomic_save(state/'queue.json',{'one':item(a)})
    r=p.run(state,collect=False,allow_ai=False,ask_fn=lambda _:self.fail('unexpected AI call'))
    saved=json.loads((state/'queue.json').read_text())['one']
    self.assertEqual(saved['state'],'excluded');self.assertEqual(p.body(state,key),a)
    self.assertEqual(r['prtimes_system']['title_ai_wait_removed'],1)
    self.assertEqual(r['prtimes_ai_calls'],0)
   finally:os.chdir(cwd)

 def test_additional_ordinary_advertisement_titles(self):
  cases=(('【レポート無料公開】AI検索対策の疑問を解説','title_advertising_v4'),('新春 美姿勢スタートキャンペーンを開催','title_advertising_v4'),('【ライブレポート】アニバーサリーツアー公演を放送・配信','title_entertainment_v4'),('TVアニメ キャラクター抱き枕カバーが受注生産で登場','title_entertainment_v4'),('不動産投資の無料オンデマンドセミナー4本を年末年始配信','title_sales_training_v4'),('【無料ウェビナー】集客を増やす会社、受注に変える会社｜セミナーを開催','title_sales_training_v4'),('ばらジャムを初回生産400個限定販売','title_consumer_goods_v4'))
  for title,reason in cases:
   row=item(q(title,'本文'))['row'];self.assertEqual(s.title_proof(row)['reason'],reason,title)
   for material in ('資金調達','新会社設立','事業参入','新規サービス開始','自治体主催','重要な制度改正','医療','災害','通信障害','自主回収','価格改定','新規契約','地政学','警察','消防','鉄道','金融','株主','新技術','海底ケーブル','保育','安全保障','募金','ふるさと納税','選挙','国会','犯罪','暴行','労働','賃上げ'):
    self.assertIsNone(s.title_proof(row|{'title':title+'／'+material}),(title,material))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   r=s.title_triage(db,'now');self.assertEqual((r['title_ai_wait_removed'],r['title_body_wait_removed']),(1,1));self.assertEqual(a['body_key'],orig['a']['body_key']);self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   a=copy.deepcopy(orig['a']);b=copy.deepcopy(a);b['row']['title']='新会社設立と'+title;self.assertEqual(s.title_triage({'a':a,'b':b},'now')['title_excluded_this_run'],0)
  for title in ('新製品発売のお知らせ','決算のコメントを公開','新サービス提供開始','警察の防犯レポート無料公開','洋上風力の蓄電池に関する無料セミナー開催','ファンクラブ限定の個人情報流出','開運占いを提供開始し医療事業参入','自治体連携の新商品ばらジャムを限定販売','新しい企業内AIの導入'):
   self.assertIsNone(s.title_proof(item(q(title,'本文'))['row']),title)

 def test_v5_routine_pr_types_protect_material_and_archive(self):
  cases=(
   ('創業者・佐藤 読書会「企業買収と防衛策を読む」を1月12日に開催','title_routine_meetup_v5'),
   ('会社を売った人が語る経営者限定の交流会「第八回 M&A本音ナイト」を2月18日に開催','title_routine_meetup_v5'),
   ('1/19(火) 人柄でつながる経営者交流会','title_routine_meetup_v5'),
   ('消費者向け製品 操作説明会 1月20日開催','title_routine_meetup_v5'),
   ('【新規カット2点公開】最新写真集の発売記念イベントが開催決定！','title_routine_arts_v5'),
   ('会場のツアーファイナルにサプライズ出演','title_routine_arts_v5'),
   ('株式会社 サンプルの光るキャンディ発売！','title_routine_arts_v5'),
   ('国産統合型ERP「サンプル」が年間ランキング2026で第1位を獲得','title_routine_poll_v5'),
   ('別居婚って知ってる？男女300人調査','title_routine_poll_v5'),
   ('グローバル人事へ 約100のコンテンツを整理したガイドを無料公開','title_routine_guide_v5'),
   ('営業の外注は月いくら？時給・月額固定・成果報酬を比べる無料シミュレーターを公開','title_routine_guide_v5'),
   ('恋愛マッチングサービス WEB版のコミュニティにコメント機能を追加','title_minor_feature_v5'),
   ('ブランディング支援サービスの構築ツールに新たなロゴ規定ツールが登場','title_minor_feature_v5'),
   ('データカタログ「サンプル」にレビュー機能を提供開始','title_minor_feature_v5'),
  )
  material=('資金調達','新会社設立','新規事業','事業参入','業務提携','新規契約','自治体主催','制度改正','医療','災害','自主回収','通信障害','価格改定','労働','株式取得','新サービス提供開始','選挙','警察','寄付','法人化','商業施設の開業','新たな販路','研究成果','鉄道運休')
  for title,reason in cases:
   row=item(q(title,'本文'))['row']
   proof=s.title_proof(row)
   self.assertIsNotNone(proof,title)
   self.assertEqual(proof['reason'],reason,title)
   for fact in material:
    self.assertIsNone(s.title_proof(row|{'title':title+'／'+fact}),(title,fact))
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key')
   db={'a':a,'b':b};original=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],original[k]['row'])
    self.assertEqual(db[k].get('body_key'),original[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage(db,'later')['title_requeued_this_run'],0)
   for peer in (copy.deepcopy(original['a'])|{'raw_answer':{'keep':True}},copy.deepcopy(original['a'])|{'state':'accepted','event_id':'prior'},copy.deepcopy(original['a'])|{'row':row|{'title':'新会社設立と'+title}}):
    self.assertEqual(s.title_triage({'a':copy.deepcopy(original['a']),'b':peer},'now')['title_excluded_this_run'],0)

 def test_v5_ambiguous_or_material_feature_and_news_kept(self):
  for title in ('読書会の開催予定で新会社設立','政策を検討する公開読書会','新規サービスのコメント機能を追加','医療データカタログにレビュー機能を提供開始','利用者の安全性改善のためにコメント機能を追加','国産統合型ERPの事業統合決定','企業の正式な人事異動とガイドを公開','資金調達発表と経営者交流会を開催','交通インフラの操作説明会を開催','自治体主催の経営者交流会を開催','個人情報漏洩を受けレビュー機能を提供開始'):
   self.assertIsNone(s.title_proof(item(q(title,'本文'))['row']),title)

 def test_v6_narrow_routine_titles_preserve_material_and_prior_decisions(self):
  cases=(
   ('新卒採用イベント、追加日程が決定','title_routine_event_v6'),
   ('編集部が選ぶ10大建築人2027に選出','title_routine_award_v6'),
   ('新番組「サンプルラジオ」来月スタート','title_routine_program_v6'),
   ('【想定利回り12%】「美容関連商品販売ファンド」を公開','title_fund_promotion_v6'),
   ('既存製品のLINEから声で質問できる新機能を提供開始','title_minor_feature_v6'),
   ('アンブレラチャームが新登場','title_consumer_goods_v6'),
  )
  facts=('資金調達','新会社設立','新規事業','新規契約','業務提携','新サービス提供開始','新工場','行政処分','制度改正','医療','災害','自主回収','通信障害','警察','消防','鉄道運休','価格改定','人員削減','雇用','労働','株式取得','金融庁','投資被害','個人情報流出','新たな販路','研究成果')
  for title,reason in cases:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],reason,title)
   for fact in facts:
    for combined in (fact+'／'+title,title+'／'+fact):
     self.assertIsNone(s.title_proof(row|{'title':combined}),(title,fact,combined))
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key')
   db={'a':a,'b':b};before=copy.deepcopy(db);r=s.title_triage(db,'now')
   self.assertEqual((r['title_ai_wait_removed'],r['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],before[k]['row'])
    self.assertEqual(db[k].get('body_key'),before[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage(db,'later')['title_requeued_this_run'],0)
   for peer in (copy.deepcopy(before['a'])|{'raw_answer':{'keep':True}},copy.deepcopy(before['a'])|{'state':'accepted','event_id':'prior'},copy.deepcopy(before['a'])|{'row':row|{'title':'新会社設立と'+title}}):
    self.assertEqual(s.title_triage({'a':copy.deepcopy(before['a']),'b':peer},'now')['title_excluded_this_run'],0)
 def test_v6_material_context_or_ambiguous_launch_kept(self):
  for title in ('暗号資産レンディングの取引履歴のCSVダウンロード機能を提供開始','マッチングサービスを公開 オープニングキャンペーンで男性も永久無料','価格改定に伴い国内倉庫の出荷体制を強化','画像診断医療の公式ホームページを全面リニューアル','政府の人材開発支援助成金説明会のお知らせ','洋上風力・海底ケーブルについて無料セミナー再配信','新作スイーツの関東初出店','自治体主催の番組イベント開催決定','投資ファンドの金融庁による行政処分を公表'):
   self.assertIsNone(s.title_proof(item(q(title,'本文'))['row']),title)

 def test_dec29_1125_exact_titles_and_protection(self):
  for title in s.ROUTINE_DEC29_1125_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_1125')
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_1125')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage(db,'again')['title_requeued_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec29_reviewed_routine_exact_titles_and_material_guards(self):
  for title in s.ROUTINE_DEC29_REVIEWED_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_reviewed',title)
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表','通信障害','警察発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_reviewed')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec29_1345_exact_titles_and_material_guards(self):
  for title in s.ROUTINE_DEC29_1345_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_1345',title)
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表','通信障害','警察発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_1345')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec29_1445_exact_titles_and_material_guards(self):
  for title in s.ROUTINE_DEC29_1445_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_1445',title)
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表','通信障害','警察発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_1445')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec29_1645_exact_titles_and_material_guards(self):
  for title in s.ROUTINE_DEC29_1645_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_1645',title)
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表','通信障害','警察発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_1645')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec29_1720_exact_titles_and_material_guards(self):
  for title in s.ROUTINE_DEC29_1720_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_1720',title)
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表','通信障害','警察発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_1720')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec29_1747_exact_titles_and_material_guards(self):
  for title in s.ROUTINE_DEC29_1747_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_1747',title)
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表','通信障害','警察発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_1747')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec29_1847_exact_titles_and_material_guards(self):
  for title in s.ROUTINE_DEC29_1847_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_1847',title)
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表','通信障害','警察発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_1847')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec29_1945_exact_titles_and_material_guards(self):
  for title in s.ROUTINE_DEC29_1945_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_1945',title)
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表','通信障害','警察発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_1945')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec29_2045_exact_titles_and_material_guards(self):
  for title in s.ROUTINE_DEC29_2045_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_2045',title)
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表','通信障害','警察発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_2045')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec29_2145_exact_titles_and_material_guards(self):
  for title in s.ROUTINE_DEC29_2145_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_2145',title)
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表','通信障害','警察発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_2145')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec29_2325_exact_titles_and_material_guards(self):
  for title in s.ROUTINE_DEC29_2325_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_2325',title)
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表','通信障害','警察発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_2325')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec29_2333_exact_titles_and_material_guards(self):
  for title in s.ROUTINE_DEC29_2333_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_2333',title)
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表','通信障害','警察発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_2333')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec29_2359_exact_titles_and_material_guards(self):
  for title in s.ROUTINE_DEC29_2359_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_2359',title)
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表','通信障害','警察発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_2359')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec29_0004_exact_titles_and_material_guards(self):
  for title in s.ROUTINE_DEC29_0004_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_0004',title)
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表','通信障害','警察発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_0004')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec29_0045_exact_titles_and_material_guards(self):
  for title in s.ROUTINE_DEC29_0045_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_0045',title)
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表','通信障害','警察発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_0045')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec29_0145_exact_titles_and_material_guards(self):
  for title in s.ROUTINE_DEC29_0145_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_0145',title)
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表','通信障害','警察発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_0145')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec29_0245_exact_titles_and_material_guards(self):
  for title in s.ROUTINE_DEC29_0245_TITLES:
   row=item(q(title,'保存原文'))['row']
   self.assertEqual(s.title_proof(row)['reason'],'title_routine_dec29_0245',title)
   for material in ('資金調達','新会社設立','業務提携','株式取得','自主回収','価格改定','災害','医療','政府の政策決定','重大発表','通信障害','警察発表'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec29_0245')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   self.assertIsNone(s.title_proof(row|{'url':'https://example.org/'}))
   a=item(q(title,'保存原文'));b=copy.deepcopy(a);b['state']='waiting_body';b.pop('body_key');db={'a':a,'b':b};orig=copy.deepcopy(db)
   result=s.title_triage(db,'now')
   self.assertEqual((result['title_ai_wait_removed'],result['title_body_wait_removed']),(1,1))
   for k in db:
    self.assertEqual(db[k]['row'],orig[k]['row'])
    self.assertEqual(db[k].get('body_key'),orig[k].get('body_key'))
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   self.assertEqual(s.title_triage({'a':copy.deepcopy(orig['a']),'b':copy.deepcopy(orig['a'])|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_dec31_0350_exact_url_and_title_guard(self):
  self.assertEqual(len(s.ROUTINE_DEC31_0350),79)
  for title,url in s.ROUTINE_DEC31_0350.items():
   a=q(title,'保存原文')|{'source_url':url}
   row=item(a)['row'];p1=s.title_proof(row)
   self.assertEqual(p1['reason'],'title_routine_dec31_0350',title)
   self.assertNotEqual((s.title_proof(row|{'url':'https://prtimes.com/main/html/rd/p/000000001.000000999.html'}) or {}).get('reason'),'title_routine_dec31_0350')
   for material in ('資金調達','自主回収','業務提携','災害支援'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_dec31_0350')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   db={'a':item(a),'b':copy.deepcopy(item(a))|{'body_key':'alias-key'}}
   before=copy.deepcopy(db)
   self.assertEqual(s.title_triage(db,'now')['title_ai_wait_removed'],2)
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   for k in db:
    self.assertEqual(db[k]['row'],before[k]['row']);self.assertEqual(db[k]['body_key'],before[k]['body_key'])
   self.assertEqual(s.title_triage({'a':item(a),'b':item(a)|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_jan1_0450_exact_url_and_title_guard(self):
  self.assertEqual(len(s.ROUTINE_JAN1_0450),48)
  for title,url in s.ROUTINE_JAN1_0450.items():
   a=q(title,'保存原文')|{'source_url':url}
   row=item(a)['row'];p1=s.title_proof(row)
   self.assertEqual(p1['reason'],'title_routine_jan1_0450',title)
   self.assertNotEqual((s.title_proof(row|{'url':'https://prtimes.com/main/html/rd/p/000000001.000000999.html'}) or {}).get('reason'),'title_routine_jan1_0450')
   for material in ('資金調達','自主回収','業務提携','災害支援'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_jan1_0450')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   db={'a':item(a),'b':copy.deepcopy(item(a))|{'body_key':'alias-key'}}
   before=copy.deepcopy(db)
   self.assertEqual(s.title_triage(db,'now')['title_ai_wait_removed'],2)
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   for k in db:
    self.assertEqual(db[k]['row'],before[k]['row']);self.assertEqual(db[k]['body_key'],before[k]['body_key'])
   self.assertEqual(s.title_triage({'a':item(a),'b':item(a)|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_jan2_0503_exact_url_and_title_guard(self):
  self.assertEqual(len(s.ROUTINE_JAN2_0503),93)
  for title,url in s.ROUTINE_JAN2_0503.items():
   a=q(title,'保存原文')|{'source_url':url}
   row=item(a)['row'];p1=s.title_proof(row)
   self.assertEqual(p1['reason'],'title_routine_jan2_0503',title)
   self.assertNotEqual((s.title_proof(row|{'url':'https://prtimes.com/main/html/rd/p/000000001.000000999.html'}) or {}).get('reason'),'title_routine_jan2_0503')
   for material in ('資金調達','自主回収','業務提携','災害支援'):
    self.assertNotEqual((s.title_proof(row|{'title':title+'／'+material}) or {}).get('reason'),'title_routine_jan2_0503')
   self.assertIsNone(s.title_proof(row|{'feed':'stv'}))
   db={'a':item(a),'b':copy.deepcopy(item(a))|{'body_key':'alias-key'}}
   before=copy.deepcopy(db)
   self.assertEqual(s.title_triage(db,'now')['title_ai_wait_removed'],2)
   self.assertEqual(s.title_triage(db,'again')['title_excluded_this_run'],0)
   for k in db:
    self.assertEqual(db[k]['row'],before[k]['row']);self.assertEqual(db[k]['body_key'],before[k]['body_key'])
   self.assertEqual(s.title_triage({'a':item(a),'b':item(a)|{'raw_answer':{'keep':True}}},'now')['title_excluded_this_run'],0)

 def test_official_osaka_certification_reopens_old_title_receipt(self):
  title='Animo株式会社、「大阪市女性活躍リーディングカンパニー」にて最上位の「三つ星認証」を取得'
  a=q(title,'認証制度において二つ星認証から三つ星認証を取得しました。','商品サービス')
  row=item(a)['row'];self.assertIsNone(s.title_proof(row));self.assertIsNone(s.explain(a))
  prior={'reason':'title_routine_dec29_0145','anchor':s.normalize(title),'title_digest':s.hashlib.sha256(title.encode()).hexdigest(),'version':s.TITLE_VERSION,'checked_at':'before'}
  v=item(a)|{'state':'excluded','reason':'prtimes_title_routine_dec29_0145','prtimes_title_machine':prior}
  db={'a':copy.deepcopy(v),'b':copy.deepcopy(v)|{'body_key':None}}
  self.assertEqual(s.title_triage(db,'now')['title_requeued_this_run'],2)
  self.assertEqual((db['a']['state'],db['b']['state']),('ready','waiting_body'))
  self.assertEqual(db['a']['prtimes_title_machine_history'],[prior])
  self.assertEqual(s.title_triage(db,'again')['title_requeued_this_run'],0)
  self.assertEqual(s.title_triage({'a':v|{'raw_answer':{'keep':True}}},'now')['title_requeued_this_run'],0)
