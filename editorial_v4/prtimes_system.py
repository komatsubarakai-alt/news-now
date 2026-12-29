"""Conservative PR TIMES intake lane with explicit headline exception.

Only explicit routine promotions/announcements may be excluded without AI.
The source's release category is corroborating metadata, never enough alone.
Preserve received RSS and all verified bodies and decision evidence; all ambiguous or
material news remains in the existing paid classification and tracking route.
"""
import hashlib,re,unicodedata
from collections import Counter,defaultdict
from urllib.parse import urlsplit
from tracking_v1 import date_time

FEED='prtimes'
VERSION=7
WAITING={'waiting_body','ready','classified','review'}
PROTECTED=('raw_answer','answer','event_id','previous_event_id','editorial_correction')
def normalize(s):
    return unicodedata.normalize('NFKC',s or '')

# Protect important 5-category facts even in an apparently promotional release.
# A false positive here only keeps the normal AI route; it never excludes.
MATERIAL=re.compile(
    r'資金調達|第三者割当増資|資本業務提携|株式譲渡|株式取得|会社分割|吸収合併|事業譲渡|買収|M&A|'
    r'新会社|新会社設立|新法人|法人設立|共同出資|合弁会社を設立|事業承継|新事業|新規事業|新ブランド|事業開始|事業参入|新拠点|新工場|新店舗|'
    r'営業開始|営業終了|閉店|廃止|撤退|事業停止|サービス終了|事業再編|破産|民事再生|会社更生|'
    r'グランドオープン|新規オープン|店舗をオープン|開店|新店|開館|供用開始|開通|竣工|着工|施設整備|'
    r'受注|落札|入札|公共事業|契約を締結|協定を締結|業務提携|事業提携|共同事業|'
    r'業務停止|行政処分|法改正|法律改正|制度改正|条例改正|条例制定|公募|パブリックコメント|'
    r'リコール|自主回収|製品回収|製品不具合|事故が発生|事故を受け|負傷者|死傷者|'
    r'地震が発生|火災が発生|災害支援|被災地支援|避難指示|避難訓練|警報発表|'
    r'通信障害|システム障害|停電|設備故障|運休|運行再開|復旧|道路閉鎖|通行止め|'
    r'料金改定|取引時間を拡大|取引時間の拡大|営業時間を変更|運用を変更|'
    r'不正アクセス|情報漏えい|情報漏洩|個人情報流出|訴訟|判決|法令違反|不祥事|'
    r'新サービス|新規サービス|サービス(?:の)?提供開始|サービス(?:の)?提供終了|役員就任|社長就任|人事異動|'
    r'被災|救援|義援金|災害対応|寄付を実施|自治体と(?:連携|協力)|補助金制度|火災|死亡事故|負傷|被害が発生|'
    r'新たな(?:制度|拠点|施設|事業|サービス)を(?:設立|開始|開設)|'
    r'(?:政策|制度|公共施設|組織体制)(?:の)?(?:新設|変更|改正|廃止)',re.I)
TITLE_PROTECT=re.compile(r'決算|業績修正|人事異動|役員人事|社長交代|新体制|経営統合|'
                         r'新設|移転|開業|開院|閉鎖|事業開始|サービス開始|取引時間|オープン記念|開店記念|'
                         r'行政|官公庁|自治体|政策|制度|発災|警報|災害|事故|逮捕|'
                         r'障害|復旧|倒産|破産|価格改定|事業拡大')
META=re.compile(r'すべての画像\s+種類\s+(経営情報|商品サービス|イベント|キャンペーン|調査レポート|その他)\s+ビジネスカテゴリ\s+')
def any_of(text,words):
    return next((w for w in words if w in text),'')
def type_of(text):
    m=list(META.finditer(text))
    return m[0][1] if len(m)==1 and len(text)-m[0].start()<1600 else ''

def merchandise_proof(t,b,kind):
    # Merchandise catalogues on an existing official shop: product-level
    # price/specifications plus explicit order and fulfilment details, not
    # an opening, new sales channel, rights deal, or distribution agreement.
    if not MATERIAL.search(re.sub(r'受注(?:期間|販売)', '', b)) and not TITLE_PROTECT.search(t) and kind=='商品サービス' and any(x in t for x in ('グッズ','ぬいぐるみ','アクリルスタンド')) and any(x in t for x in ('発売','販売開始','登場')):
        category_match=re.search(r'すべての画像\s+種類\s+商品サービス\s+ビジネスカテゴリ\s+([^\n]{1,100}?)\s+(?:キーワード|位置情報|関連リンク|ダウンロード)',b)
        category=category_match[1] if category_match else ''
        if any(x in category for x in ('漫画・アニメ','芸能','EC・通販','スマートフォンゲーム')) and not re.search(r'オープン|開設|新販路|新たな販路|新たな販売|初の販売|初出店|初参入|新規参入|新規契約|独占契約|ライセンス契約|販売契約|代理店契約|販売権|商品化権|業務協力|業務委託|共同開発|組織再編',t) and not re.search(r'(?:ショップ|ストア|通販サイト|販売サイト|ECサイト|オンラインストア)(?:を|が|の)(?:新設|新規開設|開設|開業|オープン|立ち上げ)|(?:新たな|新しい|新規の|初の)(?:公式)?(?:オンライン|オフィシャル)?(?:ショップ|ストア|通販サイト|販売サイト|ECサイト)|(?:ショップ|ストア|通販サイト|販売サイト|ECサイト)(?:を|が)(?:新たに|新しく|初めて)(?:開設|開業|オープン|立ち上げ)|新たな販路|新規販路|販売チャネル(?:を|の)(?:拡大|追加)|新規参入|新規契約|独占契約|ライセンス契約|販売契約|代理店契約|販売権(?:を|の)取得|商品化権(?:を|の)取得|共同開発|組織再編',b):
            detail=any_of(b,('商品詳細','商品情報','商品概要','グッズ紹介'))
            order=any_of(b,('受注期間','販売開始日時','発売日','販売期間'))
            delivery=any_of(b,('お届け予定日','発送予定','発送日','順次発送'))
            shop=any_of(b,('オンラインストア','オフィシャルストア','公式オンラインショップ'))
            price=re.search(r'(?:[¥￥]\s*[\d,]+|[\d,]+\s*円)\s*\(税込\)',b)
            if detail and order and delivery and shop and price and 'サイズ' in b and '素材' in b:
                return {'reason':'routine_merchandise_release','type':kind,'anchors':[detail,order,delivery,shop,price.group(),'サイズ','素材']}
    return None

# Additional proof patterns deliberately limited to individual consumer items,
# entertainment content and routine scheduled courses. Broad material terms
# are vetoes here, even when used only as background.
EXTRA_PROTECT=re.compile(r'設立|合併|統合|提携|協定|共同開発|共同研究|連携協定|新規参入|新たな事業|新たなサービス|新たな販路|新しい販路|新規契約|独占契約|配信権|販売権|商品化権|ライセンス契約|開設|開業|オープン記念|拠点|移転|閉鎖|新レーベル|新プラットフォーム|制度|改正|行政|自治体|官公庁|災害|事故|医療|治療|患者|安全性|研究成果|実証実験|寄贈|寄付|支援事業|インフラ|障害|復旧')
def extra_proof(t,b,kind):
    if EXTRA_PROTECT.search(t):return None
    meta=re.search(r'すべての画像\s+種類\s+\S+\s+ビジネスカテゴリ\s+([^\n]{1,100}?)\s+(?:キーワード|位置情報|関連リンク|ダウンロード)',b)
    cat=meta[1] if meta else ''
    # The article itself, not metadata alone, must support the routine purpose.
    # Keep public-sector, healthcare and infrastructure releases for AI.
    if any(x in cat for x in ('政治・官公庁・地方自治体','医療・病院','医薬・製薬','交通・運輸','電気・ガス・資源・エネルギー','建設・土木')):return None
    if EXTRA_PROTECT.search(b):return None
    if kind=='商品サービス' and '雑誌・本・出版物' in cat and re.search(r'発売|刊行|重版',t):
        detail=any_of(b,('書誌情報','書籍概要','商品概要','書籍情報','書籍詳細'))
        isbn=re.search(r'ISBN\s*[:：]?\s*[\d-]{10,20}',b,re.I)
        price=re.search(r'(?:定価|価格)\s*[:：]?\s*[\d,]+\s*円',b)
        if detail and isbn and price:return {'reason':'routine_book_release','type':kind,'anchors':[detail,isbn.group(),price.group()]}
    if kind=='商品サービス' and any(x in cat for x in ('食品・お菓子','ギフト・花','ジュエリー・アクセサリー','おもちゃ・遊具・人形','スポーツ','日用品・生活雑貨','メンズファッション','レディースファッション','スキンケア・化粧品・ヘア用品')) and re.search(r'発売|販売開始|新登場',t):
        detail=any_of(b,('商品概要','製品概要','商品情報','製品情報','商品詳細'))
        price=re.search(r'\d[\d,]*\s*円',b)
        when=any_of(b,('発売日','販売開始日','販売期間','発売時期'))
        spec=any_of(b,('内容量','容量','サイズ','素材','品番','型番','カラー'))
        if detail and price and when and spec:return {'reason':'routine_consumer_product','type':kind,'anchors':[detail,price.group(),when,spec]}
    if kind in ('商品サービス','イベント') and re.search(r'セミナー|ウェビナー|講座|講演会',t) and re.search(r'開催|開講',t) and not re.search(r'連携|拡充|新設|改正|実施報告',t):
        when=any_of(b,('開催概要','開催日時','日時','開催日'))
        signup=any_of(b,('申込','申し込','参加費','受講料'))
        agenda=any_of(b,('講師','登壇','講演','セッション','プログラム'))
        if when and signup and agenda:return {'reason':'routine_event_or_course','type':kind,'anchors':[when,signup,agenda]}
    if kind in ('商品サービス','イベント','その他') and any(x in cat for x in ('音楽','芸能','テレビ・CM','映画・演劇・DVD','漫画・アニメ','スマートフォンゲーム','コンシューマーゲーム','アーケードゲーム')):
        # Individual existing-program episode, song, video or game update.
        if re.search(r'放送|配信|楽曲|リリックビデオ|ミュージックビデオ|MVを公開',t):
            detail=any_of(b,('番組概要','放送概要','配信概要','番組情報','放送情報','配信情報','放送日時','配信日時','リリース情報','楽曲情報','作品情報','ゲーム概要','楽曲として追加'))
            anchor=any_of(b,('視聴','出演','アーティスト','収録','楽曲','あらすじ','キャスト','公式YouTube'))
            url=re.search(r'https?://[^\s]+',b)
            if detail and anchor and url:return {'reason':'routine_media_release','type':kind,'anchors':[detail,anchor]}
        if kind=='商品サービス' and re.search(r'ゲーム.*(?:追加|実装)|楽曲として追加',t) and '楽曲' in b:
            detail=any_of(b,('リズムゲーム','ゲーム内','ゲーム情報'))
            if detail and any_of(b,('追加','実装')):return {'reason':'routine_media_release','type':kind,'anchors':[detail,'楽曲','追加・実装']}
        if kind=='イベント' and re.search(r'ライブ|公演|フェス|舞台|ミュージカル',t):
            when=any_of(b,('開催日時','開演','公演日程','開催概要','公演概要','開催日'))
            venue=any_of(b,('会場','劇場'))
            ticket=any_of(b,('チケット','入場料','入場券'))
            if when and venue and ticket:return {'reason':'routine_entertainment_event','type':kind,'anchors':[when,venue,ticket]}
    return None

# v6: distinguish a routine catalogue item from an actual corporate change.
# A structured company-profile field is not a new announcement, but only
# mask the label for a complete founding date at least two calendar years old.
# All other text, including the rest of that profile, stays in the veto scan.
def historical_profile_context(b,q):
    stamp=date_time(q.get('date'))
    if not stamp:return b
    pattern=re.compile(r'(?<![\w])設立\s*[:：]\s*(\d{4})\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日|(?<![\w])設立\s*[:：]\s*(\d{4})-\d{2}-\d{2}')
    def replace(m):
        year=int(m[1] or m[2])
        start=b.rfind('会社概要',max(0,m.start()-400),m.start())
        if start < 0 or year>stamp.year-2:return m.group()
        # Require a genuine structured profile with address/representative/name.
        window=b[start:min(len(b),m.end()+250)]
        if not re.search(r'会社名\s*[:：]|本社所在地\s*[:：]|所在地\s*[:：]|代表者\s*[:：]|代表取締役',window):return m.group()
        return m.group().replace('設立','既存創業年',1)
    return pattern.sub(replace,b)

def v6_proof(t,b,kind,q):
    if kind!='商品サービス' or MATERIAL.search(b) or TITLE_PROTECT.search(t) or EXTRA_PROTECT.search(t):return None
    if EXTRA_PROTECT.search(historical_profile_context(b,q)):return None
    # Extra veto for new marketplace, ownership, commercial rights, changes to
    # an organization or material safety/health/public matters.
    guard=r'新規(?:事業|展開|開始|開設|開業|参入|出店|契約|採用|サービス|提携|プロジェクト)|新会社|新事業|初出店|初進出|初参入|初上陸|初展開|初の販売|初めての販売|新たな販路|新しい販路|販売チャネル|独占|契約|資本(?:提携|参加|政策|増強)|株式(?:取得|譲渡|交換|売却|公開|上場)|取引停止|撤退|認証取得|認定取得|自主回収|回収対象|不具合|感染症|疾患|治療|診断|医薬|医療|患者|疾病|行政|自治体|官公庁|交通規制|防災|災害|事故|安全性|死亡|負傷|環境基準|制度|法令|政策|インフラ|公共|新たな(?:市場|会社|拠点|サービス|事業)|事業(?:を|の)?(?:開始|終了|拡大|縮小|再編)|ショップ(?:を|の)?(?:開設|開業)|ストア(?:を|の)?(?:開設|開業)'
    if re.search(guard,t) or re.search(guard,historical_profile_context(b,q)):return None
    meta=re.search(r'すべての画像\s+種類\s+商品サービス\s+ビジネスカテゴリ\s+([^\n]{1,100}?)\s+(?:キーワード|位置情報|関連リンク|ダウンロード)',b)
    cat=meta[1] if meta else ''
    if not cat or any(x in cat for x in ('政治・官公庁・地方自治体','医療・病院','医薬・製薬','交通・運輸','電気・ガス・資源・エネルギー','建設・土木')):return None
    # Book catalogue, not a publishing venture: explicit bibliographic facts
    # in a tight block, even when the press release omits an ISBN.
    if '雑誌・本・出版物' in cat and re.search(r'(?:発売|刊行|重版)',t):
        for m in re.finditer(r'書誌情報|書籍概要|書籍情報|書籍詳細|定価\s*[:：]',b):
            block=b[max(0,m.start()-120):m.start()+400]
            price=re.search(r'(?:定価|本体価格)\s*[:：]?\s*[\d,]+\s*円',block)
            release=re.search(r'発売日\s*[:：]?\s*\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日',block)
            publisher=re.search(r'(?:発行所|発行元|出版社)\s*[:：]\s*\S+',block)
            detail=re.search(r'ISBN\s*[:：]?\s*[\d-]{10,20}',block,re.I) or (re.search(r'著者\s*[:：]',block) if 'タイトル' in block and '書誌情報' in block else None)
            if price and release and publisher and detail:
                return {'reason':'routine_book_catalogue_v6','type':kind,'anchors':[m.group(),price.group(),release.group(),publisher.group()[:24],detail.group()]}
    # Packaged ordinary food item at an existing named permanent store.
    if '食品・お菓子' in cat and re.search(r'発売|新登場',t) and '常設店舗情報' in b:
        m=re.search(r'商品概要',b)
        if m:
            block=b[m.start():m.start()+450]
            price=re.search(r'価\s*格[\]】\s:：]*[\d,]+\s*円',block)
            detail=re.search(r'(?:内\s*容|内容量)[\]】\s:：]*\d+\s*(?:枚|個|袋|g|kg)(?:入|入り)?',block,re.I)
            release=re.search(r'発売日[\]】\s:：]*\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日',block)
            if price and detail and release and '商品名' in block and '営業時間' in b:
                return {'reason':'routine_packaged_food_v6','type':kind,'anchors':['商品概要','商品名',price.group(),detail.group(),release.group(),'常設店舗情報','営業時間']}
    # Pure colour variant of a household accessory in existing marketplaces.
    if '日用品・生活雑貨' in cat and re.search(r'新色|新カラー|限定カラー',t) and re.search(r'登場|発売|追加',t):
        if '新色' in b and 'サイズ' in b and re.search(r'\d+\s*cm\s*[×x]\s*\d+\s*cm',b,re.I) and 'カラー' in b and 'Amazonで詳細を見る' in b and '楽天市場で詳細を見る' in b and 'https://www.amazon.co.jp/' in b and 'https://www.rakuten.ne.jp/' in b:
            return {'reason':'routine_colour_variant_v6','type':kind,'anchors':['新色','サイズ','カラー','Amazonで詳細を見る','楽天市場で詳細を見る']}
    # Existing packaged nutrition SKU: only an explicitly new package size,
    # not a launch of new product formulation or health services.
    if 'ダイエット・健康食品・サプリメント' in cat and re.search(r'\d+(?:\.\d+)?\s*(?:kg|g)サイズ',t,re.I) and '発売' in t:
        if re.search(r'新しい\d+(?:\.\d+)?\s*(?:kg|g)サイズ',b,re.I) and re.search(r'\d+(?:\.\d+)?\s*(?:kg|g)・\d+(?:\.\d+)?\s*(?:kg|g)のすべての味',b,re.I):
            m=re.search(r'商品概要',b)
            if m:
                block=b[m.start():m.start()+450]
                price=re.search(r'価格\s*[\d,]+\s*円',block)
                detail=re.search(r'内容量\s*\d+(?:\.\d+)?\s*(?:kg|g)',block,re.I)
                release=re.search(r'発売日\s*\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日',block)
                if price and detail and release and '公式オンラインストア' in block and '栄養成分' in b:
                    return {'reason':'routine_package_size_v6','type':kind,'anchors':['商品概要',price.group(),detail.group(),release.group(),'公式オンラインストア','栄養成分']}
    return None

def explain(q):
    """Return strict reason and proof anchors, or None (send to AI)."""
    if q.get('feed')!=FEED or q.get('body_kind')!='publisher_article_body':return None
    u=urlsplit(q.get('source_url',''))
    if u.scheme!='https' or u.netloc not in ('prtimes.com','prtimes.jp') or not re.fullmatch(r'/main/html/rd/p/\d+\.\d+\.html',u.path):return None
    if not isinstance(q.get('body'),str) or not q.get('rss_title') or not q.get('publisher'):return None
    t,b=normalize(q['rss_title']),normalize(q['body'])
    if len(b)<250 or re.sub(r'\s+','',t) not in re.sub(r'\s+','',b[:max(700,len(t)+100)]):return None
    kind=type_of(b)
    if kind not in ('イベント','商品サービス','キャンペーン','その他'):return None
    if MATERIAL.search(b) or TITLE_PROTECT.search(t):return merchandise_proof(t,b,kind)
    if kind=='その他':return extra_proof(t,b,kind)
    # Promotional consumer sales: both scheduling and explicit sale/
    # promotion language must appear in the verified full body.
    promo=any_of(t,('POP UP','POPUP','ポップアップ','催事','キャンペーン','フェア','SALE','セール','半額','割引','初売り','福袋','数量限定','新色','限定カラー'))
    if not promo:
        discount=re.search(r'\d{1,3}\s*%\s*(?:OFF|オフ)',t,re.I)
        if discount:promo=discount.group()
    if promo:
        date=any_of(b,('開催期間','販売期間','実施期間','期間:','期間：','期間限定','開催日時','期間中','日間限定','数量限定','までの'))
        sale=any_of(b,('数量限定販売','期間限定販売','販売いたします','販売します','購入いただ','購入された','購入した方','購入者','特典','通常価格','税込','対象商品','割引','OFF','オフ','お買物券','福袋'))
        if date and sale:return {'reason':'consumer_promotion','type':kind,'anchors':[promo,date,sale]}
    if kind=='イベント' and '再放送' in t and 'ウェビナー' in t and '再放送します' in b and '参加申込' in b:return {'reason':'routine_event_or_course','type':kind,'anchors':['再放送','ウェビナー','再放送します','参加申込']}
    if kind=='イベント' and any(x in t for x in ('公演','ライブ','フェス','ふぇす','イベント','マーケット','展覧会','展示')):
        overview=any_of(b,('公演概要','開催概要','開催日程','開演','開催期間'))
        ticket=any_of(b,('チケット販売','チケット先行','チケット:','チケット：','入場券','入場料','観覧料'))
        if overview and ticket and '会場' in b:return {'reason':'routine_entertainment_event','type':kind,'anchors':[overview,ticket,'会場']}
    # Open lectures/appearances are not a new policy or business decision.
    event=any_of(t,('登壇','セミナー','ウェビナー','講座','講演会'))
    if event:
        when=any_of(b,('開催日時','実施時期','日時:','日時：','開催日','実施日時'))
        signup=any_of(b,('参加費','受講料','お申込み','お申し込み','申込:','申込：','申し込めます','参加申込','申込ページ','申し込みはこちら'))
        agenda=any_of(b,('講師','登壇者','セッション','講座のポイント','セミナー概要','講演'))
        if when and signup and agenda:return {'reason':'routine_event_or_course','type':kind,'anchors':[event,when,signup,agenda]}
    # This is a particular entertainment program offered on an existing
    # streaming service, not an enterprise-level transaction.
    if kind=='商品サービス' and 'ライブ配信' in t and '視聴ページ' in b and '見逃し配信' in b and any(x in b for x in ('月額会員','見放題','視聴いただ')):
        return {'reason':'routine_entertainment_distribution','type':kind,'anchors':['ライブ配信','視聴ページ','見逃し配信']}
    # A single entertainment work, not launch of a new platform, a licensing
    # transaction or a material corporate development. Require the publisher's
    # business category AND explicit full-text catalogue/episode evidence.
    if kind=='商品サービス':
        meta=re.search(r'すべての画像\s+種類\s+商品サービス\s+ビジネスカテゴリ\s+([^\n]{1,100}?)\s+(?:キーワード|位置情報|関連リンク|ダウンロード)',b)
        category=meta[1] if meta else ''
        if not re.search(r'新規参入|新規契約|独占契約|配信権(?:の|を)?取得|ライセンス契約を締結|事業を開始|事業の開始|新規事業|新たな配信サービス|新規配信サービス|新プラットフォーム|初出店|会社を設立|新ブランド',b):
            if '漫画・アニメ' in category and '連載配信' in t and '作品1話URL' in b and '第1話' in b and '無料' in b:
                return {'reason':'routine_media_release','type':kind,'anchors':['漫画・アニメ','連載配信','作品1話URL','第1話','無料']}
            if any(x in category for x in ('テレビ・CM','映画・演劇・DVD','芸能')) and '見放題配信' in t and 'ドラマ概要' in b and '配信ページ' in b and 'あらすじ' in b:
                return {'reason':'routine_media_release','type':kind,'anchors':['見放題配信','ドラマ概要','配信ページ','あらすじ']}
            if '音楽' in category and any(x in t for x in ('アルバム','DVD','CD')) and '発売' in t and '発売日' in b and '品番' in b:
                price=any_of(b,('価格','定価'));tracks=any_of(b,('収録内容','収録曲'))
                if price and tracks:return {'reason':'routine_media_release','type':kind,'anchors':['音楽','発売日','品番',price,tracks]}
    # Existing educational activity, not a newly established program.
    if kind=='イベント' and any(x in t for x in ('看護学生','学生が','ふれあい体験')) and '授業科目' in b and 'の一環として' in b and '当日の授業' in b and '学生' in b:
        return {'reason':'routine_educational_activity','type':kind,'anchors':['授業科目','の一環として','当日の授業']}
    return merchandise_proof(t,b,kind) or extra_proof(t,b,kind) or v6_proof(t,b,kind,q)

# Explicit owner-approved exception: narrowly recognizable non-news in an
# official PR TIMES headline. This never publishes or infers a news category.
# Unknown or potentially material titles stay on the existing full-body route.
TITLE_VERSION=1
TITLE_VETO=re.compile(
    r'展開開始|提供開始|提供を開始|提供終了|運用開始|開始予定|創業|創立|新ブランド|新レーベル|新プラットフォーム|'
    r'設立|開設|開業|オープン|開店|閉店|拠点|移転|閉鎖|進出|参入|販路|事業|新規|契約|提携|協定|連携|共同研究|共同開発|共同実証|'
    r'実証|研究成果|発明|特許|認証|規制|法令|法改正|政策|制度|行政|官公庁|自治体|公共|'
    r'医療|医師|医薬|患者|治療|感染|健康被害|安全性|防災|災害|地震|水害|事故|被害|回収|リコール|'
    r'交通|鉄道|航空|道路|インフラ|停電|障害|復旧|運休|不正|漏えい|流出|訴訟|判決|'
    r'資本|株式|上場|決算|業績|人事|役員|合併|買収|倒産|破産|破綻|撤退|寄付|寄贈|支援|'
    r'値上げ|値下げ|料金改定|価格改定|初参|初進|初上陸|初出店|独占契約|権利取得|募集開始|採用|'
    r'終了|中止|延期|休止|公表|統計|調査結果.*(?:経済|雇用|住宅|被害|市場|物価|賃金|労働)|'
    r'市場規模|売上|流通額|経済動向|社会課題|実態調査|蓄電|発電|送電|電力|エネルギー|水道|ガス供給|港湾|空港|モビリティ|拡充|新設|初実施|新技術|\S{1,8}(?:都|道|府|県|市|町|村)(?:主催|共催|後援)|地政学|安全保障',re.I)
TITLE_PATTERNS=(
    ('title_promotion',r'タイムセール|(?:年末年始|年末|新春|初売り|クリスマス|ブラックフライデー)\s*(?:限定)?セール|'
     r'(?:半額|\d{1,3}\s*%\s*(?:OFF|オフ)|割引|クーポン|プレゼント|ギフトカード|購入者限定|抽選で.{0,30}当たる).{0,60}キャンペーン|'
     r'キャンペーン.{0,60}(?:半額|\d{1,3}\s*%\s*(?:OFF|オフ)|割引|クーポン|プレゼント|ギフトカード|抽選)|'
     r'福袋.{0,30}(?:発売|販売|予約|登場)|限定(?:グッズ|カラー|コスメ).{0,40}(?:発売|販売|登場)|'
     r'(?:新色|新カラー|色違い).{0,30}(?:発売|販売|登場)|'
     r'(?:ぬいぐるみ|アクリルスタンド|キーホルダー|キャラクターグッズ|オリジナルグッズ|コラボグッズ).{0,60}(?:発売|販売|登場)|'
     r'(?:香水|フレグランス|イヤーパッド|アロマディフューザー|焼肉グリルプレート|家電|化粧品|リップ|スキンケア|ハンドクリーム|チョコレート|クッキー|アイスクリーム|定食|イヤホン|ヘッドホン|パジャマ|バッグ|アクセサリー).{0,45}(?:新発売|発売決定|を発売|販売開始|新登場)'),
    ('title_entertainment',r'(?:単行本|コミックス|文庫|書籍|小説|写真集|漫画|マンガ|雑誌|アルバム|シングルCD|ライブDVD|イメージDVD).{0,65}(?:発売|刊行|重版|配信)|'
     r'重版(?:決定|出来)|(?:第\d+話|全話|全エピソード|見放題|ドラマ|TVアニメ|アニメ作品|サウンドトラック|オリジナル曲|楽曲).{0,60}(?:配信|放送|公開)|'
     r'(?:ミュージックビデオ|リリックビデオ|MV).{0,30}(?:公開|解禁)|LINEスタンプ.{0,30}(?:配信|発売|販売)|'
     r'(?:アニメ|ドラマ|映画).{0,30}(?:配信ラインナップ|放送ラインナップ)|'
     r'(?:ジャケット写真|アーティスト写真|収録曲|収録詳細).{0,40}(?:公開|解禁|発表)'),
    ('title_routine_event',r'(?:無料ウェビナー|無料セミナー|ウェビナー|セミナー|講座|講演会).{0,60}(?:開催|開講|参加受付|申込|申し込|登壇|再放送)|'
     r'(?:開催|開講|参加受付|申込|申し込|登壇|再放送).{0,60}(?:ウェビナー|セミナー|講座|講演会)|'
     r'(?:サイン会|ファンミーティング|発売記念イベント|ライブ公演|チケット先行).{0,40}(?:開催|受付|販売|決定)'),
    ('title_routine_ranking',r'(?:人気|おすすめ|満足度|口コミ|好感度|売れ筋|商品|作品|サイト|サービス).{0,45}ランキング.{0,40}(?:発表|公開|選定|受賞|獲得|選出)|'
     r'ランキング.{0,40}(?:最優秀サイト|最高評価|第1位|1位を獲得|部門で1位|トップ10)|'
     r'(?:趣味|好み|推し|プレゼント|ギフト|年末年始|クリスマス|お正月|掃除|食べ物|ファッション).{0,45}(?:アンケート|意識調査|調査結果)'),
)
# Owner-approved extension: ordinary consumer goods, leisure events,
# advertising/entertainment content, routine awards and seasonal promotions.
# Same exact URL and material-title vetoes remain in force; earlier proofs
# keep their original reason and version (no mass requeue).
TITLE_PATTERNS += (
    ('title_consumer_goods_v2', '(?:フィギュア|アクスタ|保護フィルム|スマホアクセサリー|スマートフォンアクセサリー|ゲーミングマウス|ポータブル洗濯機|加湿器|スツール|ネイル|マニキュア|折りたたみミラー|ネックレス|結婚指輪|シャツ|コート|スニーカー|スイーツ|おせち|弁当|ケーキ|特別メニュー|カレンダー|ブロマイド|イヤーパッド|定食|ガジェット|フライパン|デスク).{0,80}(?:発売|販売開始|限定販売|新登場|が登場|予約開始|予約受付|即売)'),
    ('title_routine_event_v2', '(?:ファンイベント|コラボイベント|スタンプ会|スイーツお渡し会|グリーティングイベント|ゲーム大会|ライブイベント|お笑い|落語|読書会|論文読書会|トーク・イベント|記念展|個展|ランチビュッフェ|スイーツランチビュッフェ|新春イベント|カウントダウン|干支の引継ぎ式|カピバラの長風呂対決|ファッションショー|トークイベント).{0,80}(?:開催|開幕|決定|受付|販売)|(?:開催|決定).{0,60}(?:ファンイベント|グリーティングイベント|読書会|ライブイベント|サイン会|落語|ランチビュッフェ)'),
    ('title_ads_content_v2', '(?:WebCM|レビュー動画|表紙画像|ティザー映像|オフィシャルレポート|日替わりのアフタームービー|コラボ動画|番組ラインナップ|機能一覧ページ).{0,50}(?:公開|発表|解禁)|(?:公開|解禁).{0,40}(?:WebCM|レビュー動画|ティザー映像)|(?:公式占いサイト|占い).{0,40}(?:一般公開|運勢|公開中)'),
    ('title_routine_award_v2', '(?:デザイン賞|デザインアワード|BOOK大賞|惣菜・べんとうグランプリ|作品展|受賞作品).{0,50}(?:受賞|選出|決定|開催)'),
    ('title_more_content_v2', '(?:新連載|連載スタート|試し読み|新曲|新作オリジナル舞台|新作ホラーゲーム|ゲーム内|ガチャ|ステッカー|特典デザイン|特別号|表紙・巻頭|撮り下ろしボイス).{0,55}(?:開始|登場|追加|決定|発売|公開|配信|開催|実装|発行|発表|解禁|リリース)|(?:新年|新春|年末年始|クリスマス).{0,55}(?:福袋|福箱|福引|初売り|特別メニュー|限定メニュー|食べ放題|ご褒美)|(?:福袋|福箱|福引|初売り).{0,45}(?:販売|発売|開催|予約|クーポン|フェア)'),
)


# Owner-approved narrow exception for ordinary opening promotions. The older
# material veto intentionally protected every opening; remove only the exact
# opening-promotion marker, not any independent fact in the headline.
OPENING_PROMOTION_MARKER=re.compile(
    r'(?:新(?:規)?店(?:舗)?(?:の)?(?:グランド)?オープン(?:記念)?|'
    r'(?:グランド|リニューアル|プレ)?オープン記念|(?:新店の)?開店記念)')
OPENING_PROMOTION_CAMPAIGN=re.compile(r'キャンペーン')
OPENING_PROMOTION_EXTRA_VETO=re.compile(
    r'初(?:の|めて|出店|上陸|進出|開業)|最大(?:級|規模)|大型|旗艦|全店|複数店舗|'
    r'商業施設|公共施設|病院|診療所|クリニック|薬局|介護|福祉|保育|学校|教育施設|'
    r'駅舎|空港|物流|工場|発電|充電|上下水道|通信|防犯|防災|'
    r'EC(?:サイト|事業|ショップ|ストア|オープン)|オンライン(?:ショップ|ストア|モール)|'
    r'通販サイト|販売サイト|販売チャネル|新しいEC|新たなEC|'
    r'雇用|求人|採用|投資|地域初|国内初|世界初|日本初|全国初|北海道初|'
    r'\d+号店|\d+店舗|再開発|事業拡大|店舗網',re.I)

def opening_campaign_proof(t):
    marker=OPENING_PROMOTION_MARKER.search(t)
    if not marker:return None
    campaign=OPENING_PROMOTION_CAMPAIGN.search(t,marker.end(),min(len(t),marker.end()+60))
    if not campaign:return None
    # Mere proximity cannot override material news. Recheck everything but
    # the one expressly permitted marker, including the text between it and
    # "campaign". Online channel launches and public infrastructure stay.
    remainder=t[:marker.start()]+' '+t[marker.end():]
    if (MATERIAL.search(remainder) or TITLE_PROTECT.search(remainder) or
        EXTRA_PROTECT.search(remainder) or TITLE_VETO.search(remainder) or
        OPENING_PROMOTION_EXTRA_VETO.search(t)):return None
    # "オープン記念" alone can refer to an opening of an unknown facility.
    # Require an explicit new store/opening phrase or an actual benefit.
    if not re.search(r'新(?:規)?店|開店',marker.group()) and not re.search(
        r'半額|割引|クーポン|プレゼント|特典|抽選|無料|\d{1,3}\s*%\s*(?:OFF|オフ)',t,re.I):
        return None
    return t[marker.start():campaign.end()]


# A headline can also be a shop advertisement without literally saying
# "campaign". Only clear consumer venue categories or temporary retail popups
# qualify; first/large-scale expansion, services, mixed facts and unknown
# openings still use the full-body route.
ROUTINE_STORE_KIND=re.compile(
    r'ラーメン|中華そば|寿司|焼肉|居酒屋|飲食店|カフェ|CAFE|スイーツ|菓子|'
    r'ベーカリー|コスメ|化粧品|アパレル|呉服|自転車専門店|'
    r'フィットネスジム|トランクルーム|コインランドリー|ポップアップ(?:ストア|ショップ)',re.I)
ROUTINE_STORE_MARKER=re.compile(
    r'(?:期間限定|\d+日間限定)(?:の)?(?:出店|オープン)|'
    r'(?:新(?:規)?店(?:舗)?(?:の)?|新規|リニューアル)?(?:オープン|開店)|'
    r'出店')
ROUTINE_STORE_EXTRA_VETO=re.compile(
    r'新技術|初(?:の|めて|出店|上陸|進出|開業)|再出発|再生|無人|自動決済|AI|'
    r'再開|地域活性|地域振興|地域課題|観光拠点|国営|市営|県営|町営|'
    r'公園|図書館|教育|福祉|ホテル|リゾート|駅前再開発|'
    r'商店街|テナント仲介|動向調査|統計|開業支援|加盟|'
    r'複合|同時オープン|記録|前年比|過去最大|復活|新体制|\d+号店',re.I)

def routine_store_proof(t):
    kind=ROUTINE_STORE_KIND.search(t)
    marker=ROUTINE_STORE_MARKER.search(t)
    if not kind or not marker:return None
    # Permanent locations need an explicit shop announcement (not an open
    # contest, open-source service, or event in a shop); temporary retail
    # must explicitly be limited.
    if not re.search(r'限定',marker.group()) and not re.search(
        r'新店|新規オープン|リニューアルオープン|(?:専門店|店)(?:[」』】]|を|が|に|の|\s)|新たな店舗',t):
        return None
    remainder=t[:marker.start()]+' '+t[marker.end():]
    if (MATERIAL.search(remainder) or TITLE_PROTECT.search(remainder) or
        EXTRA_PROTECT.search(remainder) or TITLE_VETO.search(remainder) or
        OPENING_PROMOTION_EXTRA_VETO.search(t) or ROUTINE_STORE_EXTRA_VETO.search(t)):return None
    # Don't turn a store closing, new business, or mixed title into a
    # promotion by masking multiple actions; only a single marker is removed.
    return kind.group()+' / '+marker.group()

# Owner-approved additional advertising, consumer goods, entertainment and
# sales-education routes. These recognize the advertised content itself,
# never merely an industry or an isolated word such as "campaign".
ADDITIONAL_TITLE_PATTERNS=(
    ('title_advertising_v4',r'(?:ホワイトペーパー|実践事例レポート|研修設計.{0,24}資料|ガイド|レポート).{0,25}(?:無料|無償)公開|(?:資料|レポート|ガイド)(?:を)?(?:無料|無償)公開|(?:初期費用0円|無料|早割|半額|特価|期間限定の低価格).{0,45}(?:キャンペーン|購入)|(?:新春|年末年始|年末|お正月|ホリデー).{0,35}(?:キャンペーン|初売りフェア)|(?:キャンペーン|セール).{0,50}(?:%OFF|割引|優待)|(?:%OFF|%割引|仲介手数料.{0,15}割引|ポイント\d+倍).{0,40}(?:実施|セール|キャンペーン|優待)|(?:ギフトくじ|福引).{0,30}(?:公開|開始)|(?:開運占い|運勢幸運のキーワード|占い師|生年月日でわかる占い)'),
    ('title_entertainment_v4',r'(?:FANMEETING|Meet\s*&\s*Greet|ファンミーティング|ファンクラブ限定|チケット一般発売|チケット販売開始|ライブレポート|プレビュー公演|新衣装お披露目ライブ|特別番組|コンサート・フィルム|絵本展|えほん展|クイズ王決定戦|アニメトレンド大賞|封入特典|オリジナルTシャツ|抱き枕カバー|ブロマイド|ホロモデル|アニメ無料一挙放送|電子書籍の予約|アニメ.{0,35}スペシャルコレクション)|(?:全国ツアー|ファイナル公演|ミュージカル|ドラマ|映画|アニメ|マンガ).{0,55}(?:独占生配信|独占放送|2週連続放送|前夜祭イベント|上映開催決定|Blu-ray.{0,35}発売|第\d+期制作決定|配信開始|コラボが決定|デザインを初公開|発売)|(?:ゲーム|ガチャ).{0,50}(?:お正月|限定衣装|イベント・キャンペーン情報)|(?:撮り下ろし).{0,40}(?:特別番組|公開)|(?:日本公演|ライブ).{0,40}コメントを公開|(?:新作|限定|コラボ).{0,30}(?:キャラクターグッズ|コレクション|アイテム).{0,30}(?:発売|販売|登場)'),
    ('title_sales_training_v4',r'(?:集客|受注率|単価アップ|ブランド体験|マーケ担当|SNSコンセプト|営業資料|不動産投資|翻訳力).{0,55}(?:ウェビナー|セミナー|勉強会|講座)|(?:無料ウェビナー|無料セミナー|SNS勉強会|ブランド体験セミナー|営業資料の勉強会|不動産投資の無料オンデマンドセミナー).{0,65}(?:集客|営業|マーケ|AI活用|視聴数|SNS|開催|配信|公開開始)|(?:導入事例).{0,75}(?:アポ数|AIの回答に社名が出る割合)'),
    ('title_consumer_goods_v4',r'(?:新作フォーマルコレクション|新作メンズウォレット|レザーグッズ|限定コラボアイテム|ばらジャム|フィナンシェ\s*ラスク|スペシャルコレクション|限定アイテム|コレクションに新作).{0,75}(?:発売|販売|登場)|(?:プルオーバー|トートバッグ|マルチクリップ|クッキー缶|キャラクターコレクション).{0,60}(?:発売|販売|開催|登場)'),
)
ADDITIONAL_VETO=re.compile(r'初(?:出店|進出|上陸|開業)|初の(?:事業|技術|施設|サービス)|'
    r'国営|市営|県営|町営|県主催|市主催|公的|国立|公立|学校|保育|福祉|介護|教育施設|'
    r'医薬|医師|薬剤|臨床|鉄道|空港|港湾|脱炭素|海底ケーブル|蓄電|電力|防災|'
    r'義援|募金|チャリティー|人道|地政学|ふるさと納税|暗号資産|金融|保険|銀行|警察|消防|緊急|'
    r'選挙|投開票|国会|議会|議員|政党|知事|首長|犯罪|逮捕|暴行|性被害|人権|労働|賃上げ|'
    r'投資(?:を実施|決定|契約)|新工場|新拠点|雇用|人員削減|特許|新技術|'
    r'調査結果|市場規模|取引停止|情報流出|安全保障|法改正|株主|事業再編|新製造|国際協定|独占権',re.I)

def additional_title_proof(t):
    if ADDITIONAL_VETO.search(t):return None
    for reason,pattern in ADDITIONAL_TITLE_PATTERNS:
        m=re.search(pattern,t,re.I)
        if not m:continue
        check=t
        # Only mask the advertised sales metric/discount or explicit public
        # promotional phrase; independent business events remain protected.
        if reason=='title_advertising_v4':
            check=re.sub(r'先着\d+社|初期費用0円|最初の\d+ヶ月無料|全国\d+拠点(?=で.{0,20}初売りフェア)', ' ', check)
            if re.search(r'開運占い|運命鑑定所',t):
                check=re.sub(r'(?<=[」』])で提供開始',' ',check,count=1)
        elif reason=='title_sales_training_v4':
            check=re.sub(r'受注率|受注に変える|SNSで売上・集客|集客|アポ数|導入事例|AIの回答に社名が出る割合', ' ', check)
        elif reason=='title_entertainment_v4':
            check=re.sub(r'ファン(?:クラブ|ミーティング)限定|プレイガイド先行|ゲーム内|新規描き下ろし|限定衣装', ' ', check)
            check=re.sub(r'(?<=抱き枕カバーが)受注生産',' ',check,count=1)
        if any(rx.search(check) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO)):continue
        return reason,m.group()
    return None

# Additional owner-approved routine-event, individual content, promotional
# surveys/material, and minor existing-product feature announcements. Only
# mask context that names the routine item itself, never a separate action.
ROUTINE_V5_PATTERNS=(
    ('title_routine_meetup_v5',r'読書会「[^」]{1,150}を読む」|(?:著|編)\s*読書会開催のお知らせ|(?:経営者|成長企業|ライバー)交流会.{0,65}(?:開催|参加費)|\d{1,2}/\d{1,2}\([^)]{1,4}\).{0,20}経営者交流会|(?:経営者|成長企業)マッチングフェス.{0,65}(?:開催|月\d+日)|(?:操作説明会|家主様会).{0,65}(?:開催|月\d+日)|(?:第[一二三四五六七八九十\d]+回\s*)?M&A本音ナイト.{0,65}開催|(?:オンライン.{0,15})?大家祭り.{0,35}申込\d+名突破|ブランド体験セミナーを開催'),
    ('title_routine_arts_v5',r'(?:写真集|愛蔵版|児童文庫シリーズ|専門誌|対策本|単行本|2nd\s+Single|雑誌|Vol\.\d+).{0,85}(?:発売|重版|人気急上昇)|(?:大重版|全巻重版)|(?:直筆サイン入りシール|封入特典).{0,70}(?:フェア|発売)|(?:ツアーファイナル|ライブ).{0,35}サプライズ出演|(?:来場およびミニライブ実施|ミニライブ開催)|(?:アイドル|ボーイズグループ|アーティスト).{0,80}(?:レギュラー出演決定|出演決定)|(?:光るキャンディ|ゲーム.{0,40}限定衣装|カードRPG.{0,60}限定衣装).{0,35}(?:発売|販売|登場)|(?:芸能人|アーティスト|チャーリー・XCX).{0,55}(?:ブランド|メステール).{0,10}を着用'),
    ('title_routine_poll_v5',r'(?:別居婚|初詣デート).{0,85}(?:調査|約束|回答)|(?:恋愛|婚活|マッチングアプリ).{0,55}(?:カオスマップ|人気ランキング|満足度調査)|運気ランキング.{0,40}相性ランキング|(?:年間ランキング|ベストコスメ).{0,65}(?:第1位|1位を獲得|累計\d+賞|受賞)|(?:商品|サービス|プラットフォーム).{0,45}(?:連続シェアNo\.?1|顧客満足度100%)|(?:プレミアムサポート導入支援).{0,25}顧客満足度100%'),
    ('title_routine_guide_v5',r'(?:コンテンツ|活用例|営業|マーケティング|人事|業務委託|無料資料).{0,100}(?:ガイドを無料公開|ガイドを公開|参画ガイドを.{0,15}公開|無料シミュレーターを公開)|(?:時給・月額固定・成果報酬).{0,35}無料シミュレーターを公開'),
    ('title_minor_feature_v5',r'(?:WEB版|アプリ|コミュニティ).{0,45}(?:コメント機能を追加)|(?:接客ツール|チャット).{0,65}キーワード回答.{0,15}機能を追加|(?:構築ツール|デザインツール).{0,45}ロゴ規定ツール.{0,10}登場|(?:マッチング|naco-do ONE).{0,50}生活スタイル診断.{0,12}公開|データカタログ.{0,75}レビュー機能を提供開始'),
)

# These additional critical concepts are vetoes even when other aspects of a
# headline look promotional. Keep new channels and actual public impacts.
ROUTINE_V5_VETO=re.compile(r'初(?:出店|進出|上陸|開業)|新(?:事業|サービス|施設|プラットフォーム|ブランド|販路)|新たな(?:事業|販路|サービス|市場|施設)|'
    r'新規契約|販売権|配信権|同時発売.*新規|料金|値上げ|値下げ|価格改定|利用規約|公的|学校|保育|福祉|介護|'
    r'研究成果|技術開発|共同開発|行政|自治体|官公庁|国会|選挙|政党|首長|知事|市長|町長|'
    r'医薬|医療|病院|臨床|治療|患者|鉄道|空港|港湾|インフラ|電力|災害|事故|消防|警察|犯罪|'
    r'寄付|寄贈|募金|支援事業|人道|人権|雇用|労働|賃金|人員削減|不正|訴訟|判決|'
    r'暗号資産|投資(?:を実施|決定|契約)|上場廃止|業績|決算|株式取得|経営統合|法人化|組織変更|\d+号店',re.I)

def routine_v5_proof(t):
    for reason,pattern in ROUTINE_V5_PATTERNS:
        m=re.search(pattern,t,re.I)
        if not m:continue
        check=re.sub(r'株式会社|合同会社','法人',t)
        if reason=='title_routine_meetup_v5':
            # A quoted book topic is not a new corporate or government action.
            # Require the exact reading-event wording and date, no arbitrary
            # stripping of quoted text or adjacent factual announcements.
            if re.search(r'読書会「[^」]{1,150}を読む」を\d+月\d+日に開催',t):
                check=re.sub(r'読書会「[^」]{1,150}を読む」','読書会',check,count=1)
                check=re.sub(r'創業者(?=・)','',check,count=1)
            if re.search(r'著\s*読書会開催のお知らせ',t):
                check=re.sub(r'『[^』]{1,100}』(?=[^『』]{1,35}著\s*読書会開催のお知らせ)','書籍',check,count=1)
            check=re.sub(r'「第[一二三四五六七八九十\d]+回\s*M&A本音ナイト」','交流会',check,count=1)
            if 'ブランド体験セミナーを開催' in t:
                check=re.sub(r'ワークショップを初実施','ワークショップ',check,count=1)
            check=re.sub(r'操作説明会|成長企業交流会|経営者交流会|ライバー交流会','交流会',check)
        elif reason=='title_routine_arts_v5':
            check=re.sub(r'新規描き下ろし|新規カット\d+点|限定衣装',' ',check)
            # A single ordinary book's sales count is not a corporate result.
            if re.search(r'重版|愛蔵版|児童文庫',t):
                check=re.sub(r'累計\d+(?:万)?部突破',' ',check,count=1)
        elif reason=='title_routine_poll_v5':
            check=re.sub(r'顧客満足度100%|プレミアムサポート導入支援|国産統合型ERP',' ',check)
            if re.search(r'別居婚|初詣デート|運気ランキング',t):
                check=re.sub(r'\d+人調査|\d+名調査',' ',check)
        elif reason=='title_routine_guide_v5':
            # Advertising a free how-to guide, not launching a financial
            # product; mask only the enumerated subject and cost comparison.
            if re.search(r'無料資料.*活用例.*リスク対策.*ガイドを公開',t):
                check=re.sub(r'金融機関向け無料資料|銀行・保険・証券など\d+業態の活用例','無料資料',check)
            if re.search(r'グローバル人事へ.{0,85}ガイドを無料公開',t):
                check=re.sub(r'グローバル人事へ','担当者向け',check,count=1)
            if '無料シミュレーターを公開' in t:
                check=re.sub(r'時給・月額固定・成果報酬','報酬比較',check,count=1)
        elif reason=='title_minor_feature_v5':
            # Only a review-function addition on an existing data catalogue.
            # Preserve any additional opening, offering, agreement etc.
            if re.search(r'ブランディング支援サービス.{0,65}構築ツール.{0,45}ロゴ規定ツール',t):
                check=re.sub(r'ブランディング支援サービス','ブランディングツール',check,count=1)
            if re.search(r'データカタログ.{0,75}レビュー機能を提供開始',t):
                check=re.sub(r'レビュー機能を提供開始','レビュー機能を追加',check,count=1)
        if any(rx.search(check) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO)):continue
        # No unanchored function or new product claim; the proof is the actual
        # specific headline phrase matched above.
        return reason,m.group()
    return None

# Candidate v6: narrow explicit routine content. Keep material announcements
# even when the same headline also mentions a promotion. No URL/version
# changes, so previously issued proofs remain stable.
ROUTINE_V6_PATTERNS=(
    ('title_routine_event_v6',r'(?:新卒採用イベント|企業IR[＆&]個人投資家応援イベント).{0,90}(?:追加日程|開催|参加)|(?:ウェビナー|セミナー).{0,100}(?:実践アプローチ|再配信)|(?:テクノロジー展示会|CES\s*\d{4}|AI・人工知能EXPO|AI博覧会|イプロスAI|東京オートサロン).{0,65}出展|相続マスター講座.{0,30}修了|翻訳力講座.{0,24}開講|(?:マーケティングトレンド予測|研修内容が現場で|見えない自分資産|ホワイトペーパー).{0,100}(?:無料公開|無償公開)'),
    ('title_routine_award_v6',r'国家資格キャリアコンサルタント試験に合格|編集部が選ぶ10大建築人.{0,20}選出|Network Recruiting AWARD.{0,75}受賞|ホワイト企業認定.{0,30}(?:取得|GOLD)|Next CIO.{0,40}受賞|日経サステナブル総合調査.{0,55}獲得|Billboard JAPAN.{0,65}三冠獲得|ベストコスメ選出|Yahoo!ショッピング月間ベストストア.{0,90}受賞|(?:拠点別年間集客大賞|SUPER DELIVERY年間大賞).{0,70}(?:受賞|発表)|(?:見込み顧客情報\d+件から\d+社のアポイントを獲得)|(?:賃貸管理戸数増加率.{0,100}MVP企業に選出)|(?:WAF運用監視サービス市場.{0,50}シェアNo\.?1を獲得)'),
    ('title_routine_program_v6',r'(?:コラムサイト.{0,65}Podcast.{0,65}配信を開始|コラボ壁紙プレゼント|(?:新番組|公式ラジオ番組|年末音楽番組|バラエティ番組).{0,65}(?:スタート|決定|放送|開催|配信|出演)|番組イベント.{0,100}開催決定|(?:YouTube番組|YouTubeチャンネル).{0,85}(?:公開|配信スタート|累計再生回数\d+|新企画)|公式YouTube新企画|開運ラジオ|ラジオ.{0,65}公開収録開催決定|ラジオ.{0,25}周年特別企画.{0,80}対談|YouTubeプレミア公開|年末生放送.{0,100}YouTube.{0,12}配信|スペシャル対談.{0,35}(?:松本人志|芸能人|アーティスト)|音声教養メディア.{0,40}配信開始)'),
    ('title_fund_promotion_v6',r'想定利回り.{0,100}ファンド.{0,25}公開|「オルタナバンク」.{0,100}ファンド.{0,30}公開|スワップポイント最大\d+[%％]増額キャンペーン'),
    ('title_minor_feature_v6',r'LINEから声で質問できる新機能|AIサムネイル生成機能.{0,15}提供開始|取引履歴のCSVダウンロード機能|採用サイトを刷新|公式ホームページを全面リニューアル|(?:Instagram運用|Instagramのストーリーズ).{0,75}(?:DM自動化機能|再リリース)'),
    ('title_consumer_goods_v6',r'(?:スマホケース|アンブレラチャーム|フールセック缶|パンダシュークリーム|ジュエリー).{0,50}新登場|ゲームアプリ.{0,65}コラボ開催決定|期間限定イベント.{0,80}お正月限定衣装|家族会議シート.{0,70}新年の抱負づくり'),
)
ROUTINE_V6_VETO=re.compile(r'新会場を(?:新設|開設)|(?:初出店|初上陸|初進出)|正式(?:発表|決定)|大規模|新たな(?:サービス|施設|事業|販路|市場)|変更された制度|'
    r'救援|緊急|公的|自治体|政治|党首|会見|国会|議員|選挙|官公庁|公立|国立|学校|保育|介護|福祉|医療|治療|医師|患者|'
    r'支援金|助成金|補助金|雇用|労働|賃金|人手不足|人員削減|公安|警察|消防|犯罪|差別|人権|'
    r'安全性|不具合|事故|災害|停電|テロ|サイバー攻撃|不正|訴訟|防災|交通|空港|港湾|鉄道|インフラ|海底ケーブル|電力|'
    r'研究成果|技術開発|特許|権利取得|規制|法改正|制度|利用規約|料金|価格改定|値上げ|値下げ|月額\d+円.{0,10}改定|'
    r'金融庁|銀行|保険|暗号資産|投資(?:を実施|決定|契約|勧誘)|投資被害|配当|決算|業績|上場|資本|株式|株主|資金調達|'
    r'新規(?:サービス|事業|契約)|提供終了|サービス終了|事業譲渡|事業再編|倒産|撤退|契約締結|新規参入|業務提携|共同開発',re.I)

def routine_v6_proof(t):
    for reason,pattern in ROUTINE_V6_PATTERNS:
        m=re.search(pattern,t,re.I)
        if not m:continue
        check=re.sub(r'株式会社|合同会社','法人',t)
        # Remove only an unmistakable generic context label. Do not remove an
        # actual actor, policy, financial disclosure, price or contractual term.
        if reason=='title_routine_event_v6':
            check=re.sub(r'新卒採用イベント','採用説明会',check,count=1)
            check=re.sub(r'採用説明会','説明会',check,count=1)
            check=re.sub(r'マーケティングトレンド予測','マーケティング資料',check,count=1)
        elif reason=='title_routine_program_v6':
            check=re.sub(r'Podcast「[^」]{1,50}」の配信を開始','Podcastの配信',check,count=1)
        elif reason=='title_minor_feature_v6':
            check=re.sub(r'(?:新機能|AIサムネイル生成機能|取引履歴のCSVダウンロード機能)を提供開始', '既存機能を追加',check,count=1)
            check=re.sub(r'採用サイトを刷新','ウェブサイトを刷新',check,count=1)
        elif reason=='title_routine_award_v6':
            check=re.sub(r'ホワイト企業認定','民間賞',check,count=1)
            check=re.sub(r'国家資格キャリアコンサルタント試験に合格','資格試験合格',check,count=1)
        if any(rx.search(check) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO)):continue
        return reason,m.group()
    return None


# v7 isolated candidate: explicit routine promotions; retain every established veto.
ROUTINE_V7_PATTERNS=(
    ('title_seasonal_discount_v7','(?:Amazon.{0,45}(?:スマイル(?:セール|SALE)|初売り)|(?:新春|初売り|年末年始|年末特価|バレンタイン).{0,85}(?:福袋|抽選会|半額キャンペーン|[0-9０-９]+[％%]\\s*OFF)|(?:福袋|開運バッグ).{0,65}(?:販売|登場)|(?:購入|入会).{0,90}ギフトカード.{0,40}キャンペーン|ギフトカード.{0,90}(?:入会|購入)キャンペーン|(?:クーポン|優待割引|割引チケット).{0,45}(?:拡充|新登場|開始)|(?:新年|年末年始).{0,80}初月0円|お年玉PayPayポイント.{0,30}当たる)'),
    ('title_catalogue_v7','(?:グッズが登場.{0,45}販売開始|(?:WINTER GOODS|OFFICIALグッズ).{0,65}販売開始|(?:トレーディングカードゲーム.{0,40}ガイド|Blu-ray|BD-BOX).{0,65}(?:発売|特典デザイン公開)|LINE公式スタンプ.{0,80}販売開始|(?:パズルバッジ|コラボパーカー|キャラクター.{0,50}スペシャルアイテム|コラボレーションダウン).{0,75}(?:販売|予約開始|発売|登場)|限定表紙版.{0,60}(?:登場|先行公開)|(?:表紙|巻頭グラビア).{0,70}(?:全ビジュアル解禁|巻中グラビア|推しの生写真BOOK))|(?:新刊『[^』]{1,100}』.{0,40}発売|入門書『[^』]{1,100}』.{0,40}Kindleで発売|検定問題解説集.{0,25}発売|(?:グッズ|キャラクター).{0,65}(?:描き下ろし|フィギュア).{0,50}(?:登場|発売)|(?:フィギュア|オンラインくじ).{0,75}(?:あみあみ限定特典|発売決定)|(?:スマホがレトロ携帯ゲーム機に).{0,50}予約販売開始|(?:アナログレコード).{0,90}発売のお知らせ|(?:Bowers & Wilkins|ステレオサウンド).{0,85}Anniversary.{0,30}発売)'),
    ('title_seasonal_food_v7','(?:(?:干支ケーキ|干支パン|年明けうどん|あんもち雑煮うどん|お祝い餅の大判焼|くりーむパン あまおう苺|冬限定スイーツ|バレンタインシーズン.{0,60}アフタヌーンティー|ストロベリーアフタヌーンティー|ストロベリーミューズ・アフタヌーンティー).{0,90}(?:販売|発売|登場|提供開始|スタート)|(?:特別御朱印|ふるさと納税サイト.{0,60}返礼品も多数掲載中|返礼品も多数掲載中).{0,60}(?:頒布|$)|年末年始にのんびり漫画.{0,65}ポイント還元|新春書き初め大会|(?:季節|未年)デザインの掛け紙で販売)|(?:あんこ博覧会.{0,50}期間限定出店|(?:年末年始の期間限定).{0,45}発売.{0,35}ラーメン|(?:バレンタイン).{0,80}(?:プレミアムチョコレートシリーズ|限定コレクション).{0,40}(?:登場|解禁)|季節.{0,40}フレグランス.{0,25}販売|(?:干支・未|干支・羊).{0,45}コインケース.{0,15}発売|新春の干支顔出しパネルが登場|新春を彩る門松.{0,25}登場|(?:新春|お正月).{0,60}(?:マルシェ|書き初め大会)|(?:ホテル|リゾート|宿泊|フォトウェディング).{0,70}(?:特別プランを販売|期間限定プランを販売開始).{0,5}$)'),
    ('title_hobby_poll_v7','(?:(?:婚約指輪|プロポーズ|浮気の境界線|お年玉の渡し方|夫婦の寝室|交際期間と結婚のタイミング).{0,30}意識調査|(?:年の差恋愛|2026年の恋愛に満足|クリスマス前に知りたい、女子高生の本音|年末年始は誰と過ごすことが多い|ほぼ寝正月|ポイ活って何してる|好きな.{0,15}出演ドラマランキング|カーナビの声にしたい芸能人|開運・金運・強運のご利益の強さで選ぶ|叶えたいご利益とその強さで選ぶ|推し活層の「スピ活」))|(?:(?:人気ランキング).{0,65}ゴルファー.{0,60}クラブを調査|(?:年末年始の過ごし方|ラーメンにまつわるアンケート|髪のポイントランキング|相手国の魅力ランキング|趣味全般に約.{0,30}使う).{0,70}(?:調査|発表|$))'),
    ('title_show_v7','(?:(?:ＢＳテレ東「全力YELL！ボートレーススピリッツ」.{0,30}放送内容|(?:ゴルフサバイバル|天下人の名城 特別公開).{0,100}放送|声優学科の在校生.{0,30}出演.{0,70}放送開始のTVアニメ|テレ東深夜音楽番組.{0,60}代打ゲストMC|銀シャリ橋本も感動.{0,90}放送|公式YouTubeチャンネル「選挙ドットコムちゃんねる」.{0,70}ゲスト出演回数|新年料理を紹介|新CMを公開|ラジオ番組.{0,70}旅行Vlogプレミアム上映会))|(?:公演.{0,70}アーカイブ映像を公開|声優.{0,50}録り下ろしボイス.{0,50}リリース決定|第\\d+期.{0,30}Blu-ray.{0,40}発売|(?:ラジオ|音楽番組).{0,80}(?:放送300回|公開収録を開催|前半放送内容)|(?:ReoNa|＝LOVE).{0,100}(?:出演|生歌唱)|(?:サカナクション).{0,50}FC会員限定抽選受付中|(?:グラビア|表紙).{0,70}(?:表紙を飾る|全ビジュアル解禁)|アーティスト.{0,80}MVがついに完成|アニメ.{0,70}コミックマーケット.{0,10}出展|(?:D AWARDS|アワード).{0,70}独占で生配信)'),
    ('title_routine_gathering_v7','(?:(?:GPUサーバー販売代理店感謝イベント|社内クリスマスパーティー|社員約[0-9]+名が集うクリスマス会|社長限定.{0,60}新年会).{0,40}開催|AI:Promo中小企業・店舗向けウェビナー.{0,70}配信開始)|(?:オンラインレッスン「HAPPY HOLIDAY」開催|(?:人材育成の取り組みを題材とした教育ケース).{0,80}セミナーで活用|(?:無料体験会).{0,40}大阪市で開催)'),
)
ROUTINE_V7_VETO=re.compile('初出店|初上陸|初進出|初開業|シリーズ初|地区初|初の(?:事業|サービス|技術|施設)|ふるさと納税|銀行公式アプリ|福利厚生サービス|OFFICIAL STOREオープン|公式YouTubeチャンネル「選挙ドットコム|飲食業界の人手不足|人材開発支援助成金|翻訳学校|情報漏洩対策|というテーマのウェビナーを開催|運営サービス|新たな(?:事業|サービス)|新規参入|事業を開始|事業開始|人材育成の取り組みを題材|DJI.{0,50}無料体験会|内々定率|災害|防災|警察|医療|医薬|実家じまい|政治|政策|制度|研究成果|寄贈|寄付|募金|国会|市主催|県主催|自治体|教育ケース|新規事業|提携を締結|契約を締結|運行開始|安全性|市場参入|事業を拡大|事業拡大|支援事業',re.I)

def routine_v7_proof(t):
    if any(rx.search(t) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO)):return None
    for reason,pattern in ROUTINE_V7_PATTERNS:
        m=re.search(pattern,t,re.I)
        if m:return reason,m.group()
    return None


# Narrow routine announcements. Topics of explicitly identified pre-existing
# courses are not reports of the described hazard or regulation itself.
ROUTINE_V8_TOPIC_EVENTS=(
    r'洋上風力・海底ケーブルの地質・地盤リスクを産総研の海底地質図で把握【\d{1,2}月\d{1,2}日、\d{1,2}日/無料セミナー再配信】',
    r'【Sharely登壇】ARX法律事務所主催セミナー「再検討:バーチャルオンリー株主総会―会社法改正の議論と実務の蓄積から考える、導入の是非と運営のあり方―」に登壇',
    r'「弁護士が解説!AI時代の情報漏洩対策の基本―会社の情報を守り抜くために、今すぐ知っておきたいこと―」を無料・オンラインにて開催',
    r'『(?:【調達・購買向け】取引先の値上げや供給途絶にどう備える\?|【ユーザー企業向け】高まる事業停止リスク、セキュリティ投資は次に何を優先すべきか\?|SCS評価制度×ひとり情シス、EDR導入・運用の壁をどう乗り越える\?|【再放送】そのフォントの使い方、ライセンス違反かも\?意図せず訴訟へ繋がる前に|【再放送】フロー分析だけではWAN障害の“原因特定”が進まない、そのネックとは\?|バックアップがあっても、ランサムウェア感染時に本当に業務を復旧できますか\?|【情シス・インフラ担当向け】ランサムウェアにバックアップまで狙われたら、データを戻せますか\?|SCS評価制度の★3・★4、取引先から求められる対策水準を満たせるか\?)』というテーマのウェビナーを開催',
)
ROUTINE_V8_PATTERNS=(
    ('title_existing_course_v8',r'(?:ITエンジニア向けカンファレンス「Developers Summit|Master of Wine.{0,35}マスタークラス).{0,100}開催'),
    ('title_cultural_award_v8',r'大佛次郎賞に.{0,100}大佛次郎論壇賞に|日興アイ・アール.{0,65}ホームページ充実度ランキング.{0,100}最優秀サイト|見込み顧客情報\d+件から\d+社のアポイントを獲得.{0,60}商談創出の成果|(?:デザイン賞|International Design Awards).{0,65}作品.{0,30}受賞|サウナ業界の総合アワード.{0,80}受賞施設|(?:Makuakeランキング1位獲得|応援購入総額\d+万円突破).{0,100}(?:登場|販売|発売)'),
    ('title_routine_show_v8',r'地上波タブーのニューメディア.{0,50}最新回公開|TOKYO FM 新番組.{0,55}新番組|「絶景の旅先×ピアノ」で旅の喜びが増幅する体験.{0,100}コラボレーション企画.{0,100}開催'),
    ('title_temporary_retail_v8',r'所属ライバー向けに撮影の優待を開始|あんこ博覧会.{0,50}期間限定出店'),
    ('title_routine_article_poll_v8',r'【\d{1,2}月号】AI Search Magazine.{0,15}公開|(?:のど飴|ミントタブレット).{0,100}(?:購入の山|出現率)|仕事の日のコーヒー.{0,60}よく買う場所'),
)
ROUTINE_V8_VETO=re.compile(r'選挙ドットコム|B型肝炎給付金|人手不足と採用課題|新体制で活動再開|年内発送可能の返礼品|架空ECで検証|製造業での実践で|年間流通額ランキング|プロジェクト始動期|アーユスNGO大賞|AI関連講座を拡充|Forbes JAPAN|人材開発支援助成金|公式グローバルファンコミュニティ|出資|買収|取引停止|恒久店舗|常設店|新たな販路|新しい販路',re.I)
def routine_v8_proof(t):
    # These are whole headline templates; no extra announcement is ignored.
    for pattern in ROUTINE_V8_TOPIC_EVENTS:
        m=re.fullmatch(pattern,t,re.I)
        if m:return 'title_existing_course_v8',m.group()
    for reason,pattern in ROUTINE_V8_PATTERNS:
        m=re.search(pattern,t,re.I)
        if not m:continue
        check=t
        if reason=='title_cultural_award_v8':
            if re.search(r'ホームページ充実度ランキング.{0,100}最優秀サイト',t):
                check=re.sub(r'全上場企業ホームページ充実度ランキング','ホームページ充実度ランキング',check,count=1)
            if re.search(r'「展示会DX」の自社実証で商談創出の成果を確認!$',t):
                check=re.sub(r'「展示会DX」の自社実証で商談創出の成果を確認!$', '「展示会DX」の自社販促結果',check)
        if reason=='title_temporary_retail_v8' and re.search(r'^【関東初(?:出店|上陸)】.{0,100}スイーツブランド.{0,80}あんこ博覧会.{0,50}期間限定出店!?$',t):
            check=re.sub(r'^【関東初(?:出店|上陸)】','【期間限定催事】',check,count=1)
        if any(rx.search(check) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):continue
        return reason,m.group()
    return None


# v9: explicit, whole-headline routine leisure, goods and consumer content.
# Keep every established material-news veto; no category-only exclusion.
ROUTINE_V9_PATTERNS = (
    ('title_seasonal_food_v9', '(?:\\d{4}-\\d{2}のレモンが販売中長雨が実りを呼んだ「松戸のレモン」~収穫開始から\\d+年、鵜殿シトラスファームの挑戦~|【[^】]+】『中国料理 桃花林 オーダーブッフェ』を\\d{4}年\\d+月\\d+日より開催|【ゆず庵】成人の日は「お祝いコース」で乾杯!\\d+日間限定でアプリ来店スタンプ\\d+個プレゼント|魔法のパスタ伊集院店、年末年始の\\d+日間は\\d+時から\\d+時まで通し営業)'),
    ('title_leisure_event_v9', '(?:大阪・蛍池から石橋、豊中へ!市をまたいだ阪急沿線\\d+駅で、\\d+店舗がつながる\\d+日間の飲み歩きイベント「飲みにいきたい!\\d{4}」が\\d+月\\d+日に開幕|新年に、熱さを頑張らず楽しむサウナを。千葉・香取「おふろcafe かりんの湯」で\\d+月\\d+日・\\d+日に「Mellow Sauna Day」開催|[”"「]?新春蔵出し販売[”"」]?を実施!|歳末大売出し のお知らせ|.*「イルミネーションアワードで1位を獲得した連続年数の長さ日本一」に登録)'),
    ('title_fan_content_v9', '(?:.*一夜限りのライブインスタレーション「[^」]+」のアーカイブ映像を公開|『Mr\\.都市伝説 関暁夫の裏都市伝説』、新作「[^」]+」全\\d+話を\\d+月\\d+日\\([^)]*\\)より「タテドラ」で配信開始|谷口悟朗監督プロデュース『[^』]+』美術展 開催決定!|ショートフィルムファンが選んだブリリアショートショートシアターオンライン\\(BSSTO\\)年末年始アンコール配信が本日スタート! 年明けは「[^」]+」|.*ツアーファイナル公演を.*にて開催!全\\d+都市\\d+公演、自身最大規模となる合計約[\\d.]+万人を動員!|fav me、\\d+都市を巡った全国ツアーを笑顔と涙で完遂 .*での\\d+周年記念公演を発表|STU48「[^」]+」で.*全国ツアー「[^」]+」.*ツアーに幕!結成\\d+周年記念リバイバル公演内容も発表|\\d+月\\d+日\\([^)]*\\) スターズ神戸戦 試合結果 +勢いとまらず\\d+連勝、\\d+-\\d+で勝利!|.*ハイパーゲーム大会 FINAL』が東京ドームで閉幕!.*王座を掴んだのは『[^』]+』!|競泳・[^選]+選手が「ジャパンオープン\\d{4}\\(50m\\)」で自由形\\d+冠!\\d+m・\\d+mで優勝)'),
    ('title_consumer_catalogue_v9', '(?:『[^』]+』より、[^!]+制服がリニューアル!サンプル展示も決定!【株式会社コスパ】|『[^』]+』[^!]+制服がリニューアルして登場!サンプル展示も決定!【株式会社コスパ】|.*チタンフライパン「[^」]+」がMakuakeに再登場|電子タバコ「[^」]+」、先着\\d+セットの先行販売が\\d+時間\\d+分で完売|【ANNA SUI】\\d{4} NEW YEAR COLLECTION|AZUL BY MOUSSY\\([^)]*\\)がsantafe\\([^)]*\\)とのコラボレーションを\\d+月\\d+日\\([^)]*\\)より発売|ヒュンメルがガンバ大阪の限定ユニフォームを発表!|カワサキから「[^」]+」の\\d{4}年モデルが登場│\\d{4}年\\d+月\\d+日\\([^)]*\\)に発売)'),
    ('title_consumer_poll_v9', '(?:【おうちにプロ】(?:カーペット・ラグの汚れと|数日自宅を空けた後の)清掃実態に関するアンケート調査|【親子映画鑑賞実態調査】子供の映画館デビューは「\\d+歳」が最多 子育て世代を中心に外部サービスのクーポン利用が進む|【ライブ配信視聴者\\d+人調査】投げ銭の呼びかけに\\d+%が抵抗感、\\d+%が視聴をやめた・減らした経験|寝具のダニ対策、十分にできていないと感じる人は[\\d.]+% \\d+名に実施状況と日々の負担を調査\\(さよならダニー調べ\\)|\\d+人に聞いた!不要な家具・家電の買取査定、まずはメール査定を利用したい人が[\\d.]+%で最多\\(Reバイヤーズ調べ\\))'),
    ('title_routine_promotion_v9', '(?:写真教室「EOS学園」でオンデマンド配信講座を開始 プロ写真家の撮影テクニックを自分のペースで繰り返し学べる機会を提供|(?:株式会社[^、]+|[^、]+株式会社)、(?:採用サイト|コーポレートサイト)を全面リニューアル|Copia、公式サイトをリニューアル。和紙と筆のデザインに込めた「Empower Japan」|\\d{4}年\\(令和\\d+年\\) 株式会社[^、]+ 年頭ご挨拶|.*ダイエットサポートアプリ「遺伝子博士ダイエット」を大幅リニューアル|.*「年末年始おみくじクーポン」を\\d+月\\d+日より実施!|【YouTubeチャンネル開設】AIに関心はあるが業務で使えていない経営者・ビジネスパーソン向け「AI、これで大丈夫」を本格始動|冬コミで「読む側」から、来年は「つくる側」へ。漫画制作サービス「GreenHorn」の新機能を紹介)'),
)
def routine_v9_proof(t):
    if any(rx.search(t) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    for reason,pattern in ROUTINE_V9_PATTERNS:
        m=re.fullmatch(pattern,t,re.I)
        if m:
            return reason,m.group()
    return None


# Newly reviewed titles from the 11:25 intake; exact headline only.
ROUTINE_DEC29_1125_TITLES = frozenset(('2027年冬の新作放送前に、過去シリーズを無料で!『SAKAMOTO DAYS』『マッシュル-MASHLE-』アニメ『ワンパンマン』人気アニメ3作品を12月31日(木)よりABEMAで順次無料一挙放送', '【2027年1月開催】プログラミング知識ゼロから自社専用のAIエージェントを構築!「AI時代のエージェント構築ワークショップ」を全国向けに開催', '【Art-Hack】2000年以降生まれの作家4名によるグループ展「ZERO ZERO : FIRST SIGNAL」、銀座で2027年1月12日から開催', '【HAKODATE 海峡の風】オイルと塩で味わう、冬限定の創作SUSHI会席が登場', '【フレッズカフェ】新年は "食感" に夢中!「とろじゅわドーナツ」など、食感の楽しさが詰まったパンが1月3日より登場!', '【ワカモノリサーチ調査】令和の若者が冬にテンションが上がるのは「大みそか?」「イルミネーション?」「雪?」', '【阪急ベーカリー】【フレッズカフェ】待望の再登場!昨年大人気だった "生ドーナツ(とろけるリッチショコラ)"でとろける幸せ体験を', 'おふろcafe 白寿の湯にて、温泉と食を楽しむお正月イベントを開催。寝かせ玄米(R)の餅つき、マグロ解体ショー、年賀状風呂などを実施します', 'お客様の未来をときめかせる提案力とは?エスグラオンライン勉強会で学ぶ、カウンセリングと価値提供の本質', '横浜で店舗経営者の交流会を1月12日に開催予定 テーマは「オーナーが現場を離れても回る店のつくり方」|店舗経営者倶楽部', '正月は旨い酒が吞みたいセール のお知らせ', '申し込みは最終1,175名 「全国大家祭りオンライン 3DAYS」初日を八重洲とオンラインで開催', '船橋駅で、日本の高品質な素材で 本場の製法そのまま再現 “ふわぁしゅぁ”食感 行列必須の大人気・台湾カステラが買える!', '魔法のパスタ伊集院店、2026年の人気生パスタBEST10を発表!上位10品で11,230食'))
def routine_dec29_1125_proof(t):
    if any(rx.search(t) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    if t in ROUTINE_DEC29_1125_TITLES:return "title_routine_dec29_1125",t
    return None


# Re-reviewed exact routine announcements; no broader veto relaxation.
ROUTINE_DEC29_REVIEWED_TITLES = frozenset(('シックスハンドレッドホールディングスによる学生向けアイデアコンテスト「600HD BUSINESS DESIGN CAMP 2027」が開催決定', 'Cognition AI Japan、関西大学でソフトウェア開発の未来とAI時代に求められる人材像について講義を実施', '「語りたくなる体験」は、二度目にも選ばれるか。2026年のブランドと生活者の関係を振り返る', '今年動いた大家が語る「2026年の振り返り」 全国大家祭りオンライン 3DAYS、12月27日~29日開催', 'eスポーツチーム「REJECT」IdentityV部門、『第五人格 Fan Meeting&2026秋季IJL決勝戦「荘園クリスマスマーケット」』に出場', '【調査レポート】既存クライアントの60%が「AI時代だからこそ会食や食事会が重要」と回答', 'レジカスタジオ初 コミカライズ同名作品がアニメ化', '『警視庁麻薬取締課 MOGURA −黒トクリュウ潜入捜査−』Pxrge Trxxxperの密着ドキュメンタリーの前編をABEMAにて公開!撮影当時19歳・演技経験ゼロでW主演に抜擢...試練の舞台裏に迫る', '2027年1月の新着配信ラインナップを発表!2026年社会現象を巻き起こしたM!LKの全国アリーナツアー『M!LK ARENA TOUR 2026-2027「シャカリキレボリューション」』を独占生配信', '賞金100万円の大型イベント「MIXPO AWARD 2026」最終決戦・授賞式を開催!今年の“トップオブミクチャ”は山本紗彩に決定', '【特別広告:冬のおともににじさんじ】出会えたらラッキー!東京・大阪のタクシー車窓&渋谷マークシティ ランタンディスプレイに「にじたうん 1ちょうめ」が2026年12月27日(日)より順次登場!', '【先行販売決定】 Disney THE MARKET in 伊勢丹新宿店', '【KANSAI COLLECTION 2027 SPRING&SUMMER 】大注目『KIM JI WOONG』が初登場!MCは初挑戦『岡田結実』&4度目『ぺこぱ』に決定!ほか、豪華ゲストら出演!', '「第24回琉球海炎祭2027」早割先行(先着)・海外在住のお客様向けチケット・JTB ホスピタリティパッケージ販売を開始', '東急歌舞伎町タワー1月開催のイベントを紹介!餅詰め放題×DJ「MOCHI MOCHI BEAT CHALLENGE」や「ヨーヨー×DJ」SPIN POP! Vol.01を開催!', '「AI・DX総合展 2027 冬 名古屋」など3展、1月27日から同時開催!テレビでも紹介された名古屋展が、2度目の開催へ', '【加賀温泉郷】新年の幸せを祈願して初詣の寺社めぐりと「山中座」で新春舞台開き!', '酒類業界最大級の団体・日本酒造組合中央会「日本酒イベントカレンダー 2027年1月版」を発表!', '【FC東京 × レジーナクリニックオム SPECIAL INTERVIEW Vol.2】今、注目を集めるストライカー・長倉幹樹。躍進の原動力と、ピッチで戦う男の美容事情。', '「ナムちゃんねる」でヒューマノイド「Unitree R1」が相方候補として面接に。12月20日に動画を公開', '【プロ野球選手(MBLのシカゴ・カブス傘下に所属/外野手)】常松広太郎さんが母校・洗足学園大学附属幼稚園を訪問!野球や鬼ごっこで交流', '『ファミリーガバナンスの教科書―託す力×継ぐ力の鍛え方』無料出版記念イベントを開催- 2027年1月27日(水)16時~ 於・中央経済社イベント会場参加/オンライン-', '犬好きボーイズグループ・W1N(ワン)1月11日デビュー!1月30日にZepp Shinjukuワンマン決定!メンバー・河下楽を先行公開!岡嶋かな多・パパイヤ鈴木・KABA.ちゃんらクリエイター集結', '岐阜の六ヶ寺で七福神の秘仏を一斉に御開帳「新春夢めぐり」 令和9年は1月10日(日)まで延長', '新しい年、広報・PRパーソンとして気持ちも新たにキャリアの一歩を踏み出しませんか?【2027年キャリア投資】取得者急増の実務資格「PRエキスパート中級」認定試験を1月9日に開催します!', 'いま注目の3組のアーティストが集結! FESTIVAL OUT×RUBY TUESDAY Sound Of Liberty Vol.3', '『あと何回、父のクルマに乗れるだろう』 年末の帰省シーズンに、娘が父の安全を想う特別動画を公開', '【海洋博公園】「海洋博美ら海通信1月号」発行!', '選ぶ楽しさ、贈る喜び。リーガロイヤルホテルのショコラ2ブランド全16種が勢揃い。Valentine’s Day Collection 2027', '【WEB限定】ハワイ発パワーストーン専門店「マルラニハワイ」より、「金運と厄除けの浄化パック 2027」、期間限定で発売開始!', '「関東大家祭り2026」参加のきっかけは7割超が「人づて」 77.4%がすでに大家コミュニティに参加、当日の受付フォーム369件を集計', '神垣陸選手 入籍のお知らせ', 'WEB小説投稿サイトで話題のオフィスラブ『ブラック勤めのストレス発散に同僚とイチャラブしたら、社内ハーレムできちゃいました』待望のコミカライズ作品、ComicFestaにて配信開始!', 'WEB小説投稿サイトで話題の異世界ファンタジー『幼馴染勇者の溺愛執着は完全に誤算でした。~1回で終わるわけないよね?~』待望のコミカライズ作品、ComicFestaにて配信開始!', 'ORICO、MagSafe対応磁気カードリーダーを発表--SD/TF 3.0デュアル同時読み取り最大104MB/s・ProRes動画直接保存・100W PD充電・幅広い互換性で創作効率を強力サポート', '日本コロムビアグループ、魔暦28(2026)年12月17日(木)配信シングル聖飢魔II『押忍-Os-』の全編生成AI活用MVを制作', 'Y.S.C.C.横浜のF2優勝・F1昇格が決定!得点王は小竹銀蔵(白山)!【メットライフ生命Fリーグ2026-27 ディビジョン2】', '初デート後のLINEはいつ?45%が「帰宅したころ」、相手から来ないと51%が「脈なしだと思う」【男女240人調査】', 'ノルウェーから日本へ。FORMOE、北欧の哀愁とシネマティック・ポップ、そして a-ha ゆかりの音楽的遺産を日本のリスナーに届ける', '美しさも、愛らしさも、思いのまま。 私立恵比寿中学・仲村悠菜が、「blt graph.vol.118 セブンネットショッピング限定版」の表紙を飾る。', '車山神社、元旦に「歳旦祭」と「雪中禊」を斎行 標高1,925mの山頂で初日の出を仰ぎ、一年の安泰を祈る', '【アパマンショップ】新豊洲「べあ~君のクリスマスマルシェ」本日12月27日が最終日。売り切れた木工細工も店頭で注文可能', '【2027年1月開講】AIを「使う」から「任せる」へ!自分専用の「AI社員」を60分で構築する実践型オンラインワークショップを開催', '「ピッコマ」12月のおすすめオリジナル作品ラインアップ第6弾を公開!SMARTOON(R)新作3作品が登場!', '〈TOUFU TOKYO〉RE BONSAI(TM) FAIR 2026年12月28日(月)~2027年1月5日(火)', '2026年、松竹芸能大阪で一番“平場”が強い若手芸人が決定!', 'Travelpayouts、旅行ブロガー向けにX・LINEでの日本語の情報発信を強化、フォロー&リポストキャンペーンも実施', '日本の消費者調査:マットレス購入前に46.0%が「試し寝なし」。オンライン購入で自分に合う寝心地をどう見極める?', '【屋根修理の費用相場は30万円までが74%】この1年に屋根を直した89人に調査!業者の決め手は知り合いの紹介が最多', '【職場で老眼鏡をしないのはなぜ?】着用率としない理由を496人にアンケート調査', '大畑隆也選手 入籍のお知らせ', 'デビューから43日でApolloRed1初来日公演へ。HISPLINTERが見出した新鋭ラッパーya$me、2nd Single『my shawty』を12月27日リリース', '京都・上七軒、わずか8席の異空間で「無限焼き鳥・無限串揚げ」が各4,980円!ヤツガレ余白が提案する、名物鶏白湯ラーメンで締めくくる新しい京都の夜', '「こたつ屋台フェス」この冬は5会場で開催 浅草・藤沢・千葉・甲府・宇都宮に屋外のこたつが並ぶ', '『セボンスター』のラッキー宝石を天然宝石で再現!「大人のセボンスター ハートウィングスターペンダント」が宝石専門店KARATZより登場', '「干支引継ぎセレモニー」を開催しました!~三が日限定でムフロン「クロスケ」が特命園長に就任!~', '世界最高峰UCIグラベルワールドシリーズの日本ラウンド、HYSK GRAVEL CLASSIC YAKURAI 2027 presented by GRAVELKING 7/9(金)~11(日)開催', '唐十郎と川村毅の“葵上”現代劇二作品 ティーファクトリー『AOI』『六号室』~葵上より~まもなく開幕 1月8日(金)より吉祥寺シアターにて', 'スタジオTVB 京都店、冬から春の撮影相談会を実施!祇園、八坂の塔など人気4ロケーションをご案内', '『第10回 ももいろ歌合戦』タイムテーブルと組分けを発表!アイドルメドレーには田中れいな、超ときめき(ハート)宣伝部、松井珠理奈ら総勢200人以上が大集結!『Yes! 東京』『キュートなキューたい』などお届け', '自然な出会いを望む若者は87.6%、半年間で理想の出会いを経験したのはわずか11.9%。「マチアプ疲れ」の真実と、出会いの常識を変える「ミングルアプリ」とは?', '美味しくなるおまじない「萌え萌えきゅん」を生み出したレジェンドメイド・hitomiがメイド歴22周年を迎えました!', '約110gの「持ち歩ける映画館」A18 Lite、第2弾のページを先行公開'))
def routine_dec29_reviewed_proof(t):
    if any(rx.search(t) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    if t in ROUTINE_DEC29_REVIEWED_TITLES:return "title_routine_dec29_reviewed",t
    return None


def title_proof(row):
    if row.get('feed')!=FEED or not date_time(row.get('date')) or not isinstance(row.get('title'),str):return None
    u=urlsplit(row.get('url',''))
    if u.scheme!='https' or u.netloc not in ('prtimes.com','prtimes.jp') or not re.fullmatch(r'/main/html/rd/p/\d+\.\d+\.html',u.path):return None
    t=normalize(row['title'])
    if not t:return None
    opening=opening_campaign_proof(t)
    if opening:return {'reason':'title_opening_campaign_v3','anchor':opening,'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    store_opening=routine_store_proof(t)
    if store_opening:return {'reason':'title_routine_store_v3','anchor':store_opening,'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    if not (MATERIAL.search(t) or TITLE_PROTECT.search(t) or EXTRA_PROTECT.search(t) or TITLE_VETO.search(t)):
        for reason,pattern in TITLE_PATTERNS:
            m=re.search(pattern,t,re.I)
            if m:return {'reason':reason,'anchor':m.group(),'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=additional_title_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_v5_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_v6_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_v7_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_v8_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_v9_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec29_1125_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec29_reviewed_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    return None


def title_triage(db,now):
    """Preserve RSS rows, existing body archives and adjudication; no paid call."""
    counts=Counter();origins=defaultdict(set);groups=defaultdict(list);blocked=set();body_groups=defaultdict(list)
    for v in db.values():
        if v.get('body_key'):body_groups[v['body_key']].append(v)
    for v in db.values():
        row=v.get('row',{})
        if row.get('feed')!=FEED:continue
        identity=row.get('url')
        groups[identity].append(v)
        if v.get('state') in ('classified','review','accepted') or any(v.get(x) for x in PROTECTED) or v.get('reason') in ('prtimes_machine_requeued_for_review','prtimes_title_requeued_for_review'):blocked.add(identity)
    for identity,group in groups.items():
        for v in group:
            prior=v.get('prtimes_title_machine')
            if v.get('state')!='excluded' or not isinstance(prior,dict) or not str(v.get('reason','')).startswith('prtimes_title_') or any(v.get(x) for x in PROTECTED):continue
            proof=title_proof(v['row'])
            if proof and all(prior.get(k)==value for k,value in proof.items()) and identity not in blocked:continue
            v.setdefault('prtimes_title_machine_history',[]).append(prior)
            v.pop('prtimes_title_machine',None);v.update(state='ready' if v.get('body_key') else 'waiting_body',reason='prtimes_title_requeued_for_review')
            blocked.add(identity);counts['requeued']+=1
        if identity in blocked:continue
        if any(any(peer.get('row',{}).get('feed')!=FEED or peer.get('row',{}).get('url')!=identity or any(peer.get(x) for x in PROTECTED) for peer in body_groups[v.get('body_key')]) for v in group if v.get('body_key')):continue
        # Every waiting edition for a URL must support the same routine reason.
        waiting=[v for v in group if v.get('state') in ('waiting_body','ready')]
        if not waiting:continue
        proofs=[title_proof(v['row']) for v in waiting]
        if not all(proofs) or len({p['reason'] for p in proofs})!=1:continue
        for v,proof in zip(waiting,proofs):
            prev=v['state']
            v.update(state='excluded',reason='prtimes_'+proof['reason'],prtimes_title_machine=proof|{'checked_at':now})
            counts[prev]+=1;counts[proof['reason']]+=1
            origins[prev].add(v.get('body_key') or identity)
    return {'title_excluded_this_run':counts['waiting_body']+counts['ready'],'title_body_wait_removed':counts['waiting_body'],'title_ai_wait_removed':counts['ready'],'title_ai_unique_removed':len(origins['ready']),'title_body_urls_removed':len(origins['waiting_body']),'title_requeued_this_run':counts['requeued'],'title_reasons_this_run':{k:v for k,v in counts.items() if k.startswith('title_')}}

def totals(db):
    rows=[v for v in db.values() if v.get('row',{}).get('feed')==FEED]
    counts=Counter(v.get('state') for v in rows)
    title_machine=Counter(v['prtimes_title_machine']['reason'] for v in rows if v.get('state')=='excluded' and isinstance(v.get('prtimes_title_machine'),dict) and v['prtimes_title_machine'].get('reason'))
    machine=Counter(v['prtimes_machine']['reason'] for v in rows if v.get('state')=='excluded' and isinstance(v.get('prtimes_machine'),dict) and v['prtimes_machine'].get('reason'))
    ready=[v for v in rows if v.get('state')=='ready']
    unique=len({v['body_key'] for v in ready if v.get('body_key')})+sum(not v.get('body_key') for v in ready)
    return {'waiting_ai_unique':unique,'waiting_ai_duplicate_rows':len(ready)-unique,'total':len(rows),'waiting_body':counts['waiting_body'],'waiting_ai':counts['ready'],'waiting_followup':counts['classified'],'review':counts['review'],'published':counts['accepted'],'machine_excluded_total':sum(machine.values()),'machine_reasons_total':dict(machine),'title_excluded_total':sum(title_machine.values()),'title_reasons_total':dict(title_machine),'other_excluded':counts['excluded']-sum(machine.values())-sum(title_machine.values())}

def group_rows_match(group,q):
    if not q or q.get('feed')!=FEED or not date_time(q.get('date')):return False
    return all(v['row'].get('url')==q.get('source_url') and normalize(v['row'].get('title'))==normalize(q.get('rss_title')) and date_time(v['row'].get('date')) for v in group)

def group_verified(group,q):
    # A raw RSS timestamp may be repeated. The archive's own timestamp must
    # still be represented in the group for an independent decision.
    return group_rows_match(group,q) and any(date_time(v['row'].get('date'))==date_time(q.get('date')) for v in group)

def eligible(group):
    return all(v.get('row',{}).get('feed')==FEED and v.get('state')=='ready' and v.get('reason')!='prtimes_machine_requeued_for_review' and not any(v.get(x) for x in PROTECTED) for v in group)

def coalesce_exact(groups,load_body,now):
    # Same URL AND exact publisher title, publisher, body text and source
    # provenance. Never merge different revisions, missing bodies, or prior
    # adjudications. Preserve original archive keys on each affected row.
    candidates=defaultdict(list)
    for key,group in groups.items():
        if not eligible(group):continue
        q=load_body(key)
        if not group_rows_match(group,q) or q.get('body_kind')!='publisher_article_body' or not isinstance(q.get('body'),str) or not q.get('publisher') or not q.get('rss_title') or len(q['body'])<250:continue
        u=urlsplit(q.get('source_url',''))
        if u.scheme!='https' or u.netloc not in ('prtimes.com','prtimes.jp') or not re.fullmatch(r'/main/html/rd/p/\d+\.\d+\.html',u.path):continue
        refs=q.get('source_refs') or [q['source_url']]
        if not isinstance(refs,list) or not all(isinstance(x,str) for x in refs):continue
        candidates[(q['source_url'],q['rss_title'],q['publisher'],q['body'],tuple(refs))].append((date_time(q['date']),key,group_verified(group,q)))
    moved,collapsed=0,0
    for identity, keys in candidates.items():
        if len(keys)<2:continue
        anchored=sorted((stamp,key) for stamp,key,has_anchor in keys if has_anchor)
        if not anchored:continue
        canonical=anchored[0][1]
        digest=hashlib.sha256(identity[3].encode()).hexdigest()
        # When a previously consolidated duplicate is emitted again, its
        # original timestamp row may already be attached to the canonical
        # group. Recover the lost timestamp anchor ONLY from an immutable
        # prior receipt on that exact original timestamp row, with both
        # stored bodies independently verified and exactly identical above.
        receipts=set()
        for _,anchor_key in anchored:
            for row in groups[anchor_key]:
                row_date=date_time(row['row'].get('date'))
                for receipt in row.get('prtimes_exact_body_aliases',[]):
                    if not isinstance(receipt,dict):continue
                    if receipt.get('canonical_body_key')==anchor_key and receipt.get('body_digest')==digest and receipt.get('verified_at'):
                        receipts.add((row_date,receipt.get('original_body_key')))
        mergeable=[key for stamp,key,has_anchor in keys if key!=canonical and (has_anchor or (stamp,key) in receipts)]
        for key in sorted(mergeable):
            for v in groups[key]:
                v.setdefault('prtimes_exact_body_aliases',[]).append({'original_body_key':key,'canonical_body_key':canonical,'body_digest':digest,'verified_at':now})
                v['body_key']=canonical;moved+=1
            groups[canonical].extend(groups.pop(key));collapsed+=1
    return moved,collapsed

def triage(db,load_body,now):
    before=totals(db);groups=defaultdict(list);results=Counter();requeued=0;proof_checked=0
    for v in db.values():
        if v.get('body_key'):groups[v['body_key']].append(v)
    moved,collapsed=coalesce_exact(groups,load_body,now)
    for key,group in groups.items():
        # Recheck immutable machine decisions; a changed rule may reopen an
        # article but must never overwrite a provider/manual decision.
        for v in group:
            prior=v.get('prtimes_machine')
            if v.get('state')!='excluded' or not isinstance(prior,dict) or not str(v.get('reason','')).startswith('prtimes_machine_') or any(v.get(x) for x in PROTECTED):continue
            q=load_body(key);proof=explain(q) if q else None
            valid=bool(proof and prior.get('body_key')==key and prior.get('body_digest')==hashlib.sha256(q['body'].encode()).hexdigest() and all(prior.get(x)==proof.get(x) for x in ('reason','type','anchors')))
            if valid:
                proof_checked+=1
                if prior.get('version')!=VERSION:v['prtimes_machine']=prior|{'version':VERSION,'rechecked_at':now}
                continue
            v.setdefault('prtimes_machine_history',[]).append(prior)
            if proof and q and prior.get('version')!=VERSION and prior.get('body_key')==key and prior.get('body_digest')==hashlib.sha256(q['body'].encode()).hexdigest():
                v['prtimes_machine']=proof|{'body_key':key,'body_digest':prior['body_digest'],'version':VERSION,'checked_at':now};v['reason']='prtimes_machine_'+proof['reason'];proof_checked+=1;continue
            v.pop('prtimes_machine',None);v.update(state='ready' if q else 'review',reason='prtimes_machine_requeued_for_review' if q else 'prtimes_machine_source_missing');requeued+=1
        if not eligible(group):continue
        q=load_body(key)
        if not group_verified(group,q):continue
        proof=explain(q)
        if not proof:continue
        for v in group:
            v['state']='excluded';v['reason']='prtimes_machine_'+proof['reason']
            v['prtimes_machine']=proof|{'body_key':key,'body_digest':hashlib.sha256(q['body'].encode()).hexdigest(),'version':VERSION,'checked_at':now}
            results[proof['reason']]+=1
    after=totals(db)
    return {'waiting_before':before['waiting_ai'],'waiting_unique_before':before['waiting_ai_unique'],'exact_body_alias_rows_this_run':moved,'exact_body_keys_coalesced_this_run':collapsed,'machine_excluded_this_run':sum(results.values()),'machine_reasons_this_run':dict(results),'machine_proofs_rechecked':proof_checked,'machine_requeued_this_run':requeued}|after

def general_body_order(db,ordered):
    # PR TIMES and other publishers share the current general request limit;
    # alternating prevents the dominant feed from consuming every slot.
    weather=[];general=[];pr=[]
    for k in ordered:
        feed=db[k].get('row',{}).get('feed')
        (pr if feed==FEED else weather if feed in ('jma_extra','jma_eqvol') else general).append(k)
    inter=[]
    for i in range(max(len(general),len(pr))):
        if i<len(general):inter.append(general[i])
        if i<len(pr):inter.append(pr[i])
    return weather+inter

def ai_order(db,keyfn):
    # Keep the established JMA share while giving both PR TIMES and the
    # remaining ordinary sources independent positions. All use ONE budget.
    items=sorted(db.items(),key=keyfn)
    weather=[];general=[];pr=[]
    for x in items:
        v=x[1]
        if v.get('state') not in ('ready','classified'):continue
        feed=v.get('row',{}).get('feed')
        (pr if feed==FEED else weather if feed in ('jma_extra','jma_eqvol') else general).append(x)
    other=[]
    for i in range(max(len(general),len(pr))):
        if i<len(general):other.append(general[i])
        if i<len(pr):other.append(pr[i])
    result=[]
    for i in range(max(len(weather),(len(other)+1)//2)):
        if i<len(weather):result.append(weather[i])
        result.extend(other[i*2:i*2+2])
    return result
