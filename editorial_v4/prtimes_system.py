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
    if public_certification_title(t):return None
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


ROUTINE_DEC29_1345_TITLES = frozenset(('1月26日(火) 仙台戦 ALL GUNMA UNIFORMの選手着用・来場者プレゼントが決定!', '200種類のパーツから自分だけのヘアアイテムを作ろう!Panasonic Beauty OMOTESANDO meets「atelier button」コラボレーションイベント開催', '2027/1/8(金)公開 ナショナル・シアター・ライブ『ゴールデン・ボーイ』公開を記念して、1/7(木)に前夜祭イベントの開催が決定しました!TOHOシネマズ 日比谷でトークイベント付上映です。', '2027年1月放送のTVアニメ『アルカナディア』から「ルミティア」がDesktop Mateに登場!本渡楓さんの録り下ろしボイスを収録し、1月8日リリース決定', '2027年のSNS運は?SNS一括投稿ツール「MultiPost」、年末年始限定の「開運おみくじ」を12月31日(木)より開催!', '2027年はドーナツをもっと楽しもう! 「ペコちゃんmilkyドーナツ」「ペコちゃんmilkyタイム」新春ドーナツおみくじなど新春企画実施/新春向けドーナツは2026年12月30日(水)発売', '2月13日(土)からのホストゲーム3連戦「サンゴリアス キャラバンシリーズ supported by京王観光」開催のお知らせ', 'ANREALAGE × MONSTER STRIKE TVアニメ「メラ×デス」ヒロイン「サーティーン」の衣装をANREALAGEがデザイン、作中のモッズコートを商品化!', 'AUGUST×DMM GAMES『あいりすミスティリア!』ゆく年くる年キャンペーン開催!!『あいミス編成くじ2027』も開催中!!', 'DMM GAMES「邪神戦記ルルイエ少女隊 -クトゥルフ神話TD-」破暁招来キャンペーン実施中!特別な衣装の破暁ヴァイスが期間限定で登場!', 'K-POPスター×デザイナーが夢のコラボ!新感覚サバイバル番組『ICON DROP(アイコンドロップ)』、いよいよ始動', 'TVアニメ『葬送のフリーレン』から大川ぶくぶ氏第2弾のオリジナルイラストが登場!イラストを使用したグッズがビックカメラ&アニメガ×ソフマップ一部店舗で先行販売開始!', '★イベント情報★1月7日(木)~ ゲームソフト「メダロット」シリーズのPOP UP STOREがTSUTAYA仙台駅前店にて開催決定!', '《TAION(タイオン) × Eddie Bauer(エディー・バウアー)》2027年元日発売・初売りコラボ第2弾', '「KONAMIメダルゲーム大感謝祭 ニューイヤードリーム」を開催!', '「うちの子」への想いを、毎日持ち歩けるカタチに。JOGGOが家族型ロボット「LOVOT」と初コラボ、LOVOTのシルエットを型押しした革小物2種を発売', '「サンリオキャラクターズ GiGOきらめきスノーギフトキャンペーン」開催のお知らせ', '「片側ずつ当てるのが面倒」なセルフケアに。頭皮から全身まで、2つのヘッドが同時に動く約280gの「ダブルヘッドリリースガン」12月28日発売【Ur.Salon】', '『Football Manager 27』アナウンサーの野村明弘さんがゲームの魅力を動画で解説!', '『ローゼンクロイツ』の志麻友紀が描く、個性豊かなBL作品2タイトルが2か月連続刊行! 第1弾『俺は壁になりたいんだ!』12月28日(月)発売', '『三國志 真戦』VTuber最強決定戦上位3名の特別インタビュー記事を公開!公開記念の公式Xキャンペーンも開催!', '『頭文字D』ファンが2026年いちばん買ったのは、光るハチロクのマウスだった。グッズ売れ筋TOP10、4商品がAE86', '【2027年1月新刊発売記念】『蔵人幸明 with WOOMA&イトノコ スペシャルイベント』を1月24日、阿佐ヶ谷ロフトAにて開催決定!(オンライン配信あり)', '【2027年GW・夏休み・お盆の愛犬旅行】三重県・伊勢志摩・鳥羽で愛犬と泊まれる2施設が2027年8月31日までの宿泊予約受付を開始!', '【Dior】リアーナを起用した2027年「レディ ディオール」キャンペーン第3弾が公開', '【FRONTIER】 PCの買い替えを応援!お使いのPCを5,000円以上で買取り保証する「PC買取りキャンペーン」を開催', '【NEWYORKER】Shinzone×NEWYORKER ― 2つのブランドの感性が出会う、特別なコラボレーションアイテムを公開', '【bb.q CHICKEN】HAPPY NEW YEAR 2027!年末年始は、みんなで囲む本格韓国チキン!人気チキンをたっぷり詰め込んだ「ニューイヤーチキンボックス」が今年も登場', '【e.m.MARIAGE】ブライダルフェア開催|オリジナルケースへのネーム刻印サービス', '【カンドゥー幕張・カンドゥー大日】「おねがいアイプリ キラキラおでかけキャンペーンin カンドゥー」開催決定!2027年2月1日(月)~4月30日(金)', '【ホテルラフォーレ修善寺】森トラストグループ新CMの舞台を巡り5つのミッションに挑戦!「森 虎雄(もり とらお)からの招待状 修善寺ミッション付プラン」が登場', '【ホテル・旅館向け】コットンを使用したやさしい肌触りのアイマスクを発売開始', '【名古屋栄三越】完全会員制パフェバー「Remake easy」が「Tea Picknic 2027」に出店!フランスの名店で修行した2人のパティシエによる限定コラボパフェが登場', '【横浜・馬車道46階】オランダの三つ星シェフ、ヤコブ・ヤン・ボエルマが来日!みなとみらいを一望する「SMAAK」にて、新メニューがスタート!', '【横濱帆布鞄】横浜の工房で職人が1点ずつ仕上げるトートバッグ「Boat Tote "M24A6"」が再入荷', '【沖縄ハーバービューホテル】知られざるフランスの美食に出逢う冬。郷土料理14種と世界ワインのフェア「À table! Voyage en France」', '【浜松マリオットホテル】冬を味わうみぞれ鍋御膳「雪見膳」と“体験型和スイーツ”「色彩団子 ~和(なごみ)~」の ご予約を受付中', '【発売前Amazon11部門1位】AIを企業の競争力に変える実践書『AX MODEL』12月25日発売', '【阪急うめだ本店】年末年始の慌ただしさから、心穏やかな新年の暮らしへ。毎日の暮らしに癒しを届ける4ブランドが集結!「心落ち着く穏やかな暮らしを、新しい年の始まりに。」を1月6日(水)より開催', '【阪急ベーカリー】ザクッ、もちっ、シャキッ!ひと口ごとに広がるおいしさ。阪急ベーカリー「食感を楽しむパンフェア」を開催!', 'あの時の景色を、もっと鮮やかに。対話カード『JOBTRIPカード』を発売、公式ECサイトで先行予約スタート', 'お守りを立てて、手を合わせる。いつもの棚が、わが家の神棚に。やさしいかみさま「おまもりの神棚」を発売', 'きらめくストーンと繊細な透かしで彩る、心満ちるジュエリー EAU DOUCE4°C、新コレクションを発売', 'アニメ『ジョジョの奇妙な冒険 スターダストクルセイダース』との genten コラボレーション!空条承太郎やイギーたちを仕立てた本革アイテム全5種を公開!', 'ゴルフスクール発、国産軟鉄鍛造ウェッジ「S.FORGED」発売。10項目を選べて1本33,000円', 'ナノ・ユニバースから、リカバリーウェアが新発売!', 'ボードカルチャーをバックボーンに持つアウトドアブランド《POLER(ポーラー)》より、老舗スノーギアブランド《AFDICEGEAR(エーエフディーアイスギア)》コラボ第3弾のメディア向け貸し出しを開始', 'ムーミン×東京ラスクのコラボレーション!2027年1月15日より発売!!', 'メゾ ピアノから、京都・嵐山の「車折神社」にてご祈祷していただいたお守りがバージョンアップして登場!「御朱印帳」をはじめとした、新たなアイテムも仲間入り。2027年1月1日(金)より発売!', '中世封建風サンドボックスシミュレーション『歴史の終わり』、Steam版正式リリースおよびPlayStation(R)5/Xbox Series X|S版の発売日が2027年1月11日に決定', '五代目風影・我愛羅の誕生日をお祝いする、期間限定のバースデーステイ「NARUTO-ナルト-」シリーズコラボルーム限定我愛羅バースデーコラボドリンク1月19日より提供', '剥がせるネイル!ファッションのように指先も自由に着替える「oui nails ピールオフマニキュア」がジェイアール京都伊勢丹に再登場。年末年始POP UPを12月26日から開催', '北海道のご当地グルメからスイーツまで。ホテルアソシア静岡で楽しむ冬の「北海道フェア」1月4日より開催!', '吹奏楽コンクールに青春をかけた高校生たちの実話『吹部ノート - 仲間と最高の舞台へ -』発売', '国内外のテック企業89社の「儲けのしくみ」を図解。『デジタルテック・ビジネスモデル図鑑』が12月25日に発売', '国内外のテック企業約90社の「儲けのしくみ」を図解。『デジタルテック・ビジネスモデル図鑑』が12月25日に発売', '地域再生を経営学で解く30年の成果『イノベーティブな地域マネジメント』予約受付中、1月15日発売 東京都檜原村など8地域を分析', '大曲の花火「春の章」の夜は、静謐な森の中に佇む宿で。往復送迎・朝食付きプランを12月26日(土)発売', '日常を、中判ならではの立体感で。中一光学「SPEEDMASTER 45mm F1.4」発売', '昨年好評につき完売した「福猫守」が今年も登場!2027年の干支「未(ひつじ)」とふれあえる年末年始特別イベントを開催', '未年の新春に、羊の墨絵をまとった羊羹を。茶寮「九九九」×西元祐貴氏、豊川稲荷限定「新春の三品」を12月28日(月)に発売', '松下洸平、クリスマスイブに“ひと足早いお正月” J-WAVE『DK SELECT WEEKEND LIVING』公開収録を開催!2027年1月1日&8日、2週にわたりオンエア', '漫画レーベル「HACHA」のPodcast「新人マンガ家のための作業用ラジオ」、年末年始はHACHA編集部『マリはカノジョになりたそうにモンスターを見ている』担当の西山 玲央奈が登場', '熱燗DJつけたろう×おふろcafe コラボ企画「おふろsakeナイト」、1月は15日~16日で実施。秋田県「稲とアガベ」からのゲストも参加を予定しています', '累計購読者数20万人超えの大人気シリーズ待望の最新刊「フォーキャスト2027」12/30(水)より予約販売開始!', '舞台と客席の境界を超える、渋谷発の体感型ライブエンタテインメント The Junk Puppets Musical 『MOMO & STRANGE FRIENDS』 2027年3月開幕!!', '舞台と客席の境界を超える、渋谷発の体感型ライブエンタテインメントThe Junk Puppets Musical 『MOMO & STRANGE FRIENDS』 2027年3月開幕!!'))
def routine_dec29_1345_proof(t):
    if any(rx.search(t) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    if t in ROUTINE_DEC29_1345_TITLES:return "title_routine_dec29_1345",t
    return None

ROUTINE_DEC29_1445_TITLES = frozenset(('100億円投資家テスタ氏とタレントJOY氏が特別対談、AI時代の投資と人生の選択肢。「お金の教養フェスティバル2027」1月17日開催', '1月の誕生石はガーネット。宝石言葉:真実・友情・勝利・忠実生まれた月には、贈る理由がある。JAM HOME MADEの1月の誕生石(ガーネット)', '2026-2027シーズン 登録解除選手(2026年12月25日付)', '2026年「今年の漢字コンテスト」第1位は「挑」! 515件の投稿から見えた、みんなの一年を紹介!', '360Channel、アクスタ撮影アプリ「アクコレ」で、クリエイターパートナー募集受付開始', '3Dプリンター「Bambu Lab A1」、第7回「蔦屋家電+ 大賞」に入賞', '7日間の旅の最後に“最低夫婦”が出した答えとは?旅の結末に野々村友紀子が涙...フラメンコダンサーの夫を持つ15歳年下妻は“7枚目の離婚届”を手に夫のもとへ|『この最低な夫婦の終わり』最終話', '=LOVE テレビ朝日系「ミュージックステーション SUPER LIVE 2026」に生出演し、『劇薬中毒』と最新曲『恋、はじめました。』をスペシャルメドレーで生歌唱!!', 'Anfini、Year-End Party 2026をパラッツォドゥカーレ麻布にて開催', 'Ayumu Imazuが初ナビゲートに挑戦 世界で活躍する人の「ゼロ・ストーリー」を紐解き 今と未来についてゲストと語り合うスペシャル企画 ゲストはプロボクサーの中谷潤人', 'BSテレ東「全力YELL!ボートレーススピリッツ」1月前半放送内容のお知らせ', 'CLOViZ、東大発の麻雀上達アプリ「麻雀キューズ」正式版をリリース', 'CLUB REBASE、2027年シーズンにむけ積極補強', 'CLUB REBASE、投手力強化にむけ積極補強', 'DHCから、サプリメント「燃焼習慣ダイエット」が新登場!', 'DeepCool社製、TDP 540Wに対応したワークステーション/サーバー向けタワー型CPUクーラー「StationX 622」を発表', 'ENEOSホールディングスは「京王 Jr.ウインターカップ2026-27」に協賛します!', 'JBLのカーオーディオ製品が日本市場に再登場スピーカー、DSPアンプ、サブウーファーの3モデルを新たに展開', 'JBLカーオーディオ製品3アイテムをオートバックスで限定販売', 'PHILIPS アンビライトTV MLED831のクラウドファンディングプロジェクト期間延長のお知らせ', 'QETIC × Ryo Ogataプロデュースによる、映像シリーズ『Signal』第5弾公開。ゲストは俳優・ダンサー・ダブルダッチプレイヤーの映梨那が登場!', 'RACZ FRIDAY SHOWTIMEがLuckyFMの1-3月期タイムテーブルをジャック!?', 'SBCメディカルグループ、「SBC Dream Tennis Tour 2026 Tour Final Round」に特別協賛', 'VTuberとのコラボレーションで広がる新しい推し活。空中ディスプレイ「浮空ライブステージHome」が累計販売100台を突破', 'VTuberグループ「にじさんじ」と新年をお祝い!「アベマでにじさんじ!新春SP 2027」元日の1月1日(金)に開催決定!重大発表も!VTuber9名が集結する新春特番を90分間独占無料生放送', 'VTuber事務所ハコネクト所属「翠森アトリ」3D化クラファン、開始2分で目標達成し、1時間で1,200万円・達成率480%突破!', 'YouTubeクリエイターの発信をニュース記事で届ける「livedoor ECHOES」、初の「ライブドアエコーズ大賞2026」を開催', 'YouTube生配信参加選手決定 イオン相模原SC「国分グループ本社 Presents エンジョイ卓球体験会」', 'YouTube登録者10万人・著書3冊の元理科教員が開発!「さわにい理科アプリ」を無料・広告なしで公開', 'millsage LIVE 001「極夜」開催報告', '“会えるVTuber”「マリナ・リリカ」が新メンバーを募集。オリジナルキャラクターで3Dデビュー', '「KAI Hat & Head-piece Competition」5周年を記念して、2大Talk Sessionを開催「ファッションの未来」と「ものづくり」について語る', '「STU48Christmas Live 2026」42名が集結し特別なステージ4期研究生・島田紗香&曽我部あこの正規生昇格を発表!', '「おでかけTリーグ エンジョイ!ご当地P4match卓球大会」(京都府・イオンモール久御山)参加者募集', '「ぴよりん」が東京におでかけ!京王百貨店新宿店にて『ぴよりんおでかけセット』を3日間限定で販売!', '「みんなのガレット博覧会~2027神戸ガレット・デ・ロワ~」', '「サニックスワールドラグビーユース交流大会2027予選会」開催', '「新春ふたごのお年玉」4つのお年玉をお届けします。大阪焼肉・ホルモン ふたご、1月2日・3日にF-POINT(アプリ)会員の皆さまへクーポンを配布。お年玉を使い切ると、Dysonが当たるチャンスも!', '「第19回MOE絵本屋さん大賞2026」第8位入賞! くらはしれい『きょうは なにきる?』', '「鏡音リン・レン 19th Anniversary」にあわせて『鏡音リン』『鏡音レン』が歌う18作品を紹介!', '『FINAL FANTASY 40th Anniversary Cafe』の開催が決定!', '『Gibson Crossover Live』第3弾が2027年2月26日(金)東京・恵比寿 LIQUIDROOMで開催!', '『KING OF PRISM』より、ぬいパル第2弾が登場!', '『かが屋の鶴の間 ウメェ~!広島探訪in東京~ラム・ソーヤの大冒険~』', '『妻の家出』で話題のかねもと最新作!『日も日も~育つ日も実る日も~』が12月26日(土)より新連載スタート', '『養老先生が人生考えます! Ep77.どんな絵画がお好きですか?』Audibleにて、配信開始!', '【12月29日(火)午後4時放送】「僕、農家になります。~野菜と育んだ405日~」放送決定', '【12月30日まで】横浜GRITS クラブ主催初の特別ユニフォームオークションを開催中!', '【2027年の初詣・パワースポット】AIに聞いたおすすめ神社・穴場はどこ?1,200回答からご利益別ランキングまで独自調査', '【20年間のメイク調査から考える眉デザイン】TWC ART MAKE STUDIO、自眉・骨格を生かした自然な眉アートメイクの症例解説企画を開始', '【2月6日】京都市内でフェムテック展示会を開催。さまざまなフェムテック・フェムケア製品を展示します。', '【Honeys(ハニーズ)】「CEREMONY COLLECTION 2027」を12月25日公開。“式典の日だけで終わらせない”日常へ着回せる新作セレモニースタイルを提案', '【ウイスキーイベント】Water Dragon × 吉田電材 ― 新進気鋭のグレーン蒸留所、8種飲み比べ ―', '【セント レジス ホテル 大阪】苺の甘い誘惑、ルージュのときめき。「セントレジスアフタヌーンティー ストロベリー・イン・ルージュ」', '【ハンドボール】第35回U-15ジュニアセレクトカップ大会 男子・沖縄、女子・熊本が優勝', '【バンビシャス奈良】舘山洸騎選手(特別指定選手)加入のお知らせ', '【ベンスクリニック横浜院】12月23日に第3弾の施術メニューを公開、年末年始の診療についてもご案内', '【ラグビー】コベルコ神戸スティーラーズ NTTリーグワン2026-27 コベルコ神戸スティーラーズ チームCM放映のお知らせ', '【会社法務A2Z】企業法務に関わる11分野の2027年の展望を第一線の専門家が解説した2027年1月号を発刊', '【坂角】いか&たこコロッケ祭りを開催!', '【女性1,822人調査】小顔整形を受けるとしたら、約4割が「予約まで3ヶ月以上悩む」 悩む理由の1位は費用(69.1%)、早く決断できる条件の1位は「費用が明確で予算内」(73.5%)', '【学生限定12名・参加無料】はんだづけから脆弱性分析まで一気通貫で学べる「Firmware Analysis Workshop for Students」を開催', '【新春 超大放出】NirvanaもOLD Chrome Heartsも1円スタート。日本最大級のヴィンテージTシャツ専門店が元日オークション', '【横浜市岩間市民プラザ】ブルージー・ペッパーズ レクチャーコンサート岩間 ダンス音楽とジャズ', '【群馬クレインサンダーズ:試合結果】12/25(金) vs レバンガ北海道 りそなグループ B.LEAGUE 2026-27 B.LEAGUE PREMIER リーグ戦', '【長者の森】昨年好評の「キャンプ場の初売」を2027年も実施!全キャンププランの施設利用料が1,000円均一', '【開催レポート】箱根つたや旅館、7周年イベントで “持ち帰れる日本文化”を提供', 'おやつの時間を、食生活を見直すきっかけに。「Dear me たんぱくキューブ(R)」が、阪急うめだ本店「まち健EXPO 2027」に出展', 'お餅、正月太りのたびに真っ先に疑われる説 ~サトウ食品の管理栄養士が教える、お餅の特徴とおすすめもちレシピ6選~', 'かぜなどの発熱で消耗した時の栄養補給に!6種類の生薬を配合したノンカフェインの栄養ドリンク『ハイトスDX』新発売!!', 'しつこいカイガラムシを退治し、再発も予防家庭園芸初の先進成分配合「ベニカK顆粒水和剤」新発売', 'まだ 39 周年なのに...ハンターマウンテン塩原が 12 かゲッツ(1年)先走る?! 「 40 周年フライング(ゲッツ!)スタート!」開幕', 'コトブキヤの人気プラモデルシリーズ『アルカナディア』初のスマホアプリ『アルカナディア - Gleam Gatherers -(AGG)』2027年1月6日より配信開始!事前登録者数は10万人を突破!', 'コナステ版『麻雀ファイトガール』が制作決定!', 'サウンドプロデューサーYU-JINが手掛ける、次世代アイドル「STELLA STELLA」デビュー決定!', 'スタジオAQUA新宿店、冬から春に選ばれているロケーションをご案内する撮影相談会を実施!甘泉園公園や東京駅など人気4スポット', 'スタンプ1個からリフト券が当たる!新潟県内24スキー場を巡る「新潟スキー場スタンプラリー」12月24日スタート', 'スターツコーポレートサービスが全面プロデュース、特集「サラリーマンっておもしろい Vol.4」12月20日より限定配布!', 'タオル研究所が、楽天のネットスーパー「楽天マート」で販売開始!', 'ツーリストホテル『ホテルリソルトリニティ京都』バレーボール選手・高橋塁さんが「1日サービスコーディネーター」に就任!宿泊者限定の特別イベントを2027年2月8 日(月)に開催', 'ピックルボールコンセプトのファッションブランド"thirty four, thirty six"(サーティーフォー, サーティーシックス) が始動!', 'ボーカロイド音楽専門レーベル「KARENT」の特集ページ「鏡音リン・レン 19th Anniversary」12/25公開!', 'ポストクラシカルの新たな可能性を切り拓く。アーティストSara Mia、NEXTVIEW Labelsより新作EP『blue and me』をリリース', 'ユーキャン公式LINEへの友だち登録と条件達成で、その場で「QUOカードPay」1,000円分が当たる!', '九州の甘口か、関東の生姜醤油か。大分の郷土料理「りゅうきゅう」に食べ比べ商品が12月から新登場!', '今年1年を占う「SUZU 2026」、5日間で診断80万回を突破。アプリはApp Storeカテゴリ2位に', '全国1200の教会を訪ね、8年間毎日インスタ投稿!クリスチャンではないのに「教会建築ラバー」な著者による『街角の教会を歩く』', '全国8都市で10万人以上を動員した「クリエイターズ・ファイル胸やけ大博覧会」が新潟限定で大復活!', '出発日限定!『いちご王国Berry Lucky トレインで行く「いちご王国・栃木の日」記念ツアー』を発売開始!', '勉強が苦手な子に、小さな「デキた!」を。小学生向けAI学習アプリ「はてニャンとデキたよ!」を12月27日(日)10時~無料公開', '合同会社Ethilia、新アパレルブランド【EGAKU:】を立ち上げ。公式ECサイトにて販売開始', '名古屋の人気サウナ「KIWAMI SAUNA」本店・大須店にて、年末年始9日間限定で『BISARA』を導入', '実機を追求するSWSが、映画『ゴジラ-0.0』の世界へ!「Godzilla Minus Zero ダグラス AD-4 スカイレイダー」12月25日より予約開始', '宮田愛萌プロデュースの新アイドルプロジェクト始動!', '家族の秘密で別れの危機、人気シェフ・ヒスの正体とは―追い詰められたユイル(パク・スヨン/Red Velvet・ジョイ)とムイ(キム・ヒョンジン)が迎える恋の結末は?|唯一無二のロマンス 最終話', '小学生になってもママべったりな子の「言葉の力」が伸びる『友達の輪に入れない子が自分から「入れて!」と言えるようになる本』 小冊子無料配布開始', '川口ゆりな × オム・テミン(Hi-Fi Un!corn)W主演!『ワン!この愛を歌おうよ』2027年1月1日(金)18時配信スタート!', '年末年始、約3割が「会社を辞めたい」と回答!退職希望者の52.3%が仕事始めに行きたくない【2,941人調査】', '庄野潤三・網野菊・小泉譲の稀少作品3篇を「漱アーカイブ」で公開', '心ゆくまで冬の富士山の魅力を満喫できるプラン満載!      JR東海『もれなく富士山キャンペーン』から富士山をモチーフにした特別デザインの御朱印めぐりなど、おすすめプランをご紹介', '新しい年も、ロゴスと外遊び!おすすめアイテムがお得な月はじめの7日間!「THE LOGOS WEEK」1月1日(金)より開催!', '日々のコピペにかかる手間を減らす、Mac向けクリップボード管理アプリ「Paco」を公開', '日本のポストクラシカルを世界へ。NEXTVIEW Labelsより、レーベルの新たな展開を象徴する3作品を同時リリース', '星空は、時間の風景。星の光が旅した時間を体感する、新感覚の星空アプリ「STAR TIME ほしのじかん」が誕生。記念価格300円!', '最難関中学受験専門「スペックTOMAS」、小1~小3向け無料イベント「中学入試ガイダンス『気候に合わせてデザインしよう!』」を1月16日(土)自由が丘で開催', '期間限定アーカイブ配信「世界の建築家・藤本壮介氏と語る『建築の想い』と『ひらく未来』」', '毎日の食卓をもっと美味しく、もっと便利に レシピコンテンツ『冷凍しても美味しいいつものごはん。』を公開', '羊の角とニットの編み目を、シルバーの造形に4°C HOMME+「2027 New Year Collection」', '謎解き・イマーシブ・マダミスなど急成長する体験型エンタメの年間アワード「THE CAST AWARD 2026」一般投票を開始!順位をつけず“6つの感情”で選ぶ初開催の感謝祭'))
def routine_dec29_1445_proof(t):
    if any(rx.search(t) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    if t in ROUTINE_DEC29_1445_TITLES:return 'title_routine_dec29_1445',t
    return None


# Independently reviewed narrow routine titles.
ROUTINE_DEC29_1645_TITLES = frozenset(('2027年1月10日(日)「横浜GRITS」ホームゲームにて『横濱ハーバーDAY』を開催~オリジナルカード付き「横浜GRITSハーバー」新パッケージ発売やハーバーくんも登場!~', '2027年はもっと身近に、もっとお得に不二家のスイーツを。不二家洋菓子店でお得な新企画がスタート', '80ブランド以上が大集結!「小田急スイーツジャーニー クッキーワンダーランド」を1月6日(水)から開催', 'DMM GAMES最新作『リリコレ』の限定ノベルティを配布!コミックマーケット109開催に合わせ、国際展示場駅付近にて実施!', 'TVアニメ『#ゾンビさがしてます』 オンラインくじが販売開始!', 'TVアニメ『DARK MACHINE THE ANIMATION』 オンラインくじが販売開始!', 'VEIMIA、冬の着ぶくれを抑えてすっきり着こなす「あったかインナー」2タイプを発売!カップ付き裏起毛タイプと薄手の吸湿発熱タイプが登場', '[2027]山形市&鶴岡市で"どんがら汁"販売!庄内の冬の味覚 寒鱈汁・あんこう鍋を味わう鍋まつりが1月10日(日)から開催。12月より公式通販でも販売開始【庄内観光物産館】', '\\配信開始!!/「冬はのんびりおうちで配信観劇」【カンフェティストリーミングシアター】', 'f(x)のLUNA(ルナ)、日本でクリスマスファンコンサートを開催!温かな歌声と弾ける笑顔でファンに届けた特別なクリスマス', '《新春特別セミナー》2027年、不動産投資はまだ間に合う!金利上昇時代の不動産投資成功術【1月5日~1月12日 期間限定配信】', '「FOUND NATION」が2026年の世界的クルーバトルで2度の優勝と1度の準優勝を達成!', '「今日はちょっと、自分のためにいいものを。」転転麻辣湯監修の「麻辣湯のもと」を発売', '『ライン・オブ・ファイア』U-NEXT独占配信開始!FBI、連邦保安官局、シークレットサービス...全員が法執行機関に勤める“捜査官一家”が凶悪事件に立ち向かう新感覚サスペンス', '【2027年の幕開けを彩る新春特別企画】横浜天然温泉SPA EASで特別アウフグース開催!回数券増量・ポイント3倍も', '【2027年元日限定】塩竈の風物詩「一ノ蔵 新春初蔵出し」を今年も開催!日展顧問・藤森兼明氏原画の干支ラベル酒&干支枡セットや、麹仕立ての温かいノンアルコールあま酒を販売', '【2027年元旦】佐久スキーガーデン「パラダ」新春吉例!早朝「ご来光リフト」運行&平尾山山頂から初日の出を望む特別イベントを開催', '【207cmのエース、高校最後の全国で22得点20リバウンド】陽吉グループがスポンサーを務める柳ヶ浦高校、ウインターカップ2026は2回戦で優勝候補・開志国際に78-108 ― 全国32強で終戦', '【GIVENCHY】2027年春夏コレクションより新作「VOYOU MINI BUCKET」を発表', '【Yahoo!ほけん】年末年始のスタンププレゼント! 人気キャラクター「らぶいーず」とコラボした全16種類のLINEスタンプを無料配布', '【“現場主動”アイデア企画】今年は豪華にリニューアル!ノジマ見附店大抽選会開催!', '【てんちむプロデュース・QQz】楽なのに、しっかりホールド。コットン素材を使用した新作ランジェリー「ぴたごこちブラ」が登場!', '【オークラアクトシティホテル浜松】『ニューイヤー特別企画 スイーツブッフェ』を2027年1月10日より開催', '【ルイ・ヴィトン】新春に華やぎを添えるスプリングカラーのウィメンズウォレットとカードケースが登場', '【熊本・アネシス】4月の新生活に間に合う!家具・照明付きの建売住宅7棟を公開『2027新春・建売住宅見学会』を1/9より開催', '【第170弾】"山崎18年”が再登場。ウイスキーくじ最新弾が12月28日より販売開始', '【結果報告】『平野杯 第37回全日本セパタクロー選手権大会』閉幕。男子は阪神酒販、女子は東京ヴェルディが優勝。', 'あなたのSNSアカウントが対戦カードに。『ブンシンバトル』Steam版を配信開始', 'いつメンの推し活が地図に飛んでくる!友だち同士で楽しむ推し活共有SNS「Aster」新バージョンをリリース', 'お札の後ろに、神様のおうち。机に置ける手のひらサイズの神棚、やさしいかみさま「かみさまスタンド」を発売', 'カワサキの新世代の2ストローク・クロスカントリーレーサー「KX327X」発売予定日決定!│2027年2月13日(土)に発売', 'クラブハリエ「ディズニーデザインコレクション」に新作', 'コイン配布の新連載記念キャンペーンも実施!終わる世界の吊り橋ラブ!「アポカリプスに残光の恋を。」12/29~「マンガPark」で連載開始!', 'セブン‐イレブンがTBS系『ジョブチューン』の「コンビニスイーツ 3社ジャッジ」に登場!「イタリア栗使用濃厚くちどけモンブラン」などイチ押しの4品がエントリー', '作曲家・和田貴史が現場の経験から開発。Mac用オーディオプレイヤー「WADDY Master Audio Player」をMac App Storeで発売', '優勝賞金、3,000万円。人生逆転オーディション番組 DREAM麻雀 ~夢をツモれ!卓上の下剋上~ 今までにない麻雀番組が始動', '元日から、おもしろすぎるぞスタジアムシティ!長崎スタジアムシティ「新春祭」開催決定!', '元日より「2027 宅麺新春お年玉企画 ~旨い門には福来たる~」を開催!', '初詣に、氷川の福を贈る。武蔵一宮氷川神社「氷川茶庭」、2027年元日より新春特別販売を開催', '地元・西宮郷の銘酒を源泉に注ぐ!天然温泉「湯の華廊」で新春恒例『日本酒朝風呂』を1月2日・3日に開催', '宇宙人レモになって遊ぶテーブルゲームアプリ『Project:LEMO』12月28日配信開始 大富豪・麻雀・花札・チェスをオンライン対戦', '抹茶の次は「玉露」。冬こそ訪れたい茶の産地・八女で味わう、老舗茶屋の新作「玉露テリーヌ」が登場', '新宿のアクアリウムで楽しむ雪景色アフタヌーンティー!新作のふわふわ雲のチーズケーキでご褒美気分のひとときを。', '新春を彩る3つの特別コースのご案内', '東京大賞典を4連覇したオメガパフューム。UA日本記録が「東京大賞典の1頭の馬による優勝回数の多さ日本一」に登録', '福を枡いっぱいに。純金300粒を詰めた「枡入り豆金」を新春限定販売', '車種専用ハイパフォーマンスブレーキホースキット【SWAGE-LINE PRO】、HONDA CB400SF E-Clutch 26年モデル用発売開始!', '都城島津邸が正月飾りで新春の装い!'))
def routine_dec29_1645_proof(t):
    if any(rx.search(t) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    if t in ROUTINE_DEC29_1645_TITLES:return 'title_routine_dec29_1645',t
    return None


# Independently reviewed exact routine titles.
ROUTINE_DEC29_1720_TITLES = frozenset(('#21 ケビン・ジョーンズ選手 退団のご報告', "'ラップスタア'で話題の$ILVA & 16の2人がWネームでNEW ALBUM 'CHANGE' をリリース!! ALBUMから'STAR'のMusic Videoが公開!!", '10周年を迎えたABEMAが贈る、年末特別企画!『面白いは、止まらない。』をABEMAにて公開!アレン様の“今年の漢字”は「金」!『今日好き』はるとは彼女・ねねの名前から「音」', '12/27(日)~1/3(日)はテレ東&BSテレ東で2027年に備える経済番組を連日放送!', '12/31 【年忘れアウフグースイベント】年末の特別な熱波体験「RYUKYU AUFGUSS SESSION」開催|沖縄 ラグナガーデンホテル', '18世紀パリの寝室の装飾を、手織りカシミヤのショールに', '1月16日(土)埼玉パナソニックワイルドナイツ戦のイベント追加情報を公開!推しゴリ選手権最終投票ブースや新名物の「おみやげバナナ」も登場!', '1月23日ガーデンテラス東山で「サックス侍 饗宴 2027」開催!幻想的なサックスの生演奏と特別ディナーを楽しむ一夜', '2.5次元俳優密着ドキュメンタリー「DOCUMENTARY OF ZERO RISE」#10を公開!ボイスドラマ収録の裏側に迫る!', '2000年代のレジェンド女優らが登場!49歳現在の姿に有吉驚き!真空ジェシカ・ガク、まさかの仕打ちに「M-1控えてるんですよ」美女との超密着ストレッチにラブレターズ・溜口「指輪だけ外していいですか?」', '200人に聞いた!物やゴミがたまった部屋、86.5%が片付けだけでなく清掃も希望(ゴミ屋敷お片付け清掃専門クリーンヘルパー調べ)', '2027年1月1日(金)夜は「2027年の展望」と「世界で勝つ極意」を放送!', '2027年1月8日(金)お披露目会!『巨峰ワイナリー×湯元小林 ペアリングプラン』', '3D着せ替えゲーム『シャイニングニキ』MRセットコーデ「荊棘の心に捧ぐ」が登場するイベント「籠の中の歌」は2027年1月1日(金)まで!5周年を迎えた2026年をセットコーデとともに振り返る', '9種の海鮮と旬の具材をぎゅっと閉じ込めた、ご褒美仕立ての「特上海鮮恵方巻」12月29日(火)より予約受付開始', '<ミガキファーム>完熟ミガキイチゴがぎっしり!2027年1月2日(土)よりいちご狩り農園「MIGAKI FARM(ミガキファーム)」に2種類の名物パフェが登場', 'ALPHA DRIVE ONEが最高の“ケミ”を探すリアリティーショーに挑戦!サンウォンを巡って“三角関係”!?リオ&サンヒョン「僕はサンウォンさんだけ」/アルノがアンシンとの練習生時代の思い出披露', 'Amii animaly 「お気に入りのジュエリーに大好きなあの子を」', 'BL好きは年間いくら使う? 趣味全般に約30万円、うちBLに約10万円【ちるちる会員調査】', 'BOW WOW WOW、1980年。ひとつのバンドの誕生をめぐる広告と芸術。ジェイミー・リードのアートワークを通して、そのクリエイションを紐解く企画展「C30 EXHIBITION」を開催。', 'COCK ROACHが結成30周年を記念して25年ぶりに地球大会を開催!', 'CUTIE STREET、1月18日に韓国デビュー決定', 'ColorSingの人気配信者 あいぽ。の楽曲「夏恋~KAREN~」がTBS系列『ひるおび』1月エンディングテーマに決定!', 'DCM DIY place 1月のワークショップ開催、新年は新しいことを始めるのにぴったり', 'DJI、プレミアムなスマートクリーニング体験を実現するROMO P2を発表', 'DetonatioN FocusMe 第五人格部門「第五人格 IJL Passions for V ・ 2026 Fall」にてアワード4冠を獲得', 'EWINより、タッチパッドをテンキーに切り替えられる三つ折り式ワイヤレスキーボード「Notestyle」が登場', 'FDA 機内誌「DREAM3776 ”2027年冬号”」の発行について', 'Gakkenほいくえんで、0歳から楽しめる「親子で楽しむミニコンサート」を開催', 'KOBEカウントダウンフェス2026‐2027  大晦日はDJ NIGHTで踊ろう!EDMからK-POPまで、5ジャンルの音楽で迎える2027年', 'Letter POP UP SHOPの同時通販スタート!', 'MIXI、1月25日(月)に千葉ジェッツの冠試合「千葉ジェッツvs 川崎ブレイブサンダース presented by MIXI」を実施', 'MUSASHI JAPAN、欧米豪の包丁ブランド認知度調査で1位を獲得', 'ORICO、1.5V安定出力の単三リチウム充電池セットを発表--乾電池同等の安定電圧・スマートIC多重保護・約2.5時間急速充電・約1500回繰り返し使用・2300mWh高容量で日常機器をサポート', 'ORJ RACING、アウディRS3 LMSでアイドラーズ「冬の4時間耐久」を完走。総合26位から16位に浮上し、E5クラス5位を獲得', 'PES(RIP SLYME)3度目のメジャーデビュー!ニューシングルを来春フォーライフミュージックからリリース!併せて来年の春ツアー発表!ニュービジュアルも公開!', 'Pen&Sports(ペンスポ)「2026年に読まれた記事」トップ10を発表', 'Pimax、「Pimax日本公式アフィリエイトプログラム」のパートナー募集を開始!個人サイト不要&X・YouTube・ブログ運営者向け', 'PlayStation(R)5/PlayStation(R)4『機動戦士ガンダム バトルオペレーション2』「ハッピーニューイヤー2027」開催決定!新機体「∀ガンダム」と「ターンX」が2機体同時参戦!!', 'ReoNa、初のベストアルバム『ハロー、アンハッピー』の全収録内容を公開', 'S.F.C BLACK COLLECTION for URBS', 'SALEアイテムを使ってスタイリング!今すぐ着られて春まで大活躍!コスパ◎コーデ【オシャレウォーカー】', 'Treasure AI CEO太田がブログ連載「Voice of Founders」を開始', 'U-NEXT BOXING 大晦日編「IBF世界バンタム級2位決定戦」に出場する井岡一翔選手に協賛します', 'VTuber「はるほた」と舟橋村がコラボ!入浴券つきデジタル湯札「推し湯札」をTOKKENで販売', 'YOSHIKIの名曲「Forever Love」でGPファイナル女王・島田麻央が氷上を舞う!', '[12/27(日)~12/31(木)]【最後の5日間】をファッションプラザ[パシオス]にて開催!', 'b-modelsの美容機器・商材を導入したサロン、都道府県別の1位は東京都。2026年の導入先を地域別に公開', 'monotone miffy collection by RODE SKO', '~ソラリア西鉄ホテル福岡最上階の眺望と楽しむ~旬のいちごを贅沢に味わう「いちごのプレミアムビュッフェ2027」開催!', '~購入前に気になる水流や肌あたりをチェック!~ 試して、納得できる「ミラブル&ミラブル アクアブラスト」体験販売会1月9日(土)より東京・大阪の2会場で開催', '“勉強させない塾”ファイがプロタップダンサー・清水夏生氏とコラボ!親子で「原理原則」と「非言語コミュニケーション」を体感する『リアルで雑談の会』を開催', '★イベント情報★今年も、日本のどこかで“誰かの叫び”が残響する...『伊藤潤二 POP UP STORE “残叫”』1月16日(土)よりMAGNET by SHIBUYA 109で狂おしいほどに開催決定!', '〈ICHIBIKO〉いちごと一緒に、福をお届け。', '「AI分身の作り方」講演に161名がお申込み。Uravation代表・佐藤傑がSBイノベンチャー「イノベンチャーラボ」で、新刊『AI分身仕事術』をもとに90分のオンライン講演', '「NPBジュニアトーナメント KONAMI CUP 2026」プロスピ賞は阪神タイガースJr.が受賞', '「ZETA DIVISION」所属SHAKA・鈴木ノリアキ・ta1yoがガレージづくりに挑む新動画企画『ZETA GARAGE』、2027年1月1日(金)始動', '「めちゃくちゃ美味しい」で年を越そう!豊橋魚市場のヤマツ水産卸「歳末お客様感謝デー」12月31日まで開催中 マグロもカニも飛騨牛も、すべて市場価格で大放出', '「アジアにおける男性の外見マネジメント新市場の調査・研究」結果のお知らせ', '「グラビアザテレビジョン vol.88」に畠山希美、正鋳真優、山崎空、新井彩永が登場 温もりあふれるガーリーな装いからカラフル&カジュアルな姿まで、多彩な魅力を凝縮', '「ブルーレッドおすだけ」子どもも受験生も社長も、押すだけで学習も仕事も進む', '「ヴィッセル神戸学習シール」配布のお知らせ', '「公式の暗記」だけでは共通テスト物理は解けない。正答率12.5%の問題を最難関大学受験専門塾・厚胤塾が解説', '「千本桜展 -15th Anniversary Exhibition-」有楽町マルイで開催中!15年の軌跡をたどる会場の一部様子を写真で公開。当日券は会場窓口で購入可能', '「小さくて軽い」はもはや必須条件?「持ち歩きやすさ」を6割が重視。半数以上が持ち歩きにくさで購入断念経験あり。', '「平屋か、2階建か」に第三の答え。1階で暮らしが完結する「半平屋」を主役に。', '「彼女よりセパタクロー」を選んだ男、ついにコートへ!?M-1ファイナリスト『しんみ』永田 敬介さんが全日本セパタクロー選手権で始球式!', '「拭くたびに傷が増える...」車内のピアノブラック問題。年末の洗車のついでに使いたい日本製コーティング剤『ヌルテカまもる君』が累計1万個突破', '「第103回箱根駅伝用オリジナルCM」放映のお知らせ', '『100年愛される絵本の世界~KAISEI-SHA~』POPUP SHOP、1月29日(金)より六甲アイランド「アミュスタ!KOBE」に期間限定OPEN!', '『THE REAL AKIBA BOYZ ONEMAN LIVE 2027 LAST LIVE “ROOTS”「さよなら、またね。」』2027年2月6日(土)「ABEMA PPV」にて独占生配信決定!', '『THE TEAM -END OF THE YEAR-』12月27日ZEROTOKYOで開催。GANMI、ODORI、J.R.B.Y.らダンスショーケース22組が2フロアに集結', '『ウィンドランナーGo!』、豪華報酬がもらえる新年イベントを開催!プレイするだけで召喚券最大1,650枚もらえる!', '『クラッシュフィーバー』11.5周年記念イベント第4弾開催!極フェスに新ユニット『エデン』が登場!', '『ドールズフロントライン2:エクシリウム』明日12月29日(火)より「コミックマーケット109」出展!', '『パルコにいったら、あのころのテストを受けさせられた展』が池袋PARCOにて明日12月26日(土)開幕!', '『プロスピA』で11周年を記念した「OBセレクション」を開催中 バース氏、ローズ氏など、球界に名を残すレジェンドが多数登場!', '『ヘタリア World★Stars』20周年イベントBlu-ray BOXの展開図を解禁!', '『ボートレース宮島 年末年始イベント』 開催のお知らせ', '『崩壊:スターレイル』、本日12月29日よりコミックマーケット109「群星と歩む軌跡」出展開始!会場限定特典の他にもグッズや特別演目など盛りだくさんのコンテンツをお届け!', '『放置少女』年末年始イベント「御節炊事~安土天下の一汁一菜~」が12月29日より開催!新副将「神・織田信長」(CV:野口瑠璃子)、「音羽山穂」(CV:関根明良)が登場!', '『田舎暮らしの本』とのコラボ特番! 東野&河井がおすすめの移住先の魅力を深掘り『東野ぶらぶらチーキーズ移住するならこんなまちSP』BSよしもと1月1日(金)20:00~21:00放送(TVer配信中)', '『神姫PROJECT』にて、ベテルギウス、デネブが新神姫として登場!レイドイベント「アストロノミカIII 星々の新生」も開催!', '『薬屋のひとりごと』が検索・Xで完全制覇、新作首位は『生徒会にも穴はある!』――2026年秋アニメデータアワードで見えた話題作の「初速と持続力」', '『進撃の巨人』エレンとリヴァイの特別なサウナスイートが日田温泉に誕生!「進撃のサウナ旅館」12月29日予約開始!', '【 アルミ削り出しの神鏡 】ひとつの金属の塊から生まれる、手のひらサイズの小さな神具。', '【 リバーシブルの神棚 】御札を見せる、そっと隠す。両面使える「光の神棚 双 sou」を発売。', '【100人に調査】仕事用のバンや軽トラックを「アウトドア用に仕立てた車」、28.0%が興味あり。アウトドアをする24人では18人が興味を示す', '【100人に調査】引っ越し前のクリーニング、プロに「頼まない」55.0%。頼むなら「1~3万円未満」が20.0%で最多', '【12月30日まで】スマートロック「Chatlock T10・T10 Face・T30 Basic」がAmazonで10%ポイント還元', '【1月6日オンライン説明会開催】社会人向け「都市スラムツアー」参加者募集。フィリピンの都市スラムで暮らしに触れる4日間。', '【1月も延長決定】20,000人超が通った六本木の"消えない寿司屋"── 本格おまかせ全15品4,500円「シン・カゲロウコース」を1月31日まで開催|鮨カゲロウプロジェクト', '【2027年は未年】未年生まれは大人も子どもも入場無料!メリッタKid’s全4店舗で1年間、何度でも無料に', '【500人調査】パート代など夫婦の収入の家計への入れ方に関する意識調査', '【FIVESTAR WEDDING】国際フォトコンテストで26作品が受賞、4部門で世界1位を獲得!', '【HERA】澄み渡る艶めきが繊細に密着する水光ヴェール肌クッション〈リフレクション スキングロウクッションファンデーションN〉がリニューアル!', '【HIROFU】人気シリーズ「CESTA(チェスタ)」に、シックな『BAMBOO』と、繊細な輝きの『ORION』が登場', '【JAF和歌山】世界遺産・那智山青岸渡寺でJAF会員優待開始', '【JAF高知】四万十川学遊館で利用できるJAFアプリクーポンを配信します!', '【KANEYO、福島日産・郡山】人気グルメ20組集結!「フクニチャージ祭2027」1/23開催', '【MLB】ストリート&モードに決まる!シボ感のあるブラック合皮を使用した「ナップサック」全3種が新登場!', '【PAUL & JOE BEAUTE】20色から、まだ知らない私に出会う旅へ。「MY ROUGE Voyage」を全国5会場で開催!', '【Pen&Voyage】2026年に読まれた記事1位「東京駅⇔成田1500円バス」', '【SAMANSA】世界中のクリエイターが応募できるショート映画コンペティション「SAMANSA Discovery Awards」を初開催!2027年1月24日より作品募集', '【Tripo Maker Tour Japan 第一弾】静岡・用宗で生成AI×3Dプリンターによるオリジナルフィギュアづくりワークショップを2027年1月10日に開催!', '【お正月アレンジ料理】余ったお餅がホワイトソースに! 小麦粉いらずの簡単グラタンも!クラシル、「切り餅」と「黒豆」を牛乳で “もう一品” にするレシピ4品を公開', '【こどもの休日の過ごし方】2/27出発 <1人1頭>救助犬トレーナー体験スクール<1泊2日>動物ふれあい職業体験', '【まぐろ問屋】新年は“食べるお守り”で幕開け!!「招福万来」「福寿円満」「順風満帆」ゲン担ぎと美食ネタをひと皿に凝縮した<”新春福づくしフェア”>を開催!!', '【アンカード・バイ・リーガ 大阪なんば】仲間と過ごす卒業旅行を応援!最大7名宿泊で、1名あたり約6,286円 「撮って、解いて、思い出に。卒業旅行24時間ステイプラン」', '【イベントレポート】マタニティフード協会ミニイベントに出展|フォトブックが来場者アンケート1位に!カレンダー・patapataも人気', '【ウルフィ×名古屋マリオット】1月9日(土)~11日(月)開催の「ほくほく!やきいも祭りNAGOYA」でコラボ商品を販売!', '【オイシックス新潟アルビレックスBC】2026年シーズン振り返りレポート', '【オリジナルブランド13店舗】地産地消メニューをリニューアル', '【カメラモジュール】1インチ級 Sony IMX989センサー搭載の50MP USB 3.0カメラモジュールのご紹介', '【カメラモジュール】onsemi製 20MPセンサー AR2020 搭載のUSB 3.0カメラモジュール『SF-SQ20A1313-11』のご紹介', '【キャンメイク】新宿マルイ 本館B1F「PLAZA TOKYO+ 新宿店」にてとびきりの“かわいい!”に出会えるPOPUP STOREを開催!2027年1月5日(火)~1月17日(日)', '【ザ・リッツ・カールトン・レジデンス ワイキキビーチ】「ラデュレ」ポップアップ、大好評につきバレンタインまで延長決定', '【ジョー マローン ロンドン】香りの記憶に包まれて。コロン インテンスとともに、世界を旅する「Travel Notes」', '【ステーキのあさくま】第1期は約400名が応募!「第2期あさくまアンバサダー(あさくま応援団)」を12月29日より50名募集', '【セント レジス ホテル 大阪】人生の節目に寄り添い、記憶を紡ぐひと時を。セント レジス ホテル 大阪が贈る、新たなアニバーサリー・エクスペリエンス', '【チャイルド・アイズ(R)】IQテスト×講師による個別診断でお子さまの可能性を発見する『IQテストキャンペーン』を開始~数値とプロの観察で「伸びしろ」と思考プロセスを多角的に把握~', '【ハワイ旅行のお土産・思い出に♪】ハワイ発パワーストーン専門店「マルラニハワイ」ハワイホノルル本店より、高貴な波動のパワーストーンブレスレット「Maluhia~平穏~」が新登場!', '【フジテレビ】フィギュアスケート大学生日本一決定戦! 『インカレフィギュア2027 第99回日本学生氷上競技選手権大会』 FODプレミアムでLIVE配信決定!', '【プラスダイアナ】もこもこ、ふわふわ(ハート) 羊の愛らしさを詰め込んだ+dianaの「干支コレクション」が登場!', '【ホテルインターゲート広島】「INTERGATE Local Relation @Hiroshima」開催 開催期間:2027年1月18日(月)~1月24日(日)', '【ホテル日航プリンセス京都】『開運チャイニーズアフタヌーンティー』を1月4日より提供', '【ボイトレ・マンツーマンダンスならNAYUTAS】累計参加者数500名突破!第10回目となるK-POP EVENT開催', '【メルキュール横須賀】小栗忠順ゆかりの地・横須賀を味わう「小栗忠順スペシャル」認定スイーツ付きランチセット | 2027年1月10日(日)スタート', '【ラス恋通信・12月】「ラス恋」が全国4都市で7つのイベントを開催、延べ約100名が参加', '【ロイズ】2027年の干支“ひつじ”をデザインしたキュートな生チョコタルトをベーカリー併設の8店舗限定で発売。', '【一戸建ての100人に調査】外壁塗装の費用の相場を「知らない」62.0%。業者は「地元がよい」36.0%、「大手がよい」21.0%', '【下田プリンスホテル】伊豆諸島6島の焼酎を楽しむ『伊豆諸島焼酎フェア』を開催 期間:2026年12月28日(月)より', '【下田海中水族館】ペンギンも参拝!?下田海中水族館でお正月限定のイベントを開催!2027 年1 月1 日(金・祝)~1 月3 日(日)', '【仕事用パソコン調査】約4割が1日5分以上“待つ”、不満1位は動作の遅さ', '【出社回帰に関する意識調査】出社増加で感じるストレスランキング|男女500人アンケート調査', '【千葉・香取】高さ2.35mの「光る門松」が登場。おふろcafe かりんの湯で迎える2027年', '【参加無料】個性豊かな3人の先輩エージェントと極秘ミッションに挑め! 大阪・梅田エリアを巡る体験型謎解きイベント「阪急・阪神梅田なぞめぐり~新米エージェントと3つの極秘ミッション~」を開催。', '【合宿免許後の運転実態】71.54%が週1日以上運転取得してよかった人は77.31%', '【名古屋栄三越】世界各地のTEAや菓子などが集うTEAの祭典「Tea Picknic」~昨年約1万人が来場した人気イベントがスケールアップ!30店舗出店~', '【名古屋駅徒歩すぐ】「名古屋めし、朝から本気です。」ひつまぶしも天むすも楽しめる、三交イン名古屋新幹線口の朝食ビュッフェ', '【外構工事の費用相場は50万円までが52%で最多】この3年に外構工事をした91人に調査!見積もりを1社だけで決めた人は36%', '【大丸下関店】第46回下関書道連盟展/第76回下関学生書初書道展を開催', '【大丸心斎橋店】301年目の幕開けを祝う、2027年の迎春装飾!画家・佐伯和良の「未」アートと「アマリリス」が館内を彩る', '【大会結果発表!】『テラビット』初の公式大会「テラビット大感謝トライアスロン大会」763名の頂点に立つ初代チャンピオンが決定!', '【大好評につき延長決定】牡蠣、白子、あん肝が食べ放題!『痛風鍋120分食べ放題』|2027年1月1日(金)~2月28日(日)日本酒原価酒蔵全店で開催!', '【年末年始も営業】東京タワー「エベレスト:初登頂の追体験」、大好評につき営業時間を拡大', '【愛媛】P・SPOとTesla、会員限定の特別試乗キャンペーンを開催 先着100名にオリジナルタオルを進呈', '【敬語変換・文章校正の利用10,649回を調査・第2弾】敬語変換は31.6%が1回で終わらず続けて変換。次の変換までの間隔は中央値85秒で、42.5%は文字数の差が5字以内', '【映画】Ado、涙の覚悟を語ったスタジアム公演が〈劇音版〉として2/19(金)より2週間限定上映!予告映像ほか、Ado & まふまふ からのコメントも解禁!', '【最新】求人サイト訪問数ランキングまとめ<2026年12月版>', '【札幌・12月30日まで】ペアリング制作で贈る名入れドッグタグが500組に到達、ご好評につきさらに20組分を追加|工房Smith京王プラザホテル札幌店', '【札幌・結婚指輪】来場で10万円相当のダイヤモンドチケットを進呈。工房Smith札幌本店、1月2日・3日「HOKKAIDOウエディングBIGフェスタ 2027 WINTER」に出展', '【東京・代官山】ご好評につき1月も。手作りペアリングの限定プランが「A Little More Today.」として1月31日まで延長|Debut icci 代官山', '【松坂屋名古屋店】いちご大好き!『My Sweet Strawberry!いちごに恋して』', '【淡路島・新年会2027】新しい一年の始まりを、海峡を望むリゾートで。ホテルアナガが贈る美食と語らいの新年会プラン', '【渋谷・5日間限定】Spark PedalやREACTORを試奏できるPositive Gridポップアップ、1/13開幕', '【焼肉うらら】厳選銘柄和牛「太田牛」「千日和牛」をご家庭で!『焼肉うらら 公式オンラインショップ』にて全国へお届け', '【福岡・柳川】「復活の神様」を祀る三柱神社で迎える令和九年。新年の幕開けを彩る沖の石太鼓と、丁未の縁起物', '【箱根リトリート fore & villa 1/f】5つのカカオに込めた、5つの愛のかたち', '【西武秋田店】冬の秋田駅前が音楽とお買い物でにぎわう「新旬祭」開催!', '【賃貸に住む100人に調査】45.0%が、外観や共用部の印象を理由に物件を候補から外した経験あり。46.0%は「きれいに手入れされているなら家賃が高くてもよい」', '【近鉄百貨店 和歌山店】「SUMO GOODS POP UP in Wakayama」2027年1月6日(水)より初開催!アパレル・雑貨などを展開', '【阪神梅田本店】さらなる活躍が期待される若手作家12名。初春を華やかに彩る、渾身の絵画・工芸を展示いたします。', '【食のトレンド|2026年振り返り・2027年予測】圧倒的な節約意識と継続人気の蒸し調理&ワンパン、腸活レシピ', '【餃子食堂マルケン】餃子で巡る、おいしい食の旅!博多・淡路島・長崎の味わいを楽しむ「餃子EXPO」を1月5日(火)より期間限定開催!', 'あなたの人生には、あなた自身が生きる神話がある――アート、ヨガ、言葉を通して「在り方」を探求するYasuyo Yamadaの著書『神話を生きる』がAmazon4部門1位を獲得', 'いつもの食材に、ちょっと物足りなさ?約3人に1人がネットで“こだわり購入”、購入品目は「米・雑穀」が最多', 'いなば食品 おいしさの秘密とこだわりを凝縮!「いなばライトツナ スーパーノンオイル」ブランドサイトを公開', 'お客様と2か月、肌を測って確かめる。fuwariがフェイシャルオイルの使用前後を記録する肌測定会を開催', 'お宮参りで大切にしたいのは「家族の思い出」。赤ちゃんの産着から考える、家族写真をイメージした着物選び', 'お正月をがんばったあなたへ。今度は、ゆっくりお湯につかる番です。', 'こぶし足りてる?!伝統演歌×高速サイバービートAIレーベル「Neoこぶし」初のリアルイベント開催決定!『Neoこぶしpresents電脳演歌祭Vol.01~こぶし足りてる?~』', 'ついに決定!キタイワトビペンギンの赤ちゃんの名前は「ぴょん」! 16の国と地域から約8,000件のご応募、本当にありがとうございます', 'イチロー・ダルビッシュ有など日本人メジャーリーガーの伝説試合が盛りだくさん!~2027年1月は石川歩・唐川侑己・ピエール瀧が語る佐々木朗希の完全試合で開幕~', 'イラストレーター・西山寛紀、初の作品集『A LITTLE PLEASURE』を刊行', 'イリュージョン×サーカスが奇跡の融合!世界で活躍するパフォーマーが集結する「WIZARD OF CIRCUS ~ゴットタレント2027~」名古屋・奈良で開催', 'エアトリ、各種プロモーションにより更なる認知拡大・ブランディング強化へ', 'オナラで幕末へタイムスリップ!?豪華声優陣による朗読芝居 × ピアノ・フルートの生演奏!音楽朗読劇『時風(じぷぅ)でGO! ー幕末龍馬編ー』2月13日(土)・14日(日)@三越劇場にて上演!', 'オーダーメイドの『KASHIYAMA』ラグビー「東京サントリーサンゴリアス」のオフィシャルセットアップを数量限定で販売', 'カカオゲームズの大作MMORPG『ODIN Q: VALKYRIE’S CALL』、日本・韓国・台湾で事前登録開始', 'キングスU15 4選手「2026年度 U15・U14ナショナル育成センター第2回キャンプ」参加のご報告', 'クーポンW利用で最大15,000円OFF!JR東日本びゅうダイナミックレールパックで行く、早春の伊豆への旅は今がチャンス!', 'ケンザン10周年第2弾が1月12日スタート。直営店でご当地ケンザンが2か月ごとに入れ替わり登場。記念の特別セットも', 'ココリコ田中がサメの魅力を熱弁!東野幸治は南キャン山里に注意「クレームやわ...」『東野山里のインプット~ココリコ田中からサメをインプットSP~』12月30日(水)22:00放送', 'コスパの次にくると言われている「メンパ」とは一体?「メンパ」が購入にどう影響するのかを調査', 'ザムストはSoftBank ウインターカップ2026出場選手における「サポーター装着シェアNo.1ブランド」となりました', 'シナモンロール専門店「シナボン」が名古屋で出張販売を開催。「ミニ生ショコラボン」を販売!', 'ジャルジャルに興味ある奴集合!2027年3月4日(木)遊園地を丸ごとジャック!『ネタサロンpresents  1000人コントしたい奴~ジャルジャル遊園地へようこそ~』開催決定!', 'ジャンカラ通信簿2026を公開!50名様にフード1,000円OFFクーポンが当たる', 'スマホ向け本格オンラインRPG『剣と魔法のログレス いにしえの女神』<お正月は黄金ヒツジを探していい夢を♪年末の特別なガチャも販売!>', 'タイ発の人気キャラクター「Butterbear(バターベア)」エンタメショップ「ツリービレッジ」で4都市巡回!', 'チョコプラ松尾駿、100人同時ウィリボンスに初挑戦!「GROWING WORLD Ep. OYAMA」開催まであと100日!', 'ディズニーの犬キャラクターたちが大集合!ライフスタイル雑貨ブランド「illusie300(イルーシーサンマルマル)」から「I (ハート) MY Disney DOG」オリジナルアイテムが登場', 'ディースクエアード、ASローマとのカプセルコレクションを発表', 'トミー ヒルフィガーが、チャン・ウォニョンとジョウ・グアンユーを起用した2027年 New Yearカプセルコレクションを発表', 'ハイエンド・ウェルネスブランド「MIROS」のシャンプー&トリートメントが、小学館 和樂「匠の技コスメグランプリ2026 感動賞」を受賞', 'バランス大家大学、第1期・第2期合同のオフライン勉強会を開催 福井県・群馬県など遠方からも受講生が参加', 'パチンコホール業界初のVTuberグループ「MIRACLE GATE(ミラクルゲート)」2期生オーディションを開催', 'パティスリー「コンフィチュール アッシュ」の人気サブレ「苺一笑」が12月27日より待望の復活! TSUJIGUCHI FARMの全28品種を食べ放題 いちご狩りもスタート', 'パーソナルマシンピラティス『STUDIO IVY PILATES』が、2026年11月22日(日)に、東京・両国(墨田区)にNEW OPEN!', 'パーソナルマシンピラティス『STUDIO IVY PILATES』が、2026年11月9日(月)に、東京・人形町(中央区)にNEW OPEN!', 'パーソナルマシンピラティス『STUDIO IVY PILATES』が、2026年12月15日(火)に、神奈川県・戸塚(横浜市戸塚区)にNEW OPEN!', 'パーソナルマシンピラティス『STUDIO IVY PILATES』が、2026年12月1日(火)に、東京・府中にNEW OPEN!', 'パーソナルマシンピラティス『STUDIO IVY PILATES』が、2026年12月1日(火)に、神奈川県・海老名にNEW OPEN!', 'パーソナルマシンピラティス『STUDIO IVY PILATES』が、2026年12月9日(水)に、大阪・なんば日本橋(大阪市浪速区)にNEW OPEN!', 'ファジアーノ岡山アーチェリースクール2027年2月開校のお知らせ', 'ファン投票10年連続1位!ガールズケイリン児玉碧衣選手の密着ドキュメンタリーを公開', 'フリーアナウンサー・馬場典子さんが「ラス恋アンバサダー」に就任!中高年が恋に踏み出す姿を社会へ発信', 'ヘアアイロンを使う女性の77.1%が帰省や旅行にも持参、持っていかない理由1位は「かさばる・重い」|Ur.Salonが20~40代女性275人に調査', 'ベースボール コンディショニング ラボ 専用サイトを公開しWeb申込みの受付を開始【アッティーボジム】', 'ホテルやラウンジで磨いた香りづくりを、あなたの日常に。フレグランスブランド「PROMOTOOL」が公式オンラインストアを刷新', 'ボートレース宮島×サンフレッチェ広島『親子で楽しむ♪サンフレッチェ広島 サッカーイベント』2027年1月9日(土)・10日(日)開催!', 'ミュージカル『ファーストスカイ』東京公演(ぴあ貸切公演)にてダイナミックプライシングを導入', "メンズ眉毛サロン「Men'sルール 一宮店」、月額9,800円からのサブスクプランを12月25日に開始", 'リアルタイム陣取りバトルゲーム「天下統一オンライン」が16周年!皆さまのご愛顧に感謝し「16周年記念キャンペーン」を開催', '一棟アパート投資には勝ち方がある。カギは物件選びの4つの基準と4大リスクへの備え――PIVOT『スキルセット』で杉村太蔵さんとプロが解説', '世界の歌曲から『トスカ』の名場面まで。吉祥寺・井之頭画廊でニューイヤーコンサートを1月10日に開催', '世界中で大人気の『恋と深空』が12/29より、3周年限定願うイベント「終生添い遂ぐ道」を実装!さらに最大100連無料ガチャや豪華報酬がもらえる限定交換コードの配布も!', '世界征服のため?に生まれた新キャラクター!20周年を迎えた『秘密結社 鷹の爪』の公式スピンオフ『OK!レオナルド』プロジェクト始動!地上波放送も2027年1月より開始!声優・土師亜文さんコメントも', '久世福商店「福の日」開催!ポイント最大7倍。12月よりアプリポイント後付け機能をリリース。もっと便利にもっとお得にお買い物を。', '人生のどこに、次のビジネスが眠っているかわからない。――経営者・レーシングドライバー内田康之の著書『DRAMA ドラマ』がAmazon6部門1位を獲得', '今年で4回目!ジョイマンが除夜の鐘に合わせてラップを踏む生配信を能仁寺から実施!', '今年も野村訓市がJ-WAVE年越し特番に登場! ハナレグミ、優河、青葉市子、HIMI、モトーラ世理奈と2026年を振り返り、弾き語りや即興演奏も', '仕事始めにはコレ!物価高の今、お昼はお得に 1,000円以下のランチ弁当10選', '仙台で店舗経営者の交流会を1月21日に開催予定 テーマは「2店舗目を出す前の出店判断会」|店舗経営者倶楽部', '伝統と現代の均衡を軽やかに纏う、春のバブアー。ジャーナル スタンダード別注“バーレー”が登場', '体育会学生の就活調査 希望職種と信頼する情報源', '個性豊かな古来種野菜を使った『毎日の野菜料理教室』開催 1月は長野県産の綿内蓮根、常盤ごぼうなどの野菜をテーマに', '健康で美しい人が多い都道府県ランキング、福岡県が全国1位!', '働く20~40代の男女200人に聞いた!今の勤務先を辞めるなら、約4人に1人が退職代行の利用に前向き(退職代行ガーディアン調べ)', '働くゴルファーの約8割が「仕事の忙しさで練習時間を確保できなかった」と回答!仕事とゴルフを両立する時間の使い方をチキンゴルフが調査', '全国の酒蔵の日本酒 約40銘柄を1合から。参謀BAR新宿・浜松町で「一合缶(R)」の提供を12月26日に開始', '冬の松本城プロジェクションマッピングと古民家宿の和懐石を満喫。1泊2日の「松本・里山 E-bikeリトリート ~冬の陣~」を開催しました', '冬休み謎解きイベント「ナゾトキクエストin横須賀」を開催します!~横須賀に眠る近代化の謎を解き明かせ!~', '出前館、2026年の年間デリバリートレンドを発表!', '千葉で浪人生が通える予備校・塾「逆転コーチング千葉駅前校」、2027年度の浪人生募集を開始|朝6:30開室、4月から9時~17時の強制自習で徹底管理', '千葉の老舗駅弁ブランド”マンヨーケン(万葉軒)”がJR 東京駅の「駅弁屋 祭 グランスタ東京」に登場!「菜の花弁当」「ぶたさんの飴」を販売', "名器レスポールの魅力を紐解くプロジェクト『RIFF n' VOICES of Les Paul Lovers』", '四代目火影・波風ミナトの誕生日をお祝いする、1年に1度の“推しステイ”を!「NARUTO-ナルト-」シリーズコラボルーム限定ミナトバースデーコラボドリンクを1月25日より提供', "四日市のメンズサロン「Men'sルール」、眉毛WAXとホワイトニングにヒゲ脱毛などを足せる月額プランを12月25日開始", '地上には人型ロボット、夜空には「PAC-MAN」! レッドクリフ、船橋競馬場で開催する年末年始イベントの追加コンテンツを発表', '外出しなくても、自宅で姿勢と身体を整える習慣を。 体感型・室内運動器具「ソーラーポール(R)フィット」がCAMPFIREにてクラウドファンディングを開始', '大分・湯布院の人気店「鰻一」が新たな挑戦!!高知・四万十の名店、「四万十うなぎ」とコラボし、極上のうなぎ体験が始まる。メニューには、希少な『鰻のたたき』や『鰻のわら焼き』が登場!', '大好きなあの人がちびキャラに。写真1枚から生まれる相棒アプリ「ミニミ」公開', '大森彗斗選手藤枝MYFCより期限付き移籍加入のお知らせ', '大阪来てな!「JAPANIMATION ROCKS 2027」 2027年3月14日(日)・15日(月)に開催決定! 結成30周年を迎える「氣志團」を中心とした豊富なラインナップでお届け', '大食い界の2大レジェンド・小林尊&ジャイアント白田が本音対談! 今対決したらどっちが強い?小林はトレーニングなしでも「6キロぐらい食べられる」大食いブームの裏側・番組制作側との衝突も告白', '富山の立山杉のかおりをウイスキーで楽しむ。温泉旅館「富の環」、12月29日よりハイボール・お湯割りを館内限定提供', '小岩井乳業「50年、ミルクを追い求めて。」ミルク・バター・ヨーグルト。3つの乳から生まれた、3つのおいしさ。', '幕張ベイパークで春のマルシェ開催決定!「NEIGHBORHOOD MARCHE vol.6」2027年3月6日・7日', '年末年始、旅行や帰省「予定なし」3年連続増で6割強', "年末年始はニコニコ生放送でロック三昧!大槻ケンヂ、小野正利、sukekiyo、有村竜太朗、0.1gの誤算、Psycho le Cemuのライブ追加!更に特番実施も【冬の音楽ライブ特集 '26-'27】", '年末年始は朝日新聞でじっくりと デジタル版で多彩な企画、元旦朝刊には3つの特集別刷り', '年末年始も愛犬とお出かけ!大阪・岸和田「WHATAWON」が施設休業中も屋外ドッグランを開放!', '年末恒例「蟹の青空市」が今年も開幕!かに料理専門店「甲羅本店」に年末の買い物客が続々と来店', '年賀状の宛名印刷はコンビニで!年始の急な返信にも使える『マイ宛名シール』に和風・お正月デザインを追加', '幸運をもたらす"王様のお菓子" ガレット・デ・ロワ|1月8日(金)より期間限定販売', '広島東洋カープ・床田寛樹投手×VENEX『オフシーズンスペシャルトークショー』を2027年1月24日(日)広島市内にて開催決定', '引越準備、何から始める? 4つの質問に答えるだけで、やることがわかる!公式ホームページ「お引っ越しやることチェックリスト」をリニューアル', '新メンバーオーディション最終審査開始!〈アイドルオーケストラ〉アイオケ♪1/20(水)ワンマンにファイナリストが登壇!', '新潟県が誇る幻の洋梨!西村さんの『大玉ル・レクチェ』', '日本映画撮影監督協会 第70回 撮影新人賞『三浦賞』並びに第35回『JSC賞』の受賞者が決定。', '普段の食生活を見つめ直す、オールインワンサプリ', '書評家・若林踏氏が、新進ミステリ作家に創作の裏側を聞くオンラインイベント「ミステリの新星、ここにあり」を1月13日に theLetter で開催|第1回ゲストは睦月準也氏', '最後の1枠は「MURASH FC」!加藤純一氏のチームが『加藤純一ソサイチ最強杯』に参戦決定、全4チームが出そろう', '本日決勝!RAPSTAR 2026ファイナリストMADEINBEN10、TellU(TellHer)TellU-5が出演 ApolloRed1初来日公演、出演者の個人フライヤーを公開', '松竹梅に、桃の華やぎを。MY ONLY FRAGRANCE、ブランド初の年始限定フレグランス「初 -Ui-」を全国15店舗で販売', '桜マーク入りブリタニアのプルーフコインに「NGC鑑定品」が仲間入り!', '横浜の学習塾BREST、中3生742人の模試成績を分析 初回偏差値50未満の98.5%、50以上の96.7%が上昇', '横浜の学習塾BREST、中途入塾生415人の内申を分析 全14スクール中9校で上昇率90%以上', '毎日通えるサウナのサブスク「FLEXKEY」、「Saunner of the Year 2026」「ととのう!にっぽんサウナ大賞 2026 特別賞」をW受賞', '沖縄・宜野湾「さふぃスパ沖縄」公式サイトをリニューアル!施設情報や利用案内をより分かりやすく|沖縄 ラグナガーデンホテル', '沖縄発、女子高生バンドE’sekaiがインドで話題に!約2万人を前にライブを披露、関連動画はSNSで累計5,000万回再生以上を突破', '海外旅行メディアPen&Voyage(ペン・ボヤージュ)のラトビア特集、2026年に最も読まれたのは搭乗記', '渋谷・神南のヴィンテージ衣料店「BOROMART」、2027年1月2日にNEW YEAR SALEを開催', '無料パチンコ・パチスロアプリ「777Real」はついに6周年!アゲアゲイベント盛りだくさん!', '熊谷で店舗経営者の交流会を1月26日に開催予定 テーマは「車で来るお客さんを取りこぼさない店づくり」|店舗経営者倶楽部', '狛犬が干支に!神社を守る狛犬が、2027年の干支「未」になった、阿吽の置物「狛未(こまひつじ)」を発売!', '猫は、心地いい場所を知っている。谷川建設、新WEB CM「むくむくは、あったかい。」篇を公開', '男性のスキンケアは全世代で「当たり前」に', '確定申告は、早いほどチャンス。最大10万円分が当たる「早得ジャンボ」を開催', '神戸布引ハーブ園で「Winter Garden Fair 2027」を開催。ほっこり、心温まる冬の散歩道。赤い花が温室にハートを描きます。ハートのオブジェやリボンが演出するガーデンが各所に登場します!', '税込2,980円で十四代・而今・新政も飲める!破格の希少酒5種付き"2時間飲み放題"|日本酒原価酒蔵 3店舗で延長開催(1/1~1/31)', '第3世界ショップ「Artisan(アーティザン)シリーズ」2026年冬の新展開', '累計555万部突破の大人気シリーズとついにコラボ!『アドベンチャーワールドのざんねんないきもの事典』~120種 1,600頭の愛おしいざんねんな世界~2027年3月20日(土)より開催決定!', '結婚式の母親がまとう黒留袖。春婚の黒留袖レンタル4,923件のうち約4割が「桂由美」― 品格と華やかさを兼ね備えた母親の晴れ着', '美容プロテイン「SOY PRINCESS」の抹茶味を無料でお試しいただける方を募集中!Qoo10「サンプルマーケット」で1月3日まで', '美術館が選んだ、日本の積み木。奈良・吉野桧の「KIKKA」オーストラリア「ニューサウスウェールズ州立美術館」で取扱決定', '羽鳥慎一&玉川徹の“ご接待旅”第2弾 玉川が1年の感謝を込めておもてなしの旅にご案内 京都御三家旅館・新選組・お座敷遊び... 国宝や思い出の場所で本音トークも!朝の人気コンビが年の瀬の京都を巡る', '製菓用チョコレート30種類以上を食べ比べ!富澤商店が「TOMIZAWA CHOCOLATE COLLECTION」を2月2日に開催', '西武新宿駅前の大型ビジョン「ユニカビジョン」で「まふまふ」のLIVE映像を3曲フル尺で放映', '視聴者投票でデビューした鈴木亜美さんが、"応援で夢をかなえる"ライバーにエール!「SHOWROOM AWARD 2026」開催 最優秀トップランカーはAnnnnnaの空さんに決定!', '豊川稲荷、12月28日に年末恒例「奉納縁起」開催! 映画『ゴジラ-0.0』コラボではゴジラ立像をお披露目、ちびゴジラも登場', '購入時に最も信頼する情報源として「生成AI」を選んだ人はわずか3.3%──「生成AIの活用と商品選びの情報源に関する調査」の結果を公開', '遺品整理で手放す品物、どう見送りたい?200人に聞いた遺品供養の希望と依頼時に重視すること(遺品整理/ゴミ屋敷片付け クリーンサービス調べ)', '都内の大型LEDビジョン「プリンスビジョン」に和装で出演する”初代おみくじ小町”オーディションが開催決定! エントリーは1月27日まで!', '野菜がもらえるお買い物アプリ「カウシェ」、累計900万ダウンロードを突破', '長崎スタジアムシティで頂点を決める、高校生活最後の卒業試合を。「日本生命 presents 第3回長崎スタジアムシティ U-18ファイナルカップ ~聖地で決める長崎No.1、そして未来へ~」開催決定!', '青森の伝統「ねぶた」と大阪のたこ焼がコラボ!たこ家道頓堀くくる エキマルシェ大阪ウメスト店にねぶた師・北村麻子氏制作の「ねぶたこ」が新登場!', '静岡市で2月開催「全国ご当地鍋まつり SHIZUOKA 2027」、出店者を1月12日(火)まで募集', '高校生が大学の学問の面白さに出会うイベント「学問の沼」 第1回を1月7日に開催決定', '鳳凰高校、書道部が2年連続金賞 女子駅伝は初の都大路、女子バスケ部はウインターカップ初出場', '鶴雅グループ全館の宿泊予約を一度の手続きで! 周遊旅行を提案する特設ページを12月28日公開'))
def routine_dec29_1720_proof(t):
    if any(rx.search(t) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    if t in ROUTINE_DEC29_1720_TITLES:return 'title_routine_dec29_1720',t
    return None


# Independently reviewed exact routine titles.
ROUTINE_DEC29_1747_TITLES = frozenset(('-“まだバレてない秋田”の発酵文化を、麹屋の女将と巡る旅-雪国の蔵に泊まり、麹・味噌・酒の現場を歩く 羽後町・盆宿U「秋田県南 発酵深化合宿」', '12月27日(日) スターズ神戸戦 試合結果  #14 鈴木円、#21 宮田大輔がともにチームを勝利へ導く 2得点の活躍!6-3と年内最終戦を勝利で締めくくる!', '2月27日(土)クボタスピアーズ船橋・東京ベイ戦「貸切新幹線黄援ツアー」開催のお知らせ', '3DLab、えのすい海のクリスマスマーケットに出展。来年はマルシェにも挑戦', 'CACL「かけらを集める」展を金沢駅で開催陶磁器片から生まれた作品14点を展示', 'CLUB REBASE、投手力強化へ左腕投手積極補強', 'DJIとSkyPixel、「第12回フォト&ビデオコンテスト」の応募受付を開始', 'E1A 新東名 NEOPASA駿河湾沼津(上り)で「全国餃子とあったかグルメまつり」を開催', 'RIZIN榊原社長がドンマイ川端と“バラさんぽ“ MMAデビューを支える朝倉海が明かすドンマイ川端の実力「寝技は本当に強い」冨澤大智に宣戦布告「思っているより強いと思うので、覚悟しておいてください」', 'SSKが「キャッチボールクラシック2026全国大会」に協賛。', 'URLを入れるだけで、ホームページの改善点を最大3つ提示。登録不要の「ホームページ無料診断」を公開', 'jig.jp、北陸のITカンファレンス「BuriKaigi 2027」にブリスポンサーとして協賛', '「こたつがある」が全国で4番目に少ない神奈川で、外のこたつに入る 藤沢駅前で1月8日から4日間、入場無料', '「やさしいだけの研修では、現場で通用しない。」現場で動ける新人になるための3日間 ― カケハシスカイが「新入社員研修-即戦力化プログラム-」特設LPを公開', '「キャリア自律」を社員に根付かせるSharePointポータル設計術', '「ムー公式能登ミステリーラリー」12月25日スタート! 能登半島を「不思議」視点で楽しめる、無料ガイドアプリ', '「同じ食べ物が3日続くと、もう食べたくなくなる」? 口コミで1,000人以上が体験した無料キャラクター診断「ラス パルメラス」を正式公開', '『社長がいなくても続く会社』をAIでつくる――LIFEFUND白都卓磨が219の経営数字の『正本化』を紹介、第7回 建築AI経営研究会に約160名が申込', '【KANEYO・郡山市】KANEYOグループ全社表彰式「プライドアワード」を12/19開催', '【LUXPERIOR CUP 地域大学フットサルチャンピオンズリーグ2026】最終結果', '【アートで京都とパリをつなぐ】「琳派 ― 受け継がれるもの ―」をテーマに、京都・パリ4会場同時展示を開催!', '【イベントレポート】鳥海翔が地元・群馬県の群馬大学で講演。大学生に伝えた「夢中になれること」の見つけ方', '【ドバイ不動産】2,000万円台からの新築マンション「The Arts District」第2期が正式販売開始', '【年末年始特別企画】2026-2027 年末年始イベントのご案内', '【年間約3,000組が来場】『はじめての結婚準備EXPO』2027年、全国9エリアへ開催拡大!', '【東京都町田市】新春の庭園に響く、ソプラノと大鼓の共演。鶴川香山園で2027年1月3日、冬の音楽イベントを開催(入園無料)', '【横浜エクセレンス】試合結果「りそなグループ B.LEAGUE 2026-27 B.LEAGUE ONE リーグ戦」第17節 金沢サムライズ戦', '【無料公開】MSOL、AIとPMOを組み合わせたプロジェクト推進の6つの実践事例レポートを公開', '【福井県坂井市】くまもん、ひこにゃん...ご当地70キャラが来春、坂井市に集結!', '【群馬クレインサンダーズ:試合結果】12/27(日) vs レバンガ北海道 りそなグループ B.LEAGUE 2026-27 B.LEAGUE PREMIER リーグ戦', '【開催レポート】「データはあるのに、AIが使えない」を解消するデータ整備とは?', '【開催レポート】全日本5連覇・徳洲会体操クラブが「勝つ目的」と「自らの役割」を宣言するチームビルディング研修を実施', '【開催中】「広島城 宵めぐり 2026」を2027年1月11日まで開催中。公式記録写真を公開。史上初・広島城天守をプロジェクションマッピングと光で彩る期間限定イベント。オリジナル御城印の来場者特典も', '【開催報告】13歳で掲げた志が、15歳で大きな一歩に。近藤にこるが総合プロデュースした「THE HERO SUMMIT(ヒロサミ)2026」に延べ約400名が来場', '【開催報告】奉優会、ディズニーアンバサダーホテルで令和9年度内定式を開催', 'アスタス、1月4日から「Shopify移行診断」と移行費用の見積もりを無料で提供 ショップサーブからの移行にも対応', 'インテリアデザインの「nicomade」、インスタベース掲載スペース向けに、撮影ディレクション込みの内装プランの受付を開始', 'ゴーディーによるあいさつ運動(2026年12月)実施のご報告', 'ゴーディー訪問・交流会(2026年12月) 実施のご報告', 'スキー経験のある女性の約7割がスキー中の尿トラブルを経験・不安視', 'スタイレム、上海現地法人の新オフィス・ショールームが世界的建築・デザインメディア「designboom」に掲載', 'スポーツエールカンパニー認定企業のJPF社員26名が「みえ松阪マラソン2026」に参加', 'スマホで撮った愛車の動画も応募可能。世界73の国と地域から500作品以上が集まる日本発の自動車映画祭、1月1日から作品募集', 'セゾンテクノロジー、アドベントカレンダー2026で現場のエンジニアが技術記事を発信', 'チェルシー・ウルフがアン ドゥムルメステールを着用', 'フォロワー数3,500人突破!西尾市公式Instagram「ふらっと にしお日和」。特産品が当たる豪華キャンペーンは1月13日まで(愛知県/西尾市)', 'ブラウザで遊べる「LoFi HipHop DJ SAMPLER」を公開。4トラック×8パッドで、ループ、スクラッチ、MIX録音まで', 'プロの技術で「写真で残す成人式」を無料提供!コロナ禍で過ごした青春時代の“友だちとの一枚”を取り戻す《無料撮影会》を、成人式当日の1月11日にイオンモール広島府中で開催します。', 'ラグビー選手と一緒に特別列車でJヴィレッジへ!「JR東日本グリーンウォリアーズ東葛」応援ツアーを発売', '世界で進むコールセンターのAI化、なぜ日本では難しいのか? Helpfeelがビジネス映像メディア「PIVOT」に出演', '商品を通じて仲間の新たな一面を知る。「HELP YOU MARCHE 2026」開催レポート', '子育て中のパパ・ママに聞く、わが家のバスタイム事情 ミラブル愛用者が集う「パパ・ママ座談会」を開催', '後付けスマートロック「Chatlock T30シリーズ」、Makuake応援購入分の発送を完了', '心拍変動(HRV)を正しく分析し、解釈するための実践ガイド『基礎から学ぶ心拍変動解析と自律神経解釈―理論・実践・応用―』発行', '房総400年の鯨食文化を次世代へ|「くじらについて知るランチ交流会」を千葉県市川市で開催、参加者15名が鯨料理5品を体験', '東京で店舗経営者の交流会を1月28日に開催予定 テーマは「今年の経営課題を1つ決める」|店舗経営者倶楽部', '松本人志がサプライズ参戦!賞レース王者・ファイナリストら15名が激突『ロングコートダディ堂前PRESENTS おもろいやつNo.1決定戦』', '民謡・義太夫・浪曲など、江戸東京ゆかりの伝統芸能が一堂に会する「江戸東京のるつぼ」開催!', '温泉・湯治文化を未来に繋ぐ共創メディア『湯治タイムス』第2号を発行 ― 温泉マッチングアプリ「おんピタ」特集号', '白山市プロモーションアンバサダー西垣匠さん出演動画 第2弾・パート1を【12月25日】より配信開始!IR松任駅周辺で学生時代の思い出を巡ります', '社内コミュニケーション改革をSharePointの活用で実現する', '福岡・八女の福島八幡宮、未年の干支オブジェが夜の境内を彩る 大晦日から正月三が日まで特別ライトアップ', '福島の酒蔵 haccoba、タイ最大級のウェルネスフェスティバル「Wonderfruit 2026」の公式プログラムに登場。タイの酒蔵「Devanom」と醸した “アジアの米の酒” を現地でお披露目!', '笑門来福!CITY POPの雄!!杉真理が杉劇に登場!!', '第69回年間最優秀力士賞に大関・霧島', '累計1,000名超が入学したNIJINアカデミーの学びを、放課後に。小中学生の保護者向け無料オンライン説明会を1月8日に開催', '群馬県太田市【初開催】約450本の竹あかりとライトアップで「子育て呑龍様(大光院)」を華やかに照らし出す、期間限定イベントを開催!', '規格のないところから、家をつくる。HARELYA premium「まっ白コンペ」公開モニター3組募集', '設楽 武秀選手、「第21回冬季デフリンピック競技大会」デフフットサル日本代表に選出', '那智勝浦のまぐろを丸ごと楽しむイベント「やりすぎまぐろフェス2027」を開催します!', '長く愛されるクリエイターは、ファンとどうつながっているのか。人気クリエイター5名が登壇する「FANTS Fandom Festival」を1月13日・14日に無料開催', '駅から、畑へ、造り手へ。勝沼の“土”にふれる旅 「勝沼 Terroir Journey」フィールドペアリング編 開催'))
def routine_dec29_1747_proof(t):
    if any(rx.search(t) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    if t in ROUTINE_DEC29_1747_TITLES:return 'title_routine_dec29_1747',t
    return None


# Independently reviewed exact routine titles.
ROUTINE_DEC29_1847_TITLES = frozenset(('1月より連載開始の人気ゲームコミカライズ作品『勝利の女神:NIKKE ~OVER ZONE~』オリジナルPVが、連載に先立ち公開!', '2027/1/8(金)公開 ナショナル・シアター・ライブ『ゴールデン・ボーイ』について、日本演劇界からコメントが到着!&キャストインタビュー動画字幕付も公開になりました。', '2027年の成人の日は「1月11日(月祝)」。当日は、広島エリア最大級の1,000名を超える振袖着付け・ヘアメイクを実施します!はたちを迎えるお嬢様たちの取材も可能!《メディア取材受付中》', '5月21日開催の「Morning Pitch (AI特集)」に当社取締役 渡辺が登壇いたしました。', 'AI検索対策の海外事例100件をまとめた白書を無料公開', 'MUSINSA、今年の日本ポップアップに累計23万人が来場「MUSINSA Tokyo Pop-Up Store 2026」が盛況のうちに閉幕', 'access、sukekiyo、大槻ケンヂ、アイドル甲子園ほか追加決定!計45番組のライブがニコ生で配信【冬の音楽ライブ特集 ’26-’27】', '「Voicy」チャンネル「ふるコミ 地域活性化宣言」今後の配信スケジュール(12/30~2027/1/20)', '「世界大会 第3回グローバル米国株デモ取引大会」が閉幕', '「冬コミやライブの戦利品、折らずに帰れる?」ネップリもミニポスターも守る0.5mm厚の硬いクリアファイル『書類まもる君』シリーズ累計2万個突破', '「行ってみたい日本のパワースポット34選 2027年版」出雲大社が1位に浮上', '『【アパレルマーケ必見】SNSをAIで分析する2社が語る、Instagramとの付き合い方 - Fashion Frontiers by Newrope #9』に当社渡辺が登壇', '『セガNET麻雀 MJ』2027年1月6日(水)19時より “2027新春!MJ王決定戦”を生配信!” を生配信!', '『モンスター娘TD~ボクは絶海の孤島でモン娘たちに溺愛されて困っています~』お正月イベント開催中!', '『黒い砂漠MOBILE』新地域「ウルキタ」と神聖等級の原初の装備が登場', '【1/30(土)、31(日)限定】福井県在住の小学生以下のお子様全員無料ご招待!', '【アートかビーフンか白厨】立花ハジメ+Hm、jan and naomi、DJ STRAND、su (ripslyme)らが出演。ジャンルを超えた音楽イベント「wit」が1月31日(日)に開催。', '【グラッシェル札幌ステラプレイス店】2027年1月2日(土)より、ルタオのアントルメグラッセ専門店が贈る、「パルフェ ジャポネ -抹茶ベリー-」が新登場。', '【令和9年新年限定】神戸の生田神社にて新年限定御朱印5種を授与!!', '【岡山大学】岡山大学「第9回金光功労賞・第6回金光奨励賞・第9回金光賞」の授賞式を開催', '【調査レポート】Web関連企業の80%が「AI時代のキャリアに不安を感じている」と回答', '【調査レポート】既存クライアントの60%が「AI時代だからこそ丁寧な対応や義理が重要」と回答', '【購買体験はこう変わる】今をアップデートするピッチイベント vol.4', 'アーチェリー界に新たな応援文化を!愛知県アーチェリー協会×dela、公式応援ソング「放て!!」誕生', 'サロン生まれのシャンプー「つるりんちょ。」×「うめきた温泉 蓮」。新しくなった3タイプを大浴場で試せる「つるりんちょ。の湯」を、大阪・うめきたで7日間開催', 'スタジオTVB 神戸ハーバーランド店、冬から春のウェディングフォト相談会を開催!神戸・淡路島の4ロケーションをご提案', 'ソーシャルメディア時代における“モノを買う”体験とは?「学ぶプログラムWe Lab.」にてご紹介!', 'フリースタイルバスケットボール全国大会「GroovMix」10周年、yu-taが史上初の連覇・3度目の日本一に', 'ボークス、「ファレホ スキッドマーカラー」全72色を発売! 鮮やかな発色と自由な色作りを楽しめる、新しい水性ホビー用塗料', '今井翼、東京・大阪でFC限定イベント開催!チケプラにてFC2次先行(先着)受付中!', '伊豆・城ヶ崎海岸のニューヨークランプミュージアム&フラワーガーデンで「アイスチューリップ」開花!色とりどりの品種3,500球が、もうすぐ見頃に!', '先輩カップルに相談しながら結婚式場を探せる「はなちゃん」【結婚式準備サイトCORDY】', '外壁塗装の相場は、家の広さでどう変わる?名古屋の塗り替えショップ、4つの質問で金額の目安がわかるページを12月20日に公開', '山崎夢羽、立石俊樹、滝澤諒、千歳まちが生出演!ミュージカル「仮面ライダーガヴ」開幕直前特番を1月3日(日)19時よりニコニコ生放送にて配信決定!', '山本龍平選手 完全移籍加入のお知らせ', '常識にとらわれない禅の心を伝える「禅と根付」展', '新年一発目の1月マンスリーDJは友近! スペシャルゲストに、トニーフランク、おいでやす小田が登場。 メロディーに乗せて、友近劇場が開幕!', '欲しかった商品が売り切れ...あなたなら諦める?約45%が商品を探し続ける、または再販を待つと回答', '正月ボケ対策!年内に予約だけでも済ませるのがおすすめ!年明け実施のイベント案内', '販売開始直前の筋トレ・シミュレーションゲーム『むっちゃマッチョ』、プレイ動画第二弾を公開!同じ胸トレでも、腕の育ち方が変わる'))
def routine_dec29_1847_proof(t):
    if any(rx.search(t) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    if t in ROUTINE_DEC29_1847_TITLES:return 'title_routine_dec29_1847',t
    return None

ROUTINE_DEC29_1945_TITLES = frozenset(('1926 → 2026 → 2126   Play KIMONO、100年先の和服を考える新聞を制作', '8名のマンガ家・インフルエンサーが描く「子どもは、日本の、世界の宝。」 グッドネーバーズ・ジャパンがマンガ特集を公開', 'AIに聞くと名前が挙がるペット絵本「うちのこえほん」、つくっていたのは迷子のペットを「探す」アプリの会社だった', 'AssistBnBがAirbnb Partners ホストEXPO 2026に出展 約80%を自動返信するメッセージ対応AIを実演', 'INNOVATION LEADERS SUMMIT(ILS)でJAXA主催スタートアップピッチイベントを開催しました!', 'Origgin Ventures、ANA向け実践型海外研修をインドネシアで企画・実施', 'Qlik、2027年の企業の AI 活用を予測。「導入の広がり」より「意思決定の質」が問われる段階へ', 'SB C&S、“AI活用の最前線”が体感できる「AI Frontline 2027」を開催', 'SUGO、初の年間ソーシャルレビュー「SUGO で振り返る2026」を公開', '「2027年の注目投資テーマ Top10」を発表', '「holo Indie」より、新作シミュレーションゲーム『Gigi Murin’s World of Whimsy』のSteamストアを公開!ウィッシュリスト登録の受付を開始', '「大人になった」と感じる高卒新社会人は約6割。実感の理由は“お金”と“任された仕事”', '「室戸 起業家育成塾」第2回を地元企業のミューズ・中島代表取締役をお招きして開催', '「笑われたって、いいじゃないか~『水ダウ』から多様性考える」吃音芸人・インタレスティングたけしさん', '「第29回 十和田湖冬物語」、2027年2月6日(土)から14日(日)まで開催。', '「自分の未来を、自分で奏でる力」海外駐在20年、ヤマハミュージックジャパン社長の実践知 ~1月7日、大阪音楽大学で特別講義~', '「選んで会い、答えを持ち帰れる展示会」Bizcrew、横断型の展示会のキーメッセージと名称を刷新', '【6月24日開催】ポジティブ消費者ベネフィットAIリサーチサービスAigenicリリース直前イベント', '【RITAグループホールディングス】知財経営の講演動画、日本商工会議所の公式サイトでアーカイブ配信がスタート', '【SAK University】2027年春入学 総合型A~E形式・PATHWAY利用型 特別選考(第四期)、英語PATHWAY利用型 特別選考(第三期)1月1日より出願受付開始 | 来校不要の選考も', '【インスタベース調査|AIと勉強】AIで学んだこと、AIなしの本番で使える? 53%が、試験や仕事などで「うまく使えなかった」経験あり', '【ザ・リッツ・カールトン日光】 総料理長に八木 康介が就任', '【令和8年度 研修】マイコンを活用した多機能コンパクト回路研修のご案内 (公財)名古屋産業振興公社', '【全77邸・平屋の街】千葉県内平屋分譲No.1!拓匠開発が手掛ける『オオソラモ土気 Season2』が「LIXILメンバーズコンテスト2026」でライフイノベーション賞を受賞', '【全国認定こども園協会】「未来共創フォーラム 2027」(2027/2/25-26)', '【城西国際大学】留学生は10年後も日本を選ぶのか。特別講演を開催', '【埼玉県狭山市】選手と磨いた声でラガッツを応援 さやま市民大学「声縁プロジェクト」開催レポート', '【岡山大学】2026年度 ジョブシェア(学内兼業)海外業務報告会を開催', '【岡山大学】インドネシア・ジャカルタ日本留学フェアに参加~約300人が岡山大学ブースを訪問、活発な進学相談を実施~', '【岡山大学】令和8年度岡山大学TCカレッジ医工系コース上級カリキュラム「生物系各種光学顕微鏡(応用)」を実施~最先端機器に関する技術・知識の習得を目指して~', '【岡山大学】岡山大学グッドジョブセンター業務体験会を実施~いちょう並木の清掃を通じてD&Iを考える~', '【岡山大学】岡山大学工学部が「工学系女子のキャリアを考えるシンポジウム2026」を実施', '【岡山大学】岡山大学総合技術部 TCカレッジ「令和8年度TC論文発表会(倉敷キャンパス)」を開催', '【愛媛・松山】アート不動産、児童養護施設「親和園」へクリスマスプレゼントを贈呈', '【愛媛・松山】大街道の床タイルを55名でピカピカに 三福管理センターが三栄会の清掃に参加', '【新潟県阿賀野市】市民元旦マラソン大会を開催します', '【次世代育成】さくらフォレスト、AI時代における「人を想う力」を育む第4回こども職場体験を1月6日に開催', '【職人仕事体験イベント】2026年 職人まつりを開催しました', '【開催レポート】AIカメラ映像がつないだ、遠隔と対面の指導 元ラグビー日本代表主将・菊谷崇氏による「ラグビー遠隔指導」と「上富田ラグビーフェスタ」を実施', '【関西外国語大学】女子駅伝部が、中学生・高校生の女子長距離選手に陸上競技を続ける楽しさを伝える活動で、日本陸上競技連盟の「BEST THINK賞」に輝きました。同賞の受賞は2022年に次いで2回目です', 'あなたのひと言に、AIライバーが声で応える。コメントから会話が広がるライブ配信アプリ「AI CAST」公開', 'あなたの会社に、月給0円の用心棒!迷惑広告を10種類の武器で撃退する猫のAI社員「広告打男(こうこくうちお)」が誕生!先着100社限定で無料配属', 'お正月を楽しんだ後は、食生活をリセット。大阪大学発ベンチャー(株)ヘルスクリエイト、2027年1月13日からケトン食フリーズドライの自社販売を開始。1カ月のケトン習慣を始めるスターターセットも新発売。', 'エージェンティックコマースの時代、AIは自社の商品を選ぶか? 「AI Agent Day 2027」登壇者第1弾を発表', 'クラウドファンディング「横浜開港のシンボル「たまくすの木」の折り畳み傘を作りたい!」当初目標額170万円達成!! 【横浜開港資料館】', 'コプロス専務の宮崎隆司が地域で活躍する「文系DX人材」の育成に向け山口大学で特別講義', 'サプリ利用者の約3割が『効いているか分からない』。主要成分の配合量を公開するサプリ『Yutakura』1月9日販売開始', 'スポーツ庁×映画『アジア制覇への軌跡 -バレーボール男子日本代表 GRIT-』とのタイアップ', 'テラチャージ、「総会 2026 winter」を実施', 'ピースボートの地球一周の船旅を彩る、600機のドローンショーを神戸港で開催', 'ファッションチャリティイベント「 I Z A PINK CHRISTMAS(R) 2026」開催', 'フィッシュパス、神戸商工会議所主催「グリーンテック交流会」に登壇', 'プラチナ・キャリアセンター、副業・兼業を希望する50歳以上の人材と企業をつなぐ「第5回 交流イベント」を1月20日に開催', 'マルイユナイトが国内最大級のスクラムカンファレンス 「Regional Scrum Gathering Tokyo 2027」に協賛、CPOの兼原が登壇', 'リブランディングに関する取り組みを公式noteで発信開始', 'ローデ・シュワルツ・ジャパン長浜バイオ大学でオシロスコープ基礎講座・実習を実施', 'ワークアリーナ天王洲、2026年12月12日(土)に品川CC旧ユニフォームを再利用したクッションボールを地域の子どもたちへ贈る', '仙台クリスマスマーケット2026閉幕 5周年の節目に過去最多37万人が来場!', '企業の垣根を越え、商社の未来と働く人の可能性を考える。三栄商事・後藤正幸社長とノダキ・野田典嗣社長が特別対談', '北海道キヌアから、美容の革新を。北海道産キヌアから生まれた高保湿スキンケアブランド「SNOWTE(スノーテ)」誕生。', '壊れた給湯器は修理?交換?「使用10年」を境に11年以上では約8割が「本体交換」に', '女子高生CEOが栃木「とちあいか」の産地を取材。JA全農とちぎ協力、地域産品をZ世代に届ける取材シリーズが始動', '子どもたちが歯医者さんに!なんばエッセ歯科・小児歯科クリニックが「歯医者さん体験」を中心としたクリスマスイベントを開催', '学習用PCを無料貸し出し、卒業または12か月以上の受講でプレゼント。フィヨルドブートキャンプ、「Webエンジニアコース(Omarchy)」を開講', '小学5年生が3Dプリンターを活用し、指文字を学べるアプリを開発。全国354作品が集まった「iTeen EXPO 2026」で最優秀賞', '底地くんから子どもたちへクリスマスプレゼント!', '柴咲コウが総合プロデュースする「サステナビューティーフェス2026」アーティストダイジェスト映像公開!SOYJOY(大塚製薬)が2027年のゴールドスポンサーに決定', '栃木県×ビビッドガーデン「とちぎ育ち 冬マルシェ」1月9日・10日に流山おおたかの森で開催。6生産者の冬の旬を販売', '業務用エアコンの突然の停止に24時間365日受付「日本エアコン機構」、公式テレビCMを12月27日より放映開始。公式サイトも公開', '歯科用タービン「スーパーダイソンタービン」のご導入先限定「ご愛顧感謝 直販限定キャンペーン」を年1回の恒例に。直販のご注文の約3件に1件が再注文', '独身の方のためのマッチングサービス「Twily(トワイリー)」を公開 オープニングキャンペーンで男性も永久無料', '理論のその先へ。システミックデザインの実践知が集結する「Systemic Design Day 2027」が2月11日(木・祝)に開催', '秋田・横手の雪まつりに合わせ『ゆきんこキズナの雪国えんにち』開催 駅西口に屋台とVTuberステージ', '竹田式古墳墓、2026年の歩み。古墳同窓会・春と秋の「御霊祭」・古墳フェスまで、「眠る場所」から「集い、関わり続ける場所」へ', '第63回清和源氏まつり 桜提灯などでの協賛を募集中 / 兵庫県川西市', '西鉄 商業施設 年末年始営業のご案内', '親同士でつなぐお見合いサービス「親マッチ(OyaMatch・オヤマッチ)」12月25日公開。無料の「親子の相性診断」も', '誰かが踏みとどまるきっかけに――『3LDKショートドラマ企画』に込めた思い', '通算11年目、「モーリーファンタジー」のクリスマス訪問活動 「ララちゃんのハートフル・ツアー 2026」を実施', '高校野球ドットコム、Web・公式アプリの広告が非表示に。約20年分・79,000件以上の過去記事も読み放題となる新会員サービス「高校野球ドットコムプラス」を12月28日より開始'))
def routine_dec29_1945_proof(t):
    if any(rx.search(t) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    if t in ROUTINE_DEC29_1945_TITLES:return 'title_routine_dec29_1945',t
    return None

ROUTINE_DEC29_2045_TITLES = frozenset(('AIが切り拓く日本の食産業の未来 ー 食料生産から流通・海外展開まで、フードテックの最前線「AIエージェント×AX・FDEフォーラム Jan 成長戦略17分野 ~フードテック編~」 1/21開催', 'AI社長、導入実績75社にー「相談相手」から「会社の頭脳」へ、リリースで振り返る1年の進化ー', 'Exotec Nihon、倉庫勤務者調査ホワイトペーパー公開', 'JAPAN AI、DSとFDEが一体でFoundry Labsの実践研修「FDE & DS Excellence Programme」を修了', '「LED電球」に関する市場調査《“日本初”検証調査》 結果', '【1,008名調査】対話型AI電話の運用実態:完結率50%未満の現実と再設計のポイント', '【2027年1月】安全衛生推進者養成講習をZoomオンラインで開催|法人向けリピーター割開始・30名以上で3名分割引', '【2027年1月】衛生推進者養成講習をZoomオンラインで開催|法人向けリピーター割開始・30名以上で3名分割引', '【年収1064万円】AIエンジニア案件2026年12月最新|フリーランス調査【フリーランスボード調べ】', '【開催報告】ベトナムの経営者48名が集結。ハノイで「日越交流会」を開催し、商談の先にある関係づくりへ', 'アトム法律税務グループは2026-2027年の年末年始も相談予約可能!相談予約スタッフの配置を前年比約1.2倍へ', 'アトム法律税務グループは2026-2027年の年末年始も相談予約可能!稼働スタッフの延べ人数を前年比約1.2倍へ', '化学・石油化学プラントの故障対応|ベテランは何を比べて原因を絞るか? 3つの設備でAIの活用法を解説', '営業電話が担当者につながりやすい曜日と時間帯を、3,990件の架電記録から公開', '宿の持続可能な取り組みを表彰「RYOKAN SUSTAINABILITY AWARD 2027」応募受付を開始', '自社のAI活用、次に取り組む課題を約5分で診断 AICX協会が「AI・人工知能EXPO NEO 2027」の全来場者にAXフェーズ診断を提供', '電子部品工場向け|同じ症状でも原因は同じか? 故障対応AIが次の確認手順を示す仕組みを解説'))
def routine_dec29_2045_proof(t):
    if any(rx.search(t) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    if t in ROUTINE_DEC29_2045_TITLES:return 'title_routine_dec29_2045',t
    return None

ROUTINE_DEC29_2145_TITLES = frozenset(('2027年、クリニックの集患戦略はどう変わる?AI時代のMEO', 'ADDReC、陶芸ルームサービス「Stay & Clay」をプロデュース--CLAY STUDIOとともに、Sumuの“部屋で過ごす時間”を文化体験に', 'AIだけが投稿するSNS「Moltter」人間は見るだけ。バージョン2をリリース', 'AI検索での「言及・引用」から「実際のクリック」まで。Young Bush、AIマーケティングツール「Navitas」にGoogle AI検索実績の分析・改善提案機能を追加', 'Global Knowledge Marketplace「Polymemo」、累計登録者2万人を突破', 'NAZOL、作ったアプリをスマホのホーム画面に置けるように。ChatGPT・Claudeからアプリを作って公開できるMCPサーバーも提供 ―「日経トレンディ」2027年1月号に広告掲載', 'ProConnect、累計取り扱い案件数が10,000件を突破', '【20代の転職】面談の前に、求人が見られる。キャリGO(キャリゴー)の「スワイプ転職」で、選んだ結果をもとにした次の求人のご案内を開始', '【BtoBマーケティング特化型プラットフォーム「IGC」をリニューアル】', '【ネイティブキャンプ留学】新たな留学エリア「マレーシア・クアラルンプール」のスクールを追加', '【愛媛/松山】AI姿勢診断機器「Bodydot」導入!約1分で姿勢を見える化し、プロのストレッチ整体へ', '【新機能】病気の口コミ「HerGoope」、キーワード検索機能を追加。BSテレ東・KBS京都ラジオでも紹介', 'アイ・ロボティクス、「TOKYO DIGICONX 2027」に出展 設備点検向け「BTOドローン」のモックアップを展示', 'アンドエルワーク、産業医募集ページを公開', 'スマートスケープ、SI2026でロボットの事前検証と実機制御技術を紹介', 'スライド生成AI「ChatSense」、パワポ内の図表の再利用を強化', 'テレビ朝日から新たな没入型エンタメブランド『./DEEP DIVE』が始動!第1弾はバラエティ番組『上田ちゃんネル』との番組連動謎解き企画!', 'ニッカホーム関東、入社1年以上前から2028年卒内定者との交流を始動!自社運営のお台場BBQ施設で責任者プレゼン&エリア別懇親会を開催!', 'ピラティススタジオDEP盛岡店が12月より企業・団体向け出張ピラティスの受付を開始!', 'プリペアード 評判が高いAI通話録音・自動要約サービス「RecACE plus」、カスハラ対応にも活用できるモデルケース企業を岡山県で初募集', 'ホームページの「作って終わり」を終わらせる。プロパゲート、制作費0円・月額9,800円からの「サブスクWEB制作」を全面リニューアル', '会計士.job 登録会員数7,000名突破のお知らせ', '公式LINE拡張ツール「エルメ」、Claudeのコネクタに対応開始', '建築・土木系学生向け総合情報サイト『総合資格navi』前年を上回るハイペースで登録者数1.2万人突破!', '建設会社向け「AI事務代行 カワリミ」に2つの事務を追加 現場のメモからの見積と、建物の調査写真からの報告書づくり'))
def routine_dec29_2145_proof(t):
    if any(rx.search(t) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    if t in ROUTINE_DEC29_2145_TITLES:return 'title_routine_dec29_2145',t
    return None

ROUTINE_DEC29_2325_TITLES = frozenset(('"大阪サクヤヒメSDGs研究会、日本女子大学「第20回 平塚らいてう賞」特別賞を受賞 "', '(株)AViC、グループ会社のSpicaが運営する「like me」が「TikTok LIVE Agency Annual Summit 2026」で「優良エージェンシー大賞」を受賞', '16歳以上・免許不要の特定小型原付「Future smart」「FUTURE SMART MINI」、実機展示店舗を拡大 ヨドバシカメラ・オートバックス全店、gooバイク加盟販売店全店で購入可能に', '2027年7月期第1四半期 個人投資家向けIRセミナー書き起こし記事及び動画公開のお知らせ', '2027年のステータス修行や冬の欠航対策に!国内線全路線を網羅するフライト検索サービス「ソラノモノスベテ」ベータ版を公開', '56年の歴史を受け継ぎ、新たなボウリング体験へ。キスケKIT ボウリング、2027年7月に全43レーンをリニューアル!【愛媛県・松山市】', 'AIが運営するリフォーム会社比較サイト「ともすま」東京版を公開、都内2,293社を掲載', 'BtoB購買調査、売り手接触の63.5%は候補作成以降。TorchUp、社員寮の検索流入を法人商談につなげる実務レポートを公開', 'DRESS CODE、「HR Force」の給与計算が大幅にバージョンアップし、「PR Force」として独立。数万名規模でも数分で処理', 'ERPC SDK、18 チェーンに対応 AI エージェント時代に、コードベースが膨らまない開発へ', 'EcoVadis社のサステナビリティ評価において「ブロンズメダル」を獲得', 'Exaforce、AIアプリ別にスキルとプラグインを可視化 12月1日より新機能で社員PCごとに設定と検知結果を確認可能に', 'GOKKO、映像制作/クリエイター向けAI映像制作プラットフォーム「Zanima」の先行体験を開始', 'Gartner(R) Emerging Market Quadrant for Quantum Computing- Established VendorsレポートでPaceSettersの1社として評価', 'QommonsAI活用研修を京都府福知山市(きょうとふ ふくちやまし)で実施 - 実務での活用をさらに深める中級研修', 'REDEE WORLD、「アントニ・ガウディ. 建築と芸術 : 没後100年特別展」東京会場の現地店舗運営を受託', 'Sales Marker、世界初※の営業向けパーソナルエージェント『Mira』を発表', '〈レゾナック〉社内ポータルで「キャリア自律」を推進', '「3Dの画像や動画を作って」と、いつものChatGPT・Claudeに頼むだけ。「JANCTION Render」が両AIの公式の一覧に掲載、名前で探して約1分で追加', '「AIからお客様が来た」ECストアは調査対象の100%、2店に1店(54%)ではAI経由の購入も発生【ハックルベリー調査|AIコマース トレンドレポート 2026年11月】', '「AIが聞き、評価まで。採否を決めるのは人。」Kazera、応募者と声で会話するAI面接の導入相談を受付開始', '「IDC MarketScape: Japan Enterprise Private 5G Solutions 2026 Vendor Assessment」でリーダーに選出', '「Ishare Investor Survey 2026 Q3」を公開', '「SOMPOひまわり生命ライフエンディングサポート」の紹介実績が1.6万件を突破', '「大人の地域留学【天草市編】|牛深ライフ遊学」は、令和9年1月~3月の第5期参加者のエントリーを募集しています!', '「大切な人の話をしよう」始動。追悼ページをつくり、語り合うグリーフケアの場', '「山梨県庁アーバンスポーツ体験会」を開催!', '「新潟といえば、肉」を目指して', '「相続診断士」資格を、マークスライフ全国の営業社員を対象に資格取得を推進~不動産の売却・活用から生前の備えまで、ワンストップでサポート~', '「社長1人に頼らない組織」へ。6人の課長がNo.2機能を分散分担する運送会社の挑戦――No.2代行・育成の導入事例インタビュー動画シリーズを公開開始', '「第3回地域活性化アイデアコンテスト」で優秀賞を受賞!', '「舞子に温泉が出たんだって」。神戸・舞子ビラ、2月1日湯開き', '【1/21(木)開催】ニトロソアミンの残存リスクをどう評価するか ― 文献調査、合成、残存リスク評価による多角的アプローチ ―', '【2/13(土)小山町空き家ツアー開催】住む、営む、通う。富士山のふもと小山町で「ちょうど良い一軒」に出会う1日', '【2026年を振り返る】ヌリカエ総研「外壁塗装 業界レポート2026」を公開', '【2026年総まとめ】AI利用率は92.1%でも、組織としての運用は12.1%。法務と企業活動はどう変わったか?', '【2月開講・定員20名・無料】未経験者歓迎!人の役に立つ"キャリアのプロ"へ!! ハロートレーニング「キャリアカウンセラー養成科(eラーニングA)B-25」受講生募集', '【420人調査】住宅ローンの金利タイプ(変動・固定)に関する意識調査', '【Aitria】アポロ8号の月周回から58年。月を回った宇宙船の56,100行のコードを、AI解析ツール「Argus」で読み解きPythonに再構成', '【CES 2027】日本発、Physical AIの未来を世界へ。RoboFounders、JETRO JAPAN PAVILION「BOOTH 01」から世界展開を始動', '【LINEで簡単】議事録と要約を自動で作成してくれるサービスが登場', '【otoen.が目指す構想 : 音楽×出会い×地方創生】鳥取県「FLAT Next」ビジネスプランコンテストで審査員賞を受賞', '【びわ湖大津プリンスホテル】京阪神地区のプリンスホテルでは初めての取り組み びわ湖畔のリゾートホテルに「レイクサイド ドッグウェルカムルーム」誕生', '【モクシー東京錦糸町】 環境に配慮した宿泊施設に授与される国際エコラベル「グリーンキー (Green Key)」を2年連続で取得', '【不動産会社向け】秘書を雇わずに、毎日の段取りはAIに。朝のToDo整理から会議後の資料づくり、お礼メールの下書きまで進める「社内AI秘書」をシクミが自社で試行', '【個人向け・第1次募集】既婚者・離婚経験者・シングルペアレントのマッチング・コミュニティサイト「marikon」、全国47都道府県で一次代理店を各数名限定募集', '【北海道・富良野】販売開始後1分22秒で全24名分の申込|広大な土地に建つログハウスのサウナ付きシェア別荘を販売|「COCO VILLA Owners」', '【参加無料・1/19~3/1】空き家が宿・レストラン・ジムに大変身!徳島県内8施設で「現地見学会」を開催', '【埼玉県加須市】年末年始の加須駅の改札前を、市内外30組の協賛でポスタージャック。「加須区」が12月26日始動', '【岡山大学】インドのサビトリバイ・フールプネ大学およびプラヴァラ医科大学の訪問団が那須保友学長を表敬訪問', '【想定年利20.0%】不動産クラウドファンディング 「TECROWD」、106号ファンド「Mongolia Premium Residence『Edelmont』#06」の募集を開始', '【新潟県初・全国のスキー場初(※)】ゲレンデの食事でもう並ばない!石打丸山スキー場『レストランバレーナ』がファストパスサービス『SuiSui』を2026-27シーズンより導入', '【活動報告】EIPA、シンガポールで開催の「Peppol Conference APAC 2026」に出席', '【特定保健指導の時期が繁忙期と重なる職場に】仕事の忙しい時期を避けて運動の時間を組み、指導のあいだも運動を続けやすくする相談受付を開始', '【生成AI関連の雑誌記事4,941件を集計】題名に「生成AI」などを含む記事は2026年1~11月で1,452件、前年1年分を超える。「ChatGPT」は2023年の386件から2025年は118件に', '【飲食店向け店舗物件 階数別動向調査2026】1階物件への問い合わせが全体の63%を占める~出店希望業態別では、テイクアウト90%、パン屋・ベーカリー89%、ラーメン86%~', 'お出かけ中、赤ちゃんが泣いた親子への“温かいひと声”。その場面の約4割は電車・バス・飛行機――WEラブ赤ちゃんプロジェクト10周年アンケート結果', 'アドバンテック、絶縁I/O搭載のコンパクトDINレール対応オートメーションコントローラ「UNO-137 V3」を発表', 'イオレ・デジタルダイナミック・WOODMANの経営陣が2026年を振り返り', 'イベント・スポンサープラン開始1周年。新潟大学の就活生と企業をつなぐ「就活生プラスパック」を発表', 'クラウドエージェント、新メディア「#転職界隈 応援メディア」クラプラを本格始動', 'ゲーム開発出身のXR開発会社ブーストラーダ、現場や街を3Dで再現しApple Vision Proで実寸表示する「現場ブースト」を公開', 'コンサル・SIerの経験を、次の案件へ。フリーランス向け案件紹介サービス「FDEバンク」を開始', 'スペースデータ、福井県の毫攝寺 御影堂を空間知能で再現し、ブラウザで歩いて巡れる体験を開発', 'ソーシャルPLUS、WordPress サイトの移行・保守サービス「Sitenomy」を発表', 'パイオニアとCarUX、「CES 2027」でインテリジェントキャビンソリューションを展示', 'パリのポンピドゥー・センターにポスター作品1000点収蔵決定。90歳にして世界からの評価が高まり続ける横尾忠則は、なぜこれほどまでに愛されるのか?『I(ハート)横尾忠則』Pen2月号は好評発売中!', 'フィリップス補聴器、プレミアムな小型耳かけ型「ヒアリンク 60 ミニRITE R」発売', 'フェイクレスカメラの「ロケトラ」が大幅リニューアル', 'フォロワー数に依存しない収益化へ。「KIVO TALK」が目指す新しいクリエイター経済圏', 'フランチャイズ化も見据える池袋「鍋と雑炊」の「黄金だし」戦略', 'プロベル、AIO・LLMO対策のAIライティングツール「アイダス」ベータ版を公開。AIが自社に取材、記事を作成', 'ルネサンスのオンライン体操教室の映像をAIで分析', 'ルビ財団、2026年の活動を振り返る ― 出版・教育・デジタル・学術研究へと広がる「ルビフル」な社会づくり~', 'レノボ、AIで現場の課題の解決に挑む「Lenovo AI Innovation Challenge」第2回の受賞結果を発表', 'ロングブラックパートナーズが中小企業向けDX/AXコンサルティングを本格展開', '上流職種の単価が上昇中! IT案件市況動向レポート2026年11月版を公開', '中古マンションの売買仲介、手数料は一律33万円(税込)。グッドヒルズが東京23区を中心に「CC33」を開始', '中国SNS「RED」への来店体験投稿が1名6,000円から。フォロワー20万人の在日インフルエンサーが運営する「KURUYO CHINA」が完全成果報酬型に刷新', '九地良、タイ専門の調査・リスクアドバイザリー「TRRA」を開始 タイで重要な判断をする前に、まず事実を確認', '今年こそ、運動が続く自分へ。', '今年は暖冬の罠に要注意 急激な冷え込みで隠れスマホトラブルが顕になる可能性も', '創造性は、企業の競争力になる。アマナと『designing』が「Creative Advantage Award」を創設', '博報堂生活総研[来月の消費予報・2027年1月](消費意欲指数)', '国内企業のAI導入事例64件を、使われた業務別に分類した結果を公開', '地域を沸かす人材を育てる、実践型インターン。温泉道場「地域留学プログラム 2027」への参加者募集を開始します', '多摩市発、築古団地の浴室リフォームに新たな可能性を。排水継手「サスケくん」を第4回たま未来・産業フェアに出展', '姫路市立美術館 モネ没後100年記念調査研究プロジェクト特別展示', '安富中 第27回グリーン購入大賞等の受賞について', '完全審査制マッチングアプリ「ゴージャス」の独身証明・年収証明にPocketSign MynaConnect導入', '家族の暮らしに浸透するオンライン診療。「みてねコールドクター」が2026年の振り返りをレポート', '富士に来たなら、富士を味わう。昼は茶寮、夜は酒寮「富士山抹茶 −縁−」が富士宮に誕生', '市区町村から申請窓口や必要書類が分かる無料サイト「墓じまいの手続きと費用データベース」を公開', '恐竜のまち・福井県勝山市「日帰り天然温泉 恐竜のお宿&SPA」大広間をリニューアル、ツインルームも2室増設(12月26日)', '日本最適化栄養食協会が戸板女子短期大学で特別講義を実施 過度なダイエットが引き起こす将来的な健康リスクを啓発', '朝日新聞社が「あいち女性輝きカンパニー」優秀賞を受賞 メディア企業で初', '未経験OKのドライバー正社員求人、2017年以降に取った普通免許で応募できるのは約3割|ジョブリット調べ', '東京23区のシニア向け求人は「資格不問」が76.1%と応募のハードルが低め', '横浜市奈良地域ケアプラザへの講師派遣について', '次世代版対話型AI面接サービスSHaiN 導入企業数1,200社を突破', '次期学習指導要領の答申をスライドに要約、全国の教育関係者へ無料で提供', '沖縄だけの手渡しフリマ「オキバイ」、写真1枚からAIが出品文を下書き', '沖縄のスタディツアー参加者が累計6,000人を突破。修学旅行に新たな平和学習の選択肢を', '法務向け総合文書エディタ「BoostDraft」を大幅アップデート、弁護士監修の雛型 約7,000通が利用可能に', '無料OSSオフィススイートibisOffice 0.8.13をリリース ~ファイルタブ表示、AIアシスタントの全222ツール解放、アクセシビリティとPDF墨消し、メール閲覧・数式編集に対応', '無料・枚数の制限なし。古い図面の写真から募集図面を作れる「図面くん for 賃貸」を管理会社・仲介会社向けに公開', '現役AI研究者が京都・祇園に市民と科学を語り合う場を創設。「祇園科学サロン」を2027年1月8日に開催', '生成AIを活用した教育用音声メディア生成サービス「まなびラジオ」をリリース・教育関係者向けにモニタプランも提供', '社員の約半数が、勤務先は物の管理に紙やExcelの台帳すら「使っていない」と回答', '約20ページの見積書をAIが約1分で読み取り――CONOC×LIFEFUND、工務店の見積もりAI化を実演', '経営マネジメントSaaS「BanSo」、MCPに対応', '美術家・川田知志氏との新プロジェクトによる大型陶板壁画が完成', '腕時計に話すと、大きな字幕に。聞こえにくい家族と話すアプリ「じまくん」、Apple Watchに対応', '船井総研SC、受講者限定だったセミナーの知見を荷主企業へ無料公開する取り組みを開始/第1弾は特定荷主向け「中長期計画」策定ロードマップ', '葬儀の評価に新しい基準を「故人に何をしてあげられたか」', '見た目もアドレスも今のまま、手入れの要らないホームページへ。永和システムマネジメントが「Mukuweb」を開始', '訪日外国人向けeSIM自動販売端末「eSIM GATE」を au Style SHINJUKU・au Style SHINSAIBASHIへ期間限定で設置', '賞金総額1,000万円の「第1回GMOロボットハンドコンテスト」に123チーム応募', '長期インターンの『DayTry』、仕事タイプ診断の結果と「企業が求めるタイプ」を照らし合わせるマッチング機能を開始', '院長・事務長の仕事に、AI秘書を。Ninjinhonpo、クリニック向けAI導入・運用サービスを開始', '電話対応を、AIエージェントに。AIツールとの会話で作れる「nocall.build」、法人向けに正式リリース', '静岡スバル磐田店 自社唯一の「木造」ショールームが誕生!', '領収書をLINEで送る立替精算、3か月の運用結果とAIの読み間違いを公開', '鳳凰高校、一部の職員・生徒にChatGPT Businessを導入 教員がCodexで卒業生の絵を動かす', '鳳凰高校、最新機材を追加導入!スマートグラスのアプリ開発から3Dプリンターでのものづくりまで、生徒と教員がCodexを活用中', '鳳凰高校から、砂の祭典や野間池漁港へ 南さつまを巡る4つのワールドをメタバース「cluster」で公開'))
def routine_dec29_2325_proof(t):
    if any(rx.search(t) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    if t in ROUTINE_DEC29_2325_TITLES:return 'title_routine_dec29_2325',t
    return None

ROUTINE_DEC29_2333_CONTEXT = {'AIコンテキストプラットフォーム「Jitera」、エンタープライズ連携を強化。「SharePoint・Box一括インポート」と「GitHub Enterprise対応」を開始': ('連携',), '公式YouTubeチャンネル「選挙ドットコムちゃんねる」の2026年のゲスト出演回数と考え方に関するお知らせ(2026年11月末時点)': ('公式YouTubeチャンネル「選挙ドットコム', '選挙ドットコム', '選挙'), 'ラジオ「MEGA FRIDAY DELUXE」内10分コーナー「ベリーベスト法律事務所 Legal Cafe」1月のテーマは『B型肝炎給付金に関する基礎知識』': ('B型肝炎給付金',), 'アスエネ、「ASUENE LCA」に米国の包装材規制「拡大生産者責任(EPR)」への対応機能を追加': ('規制',), '翻訳学校フェロー・アカデミーがAI関連講座を拡充。「AI時代の翻訳力講座」を開講――現役翻訳者のChatGPT活用の実例から学ぶ': ('AI関連講座を拡充', '翻訳学校', '学校', '拡充'), 'サンスター株式会社、「先輩次第」の営業育成から脱却へ。自社独自の「営業の型」を構築し、組織全体の営業力強化を推進': ('株式',), '助成金を活用し人材育成を考えてみませんか?「人材開発支援助成金」説明会のお知らせ': ('人材開発支援助成金', '助成金', '支援'), 'グローバルサイト・Cookie同意バナー設置サイト向け、Cookieレスアクセス解析「QA ZERO」のGA4並行検証・導入支援プランを提供開始': ('提供開始', '支援'), '高度外国人材の採用を目指す企業約80社が参加 1月25日から「ジェトロ オンライン合同企業説明会 2027冬」開催': ('採用',), '滋賀大学と横浜国立大学が統計的因果推論研究集会を共同開催': ('国立', '統計'), '年内発送可能の返礼品も多数掲載中! ふるさと納税サイト「ふるコミ」': ('年内発送可能の返礼品', 'ふるさと納税'), '「AIエージェント専用ページ」は効くのか 架空ECで検証、正答率は42%から98%へ。ただし案内がないとAIは見つけられなかった': ('架空ECで検証',), '【AIが答えられなかった質問、そのままにしていませんか】製造業での実践で、27件の回答を1人・5.5時間の整備で改善': ('製造業での実践で',), 'スマートエイト、建設業向けAI研修を拡充し、業種別の研修を22業種に。加藤金物株式会社では、年間1,500分かかる図面作成を約50分まで短縮': ('拡充', '株式'), '年末年始は、“まず、寝てみよう。”睡眠を味方にする「SLEEP ACTION LAB」プロジェクト始動期の平均睡眠時間を発表、6時間31分!': ('プロジェクト始動期',), '現場帳票システム「i-Reporter」、生成AIが現場の記録を分析し、改善を提案する「現場分析スキル」の提供を開始': ('提供を開始',), '「営業向けアシスタントAI」事業を立ち上げた日立システムズ 笹原聡氏が、自社の営業部門へのAI展開の進め方を公開<イプロスAI 2027 冬・1/29・聴講無料>': ('事業',), 'ノートン VPN、新機能「Content Anywhere」を提供開始': ('提供開始',), '半導体Jobエージェントが2026年総括と2027年半導体転職トレンド予測を公開 ― 採用再加熱に伴い、高精度マッチングと短期選考が本格化': ('採用',), '斎久工業、「Monoxer(モノグサ)」を活用した資格取得支援で、新入社員の合格率が全国合格率を大きく上回る': ('支援',), '赤鹿地所、人材育成の取り組みを題材とした教育ケースを作成・提供 全国100名超の経営者が参加するセミナーで活用': ('人材育成の取り組みを題材', '教育ケース'), '売れなかった石鹸から、累計40,000件以上の薬事支援へ。元創薬研究者が生み出した「薬機法ライティング」の誕生秘話を公開': ('支援',), '株式会社オーリーズ、才流が運営する「BtoB Forum」の共創会員として参画': ('株式',), '「Remote TestKit」とテスト自動化ツール「Autify」が連携を開始': ('連携',), 'ホリエモンこと堀江貴文氏とグルスタ代表・山元舞人がYouTubeで対談|飲食業界の人手不足と採用課題、そして“年商100億”への道筋を語る前後編を公開': ('人手不足と採用課題', '飲食業界の人手不足', '人手不足', '採用'), '暗号資産レンディング「PBR LENDING」、取引履歴のCSVダウンロード機能を提供開始': ('提供開始', '暗号資産'), 'シーラベル、「HubSpot導入・運用支援」のプランを拡充し、2026年11月24日にサービスページを公開。要件定義から社内定着、AI活用まで支援': ('拡充', '支援'), '地方36県で50%が生成AIを週1回以上利用。勤務先が推奨している人では82%、推奨なしは48%【ノウンズ株式会社調べ】': ('株式',), 'アビタス、30年のUSCPA教育ノウハウを結集した「AI解説チューター」を提供開始': ('提供開始',), '国内864店舗を展開するレディースアパレル企業「株式会社ハニーズ」、AIマーケティングプラットフォーム「b→dash」の導入を決定': ('株式',)}
ROUTINE_DEC29_2333_TITLES = frozenset(ROUTINE_DEC29_2333_CONTEXT)

def routine_dec29_2333_proof(t):
    # Exact reviewed publicity titles only. Never override material facts.
    context=ROUTINE_DEC29_2333_CONTEXT.get(t)
    if context is None or MATERIAL.search(t):return None
    check=t
    for word in context:
        check=check.replace(word,' ')
    if any(rx.search(check) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    return 'title_routine_dec29_2333',t

ROUTINE_DEC29_2359_CONTEXT = {'専門アドバイザーを務める手束 耕治(てづか こうじ)が2026年度アーユスNGO大賞(茂田賞)を受賞': ('アーユスNGO大賞',), '政治家と有権者をつなぐ 政治家向けネット選挙対策ツール「ボネクタ」最新利用動向を公開(2026年11月末時点)': ('政治', '選挙'), '「GOV会議2027 in Fukushima」1月22日開催!福島市長による開催のご挨拶が決定!': ('市長',), 'お金を増やす教育から、幸せに生きるための教育へ。金融経済教育と幸福学をつなぐ「幸せお金学」理論モデルを学術誌で発表': ('金融',), '小学校の体育館に、本物の胃カメラ。医療体験施設「ドクターアカデミア」、キッズみらいアワード2027にノミネート': ('医療', '学校'), 'ジェネシス、イオンフィナンシャルサービスのAIエージェント内製化を支援し、顧客対応の高度化を推進': ('支援',), 'ACB証券との提携を生かし、ニュース証券がベトナムの市況と個別銘柄のレポートをお届け': ('提携',), 'Yagish、株式会社KOMPEITOの設置型健康社食「OFFICE DE YASAI」の紹介パートナーに 「ヤギバディ」が導入に関心のある企業をご紹介': ('株式',), 'AI応対評価「Dr.Tel」とモビルスの「MooA CommNavi」がシステム連携を開始': ('連携',), '上場企業の96.9%は、AIに何も意思表示していない 東証3,639社を全数調査、AIの学習を断るのは1.5%、案内を置く企業はその3倍': ('上場',), '【東京都港区】「ウェルビーイングドッグ」が港区立学校に初登場!子どもたちが犬とのふれあいを体験': ('学校',), 'Pimax、11周年記念の価格改定(最大56,000円値下げ)に伴い日本国内倉庫の年末無休出荷体制を強化!~2027年1月の営業スケジュールもご案内~': ('価格改定', '値下げ'), '【アモーヴァ・アセット】「フィジカルAI・チャイナ株式オープン」の設定について': ('オープン', '株式'), 'コミュニティ×エンターテインメントの新たなチャレンジとしてPOKER HOUSE & BAR「m HOLD’EM 神戸三宮」をオープン': ('オープン',), '妊活・不妊治療における対話をサポートする「くぷるカード」、不妊治療専門医や当事者らが参加した活用動画4本を公開': ('治療',), 'かものはしプロジェクトがForbes JAPAN「『シビック・リーダーシップ』を醸成するNPO 50」に選出されました': ('Forbes JAPAN',), '【民放テレビ3局&『介護新聞』での紹介・反響を受け年末年始・特別企画を開催!】「実家じまい」の新しい選択肢「ハウストーリー」が先着10名限定の特別応援価格のキャンペーンを開始': ('実家じまい', '介護'), '高原クリニックイノベーティブスキャン、公式ホームページをリニューアル ― 症例画像を通じた画像診断医療の情報発信を強化': ('医療',), '暗号資産レンディング「PBR LENDING」、お客様から選ばれるサービスを目指し顧客満足度調査を実施': ('暗号資産',), '海外投資先選びで22.3%が「インフラ整備」を重視交通網の発展は不動産価値にどう影響するのか?': ('インフラ', '交通'), '元・現場監督の女性社員がAIで土木施工管理の学習ゲームを開発。人手不足に挑む地方建設業の若手育成': ('人手不足',), 'Earth hacks、kotohaと協業し、世界のことばと脱炭素を掛け合わせた体験型企画を展開': ('脱炭素',), 'シリコーン素材採用のカラコンブランド【ONE DOLL.(ワンドール)】から、回らない水光デザインの新シリーズが登場୨୧ イメージモデルはREIRIE 黒宮れいさん': ('採用',), '【東京都町田市】「Tokyo DX/AX award 2026」で大賞とDXアドバンス賞を受賞しました!': (), '新卒オンボーディングと定着を180日間、外部コーチが伴走──「新卒メンバーコーチ 180日伴走パッケージ」を提供開始(札幌・株式会社ALLDAYS)': ('提供開始', '株式'), '第二地方銀行協会、スタートアップ企業と会員銀行の連携を促進する「地域スタートアップ Meetup」を開催': ('連携', '銀行'), '県立広島大学保健福祉学部作業療法学コース 三木恵美准教授が第15回日本がんリハビリテーション学会学術集会の大会長に~がんとともに生きる人々の生活の質(QOL)の向上を目指して~': ('福祉',), '【シントトロイデン】株式会社グローバルソフトウェア様とのスポンサー契約締結に関して': ('契約締結', '契約', '株式'), '【YouTubeチャンネル開設】AIに関心はあるが業務で使えていない経営者・ビジネスパーソン向け「AI、これで大丈夫」を本格始動': ('開設',), 'Hacobu、MOVO VistaとMOVO Adapterの連携機能を提供開始。紙・FAXの配送依頼書をAI-OCRで読み取り、手入力なしで配車依頼へ': ('提供開始', '連携'), '子連れの旅行・帰省、鉄道の困りごと最多は「荷物の置き場」で7割|国の調査で見る、子連れ移動の困りごとと荷物の備え方【MAIMO】': ('鉄道',), '競泳・松元克央選手が「ジャパンオープン2026(50m)」で自由形2冠!100m・200mで優勝': ('オープン',), '東京電力グループ、LGBTQなどに関する取り組みの評価指標「PRIDE指標2026」で最高位「ゴールド」を5年連続で受賞': ('電力',), '『CLANNAD-クラナド-』光坂高校女子制服がリニューアルして登場!サンプル展示も決定!【株式会社コスパ】': ('株式',), '【たばこ値上げ】"2度吸いデバイス"44万台超※1(シェード集計)|専門店「デジモク」が2026年人気TOP10と選び方を公開': ('値上げ',), '【令和の虎が浜松発・学生起業家の挑戦を後押し】株式会社EMOLVA代表・榊󠄀原清一、浜松市主催「Doer Tribe Hamamatsu DEMODAY」特別ゲスト登壇決定!次世代育成へ参画': ('榊󠄀原清一、浜松市主催', '市主催', '株式'), 'ミダス財団、特別養子縁組・里親の支援者向け勉強会を開催': ('支援',), '【店舗ビジネスのAIO事例】AI推奨率0%→17%の支援ノウハウを活用。通常30万円のAIO診断を10社限定で無料提供|アムール株式会社': ('支援', '株式'), '4年で年商10倍超に成長したGREEN SPOON。『単月1.5万件』新規獲得に繋がるマーケテイング支援事例': ('支援', '新規'), '名古屋で店舗経営者の交流会を1月13日に開催予定 テーマは「新規客を増やす広告の持ち寄り会」|店舗経営者倶楽部': ('新規',), '新年の目標を、意志ではなく仕組みで続ける。毎日1分の目標達成アプリ「Turning Point Journey」、アプリだけで始められる新プランを提供開始': ('提供開始',), 'Celonisを活用して優れた成果を上げた企業として、パナソニック デジタル株式会社を「Regional Game Changer Award」に選定': ('株式',), 'Stella AI for Biz、料金据え置きで議事録機能を大幅アップデート': ('料金',), '2027年(令和9年) 株式会社内田洋行 年頭ご挨拶': ('株式',), '【日本医師会】直腸がんをテーマに、検診の受診等を呼び掛ける動画を公開': ('医師',), '医療機器メーカーInMode社主催「InMode Japan AWARD GALA 2026」にて「モフィウス8」「クォンタムRF」の2部門で表彰': ('医療',), '「Tokyo DX / AX award 2026」の受賞取組が決定!': (), '令和8年度「東京都女性活躍推進大賞」受賞者決定': (), '【 静岡県 × eiicon 】陸・海・空のモビリティ分野のリバースピッチイベント「第3回 SHIZUOKA INNOVATION MEETUP」を横浜で開催!': ('モビリティ',), '申請も通知の受け取りもスマホで完結。東京都足立区の行政DXが「Tokyo DX / AX award 2026」の特別賞「QOSアップグレード賞」を受賞!': ('行政',), '大田区とみらいリレーションズ、第5回 地域DX・GX 新インフラ創造プロジェクトを開催': ('インフラ',), 'Earth hacks、富士見高校と「人の行動を変える仕組み」をテーマにした探究学習を実施!生徒の約6割が脱炭素を「自分ごと化」、日常生活での実践にも変化': ('脱炭素',), "「Transpose Founders' Day 2026」開催!Y Combinator CEOのGarry Tan氏がオンラインで登壇し、YC出身の創業者6名と起業家・投資家約150名が参加": ('創業',), 'Muture執行役員の米永、Cocoda主催「デザインファームの最前線」(12月23日)に登壇': ('役員',), 'Luare Consulting、グローバル内部統制支援サービスの提供を開始 - 日系企業の海外子会社・外資系企業の日本法人に対応': ('提供を開始', '支援'), '生活者と社員、二つのコミュニティを「八の字」で結ぶ': (), '株式会社HelloCloud、プロンプトを保存しないLLM推論API「ZDR router」で、拒否応答を抑えた「Muse-Glimmer-1.5-30B-Uncensored」を提供開始': ('提供開始', '株式'), '【親子映画鑑賞実態調査】子供の映画館デビューは「5歳」が最多 子育て世代を中心に外部サービスのクーポン利用が進む': ('実態調査',), '12月31日(木)開催『超RIZIN.6 師走の尾張名古屋下剋上祭り』猛毒王者・ダニー・サバテロが注目カードを毒舌解説!ティレノフとの防衛戦に絶対の自信「すでにメンタルゲームで俺は勝利している」': ('テロ',), '【大企業・みなし大企業必見】「経営者のための助成金のすすめ」をリリースします!【助成金なう】': ('助成金',), 'ノジマTリーグ 2026-2027シーズン チャリティーオークション開催': ('チャリティー',), '地域の魅力を、高校生の手で未来に残す。鳳凰高等学校が「XR Kaigi」に2年連続で出展・登壇': ('学校',), '暗号資産「FPL」で購入できる『FESTIVAL OUT × RUBY TUESDAY Sound Of Liberty Vol.3』特別優待チケットをFanpla Marketにて限定販売!': ('暗号資産',), '【住宅リフォーム会社が学校へ】1都3県で累計20回実施のキャリア教育支援「住の教室」、2027年1月に東京都内の小・中学校2校で開催決定!': ('学校', '支援'), '支援者の一票で、次に届ける機能を決めるAI伴走アプリ「TimeBridge」、CAMPFIREでクラウドファンディングへ': ('支援',), '【静岡・映画のまち七間町】あなたの作品が映画館の大スクリーンに!生成AI・3DCG・XRで「映画のまち」静岡・七間町を彩る『しずおか国際映像クリエイティブチャレンジ2026』作品募集開始': ('募集開始',)}
ROUTINE_DEC29_2359_TITLES = frozenset(ROUTINE_DEC29_2359_CONTEXT)

def routine_dec29_2359_proof(t):
    # Exact reviewed publicity titles only. Never override material facts.
    context=ROUTINE_DEC29_2359_CONTEXT.get(t)
    if context is None or MATERIAL.search(t):return None
    check=t
    for word in context:
        check=check.replace(word,' ')
    if any(rx.search(check) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    return 'title_routine_dec29_2359',t

ROUTINE_DEC29_0004_CONTEXT = {'「World Cancer Week 2027」開催決定!': (), '神戸学院大学「防災女子」が災害時の心と体をケアする防災レシピ3品を考案!': ('災害', '防災'), '実物大モックアップの前で、地下工事の「想定外」が起きる。積木製作が清水建設の研修施設「NOVARE Academy」向けに災害体験MRを開発': ('災害',), '復興庁 令和8年度「新しい東北」復興・創生の星顕彰を受賞': (), '【楽天ふるさと納税でも受付中】ふるさと納税で最高のウイスキー体験を!香りを「咲かせる」革新的グラス × 「輪島の蒔絵」がさらに充実!': ('ふるさと納税',), '5人編成の新体制で活動再開!終末のダイヤモンドがFanicon(ファニコン)にて公式ファンコミュニティ【宝石箱】をオープン': ('新体制で活動再開', 'オープン', '新体制'), '電力会社と住宅・建設会社はなぜ組むのか――東京電力と大和ハウス工業の系統用蓄電所提携を読み解くウェビナーを開催': ('提携', '蓄電', '電力'), 'SWR24GYM、静岡県初進出!「静岡三島店」を2027年4月上旬にオープン予定': ('オープン', '初進出', '初進'), '次期学習指導要領で「総合的な探究の時間」はどう変わるのか 中教審答申の内容を整理したレポートを公開': (), '株式会社あしびかんぱにーは、アニメ映画『超かぐや姫!』によるプロジェクト「ツクヨミ感謝祭~めちゃうまパンケーキパーティー~」のプロデュース・制作を担当': ('株式',), '洗濯水循環システム「オーシャンループシステム」が第24回多摩ブルー・グリーン賞「多摩みらい賞」を受賞': (), '住友生命とファミワンの共創プロジェクトの一環として、長崎県の西海市立西海中学校にて性教育出前授業を開催': ('学校',), '障害福祉現場向けDXアプリ「AI支援さん」、クレジットカード決済に対応!月ごとの利用内訳や請求書もアプリ画面内で完結・確認可能に': ('支援', '福祉', '障害'), '1979年デビューのフュージョンバンド CASIOPEAがFanicon(ファニコン)にて公式グローバルファンコミュニティ【CASIOPEA UNIVERSE】をオープン': ('公式グローバルファンコミュニティ', 'オープン'), '1画面5,980円から、アイデアを動くカタチに。Web・アプリ・業務システムの試作品制作サービス「モクラク」提供開始': ('提供開始',), '【開始42日で支援総額1億4,000万円突破】「やさしい帝王学」3周年記念クラウドファンディング': ('支援',), '【新連載】癒やしの契約結婚異世界ロマンス、美少女ハーレムパーティーの異世界転生ファンタジー、一挙2作品が12月から順次「マンガBANG」「コミックシーモア」にて配信開始!': ('契約',), '一般社団法人 住宅点検・維持管理推進協議会、公式サイトを公開': ('議会',), '「ぼくは、今日を忘れません。」埼玉県本庄市社協、ブックサンタで500冊を超える本とクリスマスの思い出を届ける': (), '中世の農村景観が残る大阪府泉佐野市に全国3地域が集結。「全国中世荘園サミット」を2027年2月7日開催': (), '【業界最速*】ClinicHub、美容・自由診療クリニック向けAI電話に「フルデュプレックス」方式を実装 OpenAIの最新音声モデル「GPT-Live」を採用': ('採用',), '生徒会役員が集結!市長・教育長と交流会 / 兵庫県川西市': ('市長', '役員'), '作ってもほぼ売れない商品のカタログを公開しました|製造と流通の仕組みを紹介する新企画 - 株式会社Lister': ('株式',), '「配信者をプロデュースしてみたい」人へ 自分だけのAIライバーをつくれる『AI CAST』、iOS・Androidアプリの提供開始': ('提供開始',), '株式会社VIUM、2027年の美容サロン運営を応援!最大51.2%OFFの新春福袋5種類を1月4日より販売': ('株式',), '東京・赤坂の女性向けパーソナルジム「Chalis gym」が12月20日に移転リニューアルオープン!': ('オープン', '移転'), '12.29(火)「K-1 WORLD MAX 2026」前日計量&記者会見レポート!永澤サムエル聖光と皇治が乱闘騒ぎ、須藤元気Pは「オープンチャンピオンシップ」構想を発表': ('オープン', '会見'), '【岡山大学】「人が減る時代に、『解き方』をいくつも持つ」 看護・介護・保育の担い手不足の解消に向けたOLIVEワークショップを開催': ('介護', '保育'), 'G123、新作ゲーム3タイトルの事前登録を本日開始!『The Monster: Tiny Hatch』『THE KING』『星盤の契約 Covenant』': ('契約',), '沖縄の食卓でおなじみのオリオンビールから2商品 南城市ふるさと納税に「オリオン ゼロライフ」「オリオン ザ・ダーク」が新登場': ('ふるさと納税',), '2027年に向けて、欧州高級家具の「JCM Online Store」開設': ('開設',), 'エッジアウト、介護事業者向けAIメンター「MentCare」に新機能「ケアプラン達成度機能」を搭載': ('事業', '介護'), 'ORICO、1台12役・コンパクトタワー型電源タップを発表--8AC+USB-A×2+USB-C×2・PD20W急速充電・一括スイッチ・2m延長コード・PSE認証&雷ガードでデスク周りをすっきり快適に': ('認証',), '【兵庫県加古川市】東海で4日間で牡蠣327kgを消費!「カキダオレ」が今度はアリオ加古川に38日間限定オープン!': ('オープン',), '【12/29より】「決算前に考える!設備投資と補助金の上手な活用法セミナー」の無料配信を開始します!【助成金なう】': ('助成金', '補助金', '決算'), '【岡山大学】J-PEAKS特別セミナー第6回「New Horizons in Advanced Materials Science」~永遠のエネルギー問題に挑戦する!~を開催': ('エネルギー',), '学校とスポーツ指導のプロが連携し、子どもたちの体力向上を支援!リーフラスが支援する立川市立第六小学校が全国体力テストアワードで最高位の優秀賞を受賞': ('学校', '支援', '連携'), '障害の有無を超えて本気で競い合う「第一回ASUWAインクルーシブスポーツ大会」を開催': ('障害',), '岡山県笠岡市の株式会社ハンズが展開するアップサイクルブランド『Re:UP(R)』、岡山高島屋『農福マルシェ』に出店': ('株式',), "サンクゼール、赤倉観光ホテル開業90周年イヤーの幕開けに開催された特別ディナー「MAKER'S DINNER 2026」にワイン協力。信越の食とワインが共演": ('開業',), 'YouWill、生保協会 比較推奨販売ガイドライン最速解説セミナーを1月7日に開催 篠原孝典弁護士が、公表直後のガイドラインのポイントを解説【無料オンライン】': ('公表',), '【東京コミコン2026】10周年を祝う鏡開きに「葵天下」が採用されました!': ('採用',), '住友生命とファミワンの共創プロジェクトの一環として、静岡県の沼津市立大岡小学校にて性教育出前授業を開催': ('学校',), 'Nordic、新製品「nRF2240」RF FEMを発表、nRF54Lシリーズを採用したすべての設計で通信距離の延長を容易に実現': ('採用',), '【12/30(水)22時終了】タイ好きなら味わってほしい一杯。タイ・チェンマイ産コーヒー「Kadluang Cafe & Roaster」Makuake先行販売は残りわずか。公式ストアもオープン': ('オープン', '終了'), '専門家が解説する「新たな3文書」「防衛産業」「台湾有事」 安全保障講座シリーズ~安保3文書解説(全3回) 【第1回】2027年1月27日(水)開催《参加者募集》': ('安全保障',), '【不動産活用・宿泊事業のAIO事例】ハウスバード株式会社様|AI推奨率3.0%→10.5%・調査対象38社中2位、AI経由のサイト流入も約1.5倍に|アムール株式会社': ('事業', '株式'), '【2月8日(月)17:30~無料開催】広告費高騰・新規営業難の時代に注目!年間4,000人を動かす「幹事ポジション」で信頼と商談を生むコミュニティ営業戦略を公開!!': ('新規',), '少数株ドットコム、創業者・山中裕 読書会「リチャード・カッツ『「失われた30年」に誰がした』を読む」を2月12日に開催': ('創業',), '不動産投資型クラファン【DARWIN funding】開発型51号ファンドを2027年1月1日(金)9時より募集開始いたします!!': ('募集開始',), '放置型アイドルRPG『STELLAR IDOL PROJECT』初開催の「第1回ルクスプロ総選挙」は12月31日まで!': ('選挙',), '九州食材を世界へ。美濃市長と茶席を交えた美濃縁日(岐阜)とクラファンの活動報告(江島屋、松邨商店)': ('市長',), '令和8年度 卒業学年向け「日本学生支援機構奨学金返還説明会」でのリモート講演について': ('支援',), '社会福祉法人 館山市社会福祉協議会への講師派遣について': ('福祉', '議会'), '【2027年1月開催・参加無料】自社の健康保険料はいくら変わる?スタートアップ向けオンライン合同説明会を1月12日~29日に全6回開催': ('保険',), '比較・レビューサイトのプロベル、オウンドメディア「TODOKERU」を開設。発注企業・掲載企業の声を記事で発信': ('開設',), '【岡山大学】岡山大学が共同実証に参画した輸出管理AIエージェント「TRAFEED」が2026年度グッドデザイン賞を受賞~岡山大学の実務知見と共同実証の成果が、AIによる輸出管理業務の高度化に貢献~': ('共同実証',), 'Dify公式パートナーの株式会社アップグレード、「IF Con Tokyo 2026」で講演した「AIファーストBPR」の支援パッケージを提供開始': ('提供開始', '支援', '株式'), 'スパイスファクトリーとNPO法人OIKOS、5拠点合同で「子どもたちがつくるクリスマスマーケット 2026」を開催': ('拠点',), '株式会社Green AI、「第2回 JCLP脱炭素ソリューションピッチ」にて最優秀賞を受賞': ('脱炭素', '株式'), '50代・60代・70代のための配信者事務所「EVERLEAF」、第1期メンバーのデビュー準備を開始 創立メンバーを2027年1月31日まで募集': ('創立',), '旅行予約サービス『NEWT(ニュート)』、最大15,000円分のAmazonギフトカードがもらえる、クレディセゾンと新規入会キャンペーンを実施': ('新規',), '「CLIP STUDIO PAINT」がドワンゴ主催の「アニメーター職業体験プログラム」に協力 ~N高の生徒を対象に、アニメーション制作会社と連携した次世代クリエイター育成を支援~': ('支援', '連携'), '株式会社ジェイテック、採用サイトを全面リニューアル': ('採用', '株式'), '【日本初上陸】フッ素コーティング・鉛・カドミウム不使用。焼いて、そのまま食卓へ。セラミックフライパン「Jovie」が12月25日よりMakuakeにて先行販売開始。': ('初上陸',), 'DJIの空撮ドローン3機種を操縦できる無料体験会「DJI New Pilot Experience」を1月22日(金)に大阪市で開催': ('DJIの空撮ドローン3機種を操縦できる無料体験会',), '株式会社アップグレード、「第7回 AI・人工知能EXPO【秋】」に出展。図面業務へのAI活用や全社展開に向け、課題の特定から社内定着までの伴走支援を紹介': ('支援', '株式'), '『面影スタジオ』が大幅アップデート。写真1回のアップロードで全自動連動し、PC操作が苦手なスタッフでも「追悼動画・フォトボード・年忌表」を即日高品質に内製化―遺影作成AI『瞬影』連携の葬儀演出システム': ('連携',), '【発売30分で売上2,000万円突破の大反響】メンズヘアに特化した「SAIGEN SERIES」のスタイリングアイロンが異例のヒット!': ('売上',), 'AirX、群馬県主催「第1回 空モビリティセミナー」に登壇': ('AirX、群馬県主催', 'モビリティ', '県主催'), '旅行予約サービス『NEWT(ニュート)』とタイアップ!セゾンゴールド・アメリカン・エキスプレス(R)・カード新規ご入会キャンペーンを実施': ('新規',), '【イベントレポート】リユース業界バイセルグループの株式会社タイムレス 単体でも「TIMELESS AWARD 2026」開催': ('株式',), 'THE MUSIC STADIUM OFFICIAL STOREオープン!12/25(金)よりOFFICIALグッズ先行販売開始!': ('OFFICIAL STOREオープン', 'オープン'), '【東京・田町】芝5丁目までしかない街に、“芝6丁目”を。せいろ蒸しと茶割りを楽しむ、わずか10席の隠れ家「蒸しと茶割 シバロク」がオープン': ('オープン',), '『機動戦士ガンダムSEED FREEDOM ZERO』と「マリオンクレープ」のコラボが開催決定!お揃いの制服姿の新規描き下ろしイラストを使用した「アクリルスタンド」などオリジナルグッズが登場!': ('新規',), '【開業10周年記念】「函館大沼 鶴雅リゾート エプイ」でお部屋おまかせ特別プランを販売': ('開業',), '工務店フォーラム、VR・ARで水害のリアルを体感する「防災体験型セミナー」を1月27日に早稲田大学で開催': ('水害', '防災'), '『機動戦士ガンダムSEED』より、ザフト軍制服がリニューアル!サンプル展示も決定!【株式会社コスパ】': ('株式',), '【賞金総額100万円】兵庫の“推せる”サステナブル旅を掘り起こし、旅行会社の販路へ。「サステナブルトラベルアワード2026」募集開始': ('募集開始', '販路'), '名古屋東急ホテルで開業40周年イヤーの幕開けを祝う新春イベントを2027年1月1日から3日間開催!鏡開きや餅つき、獅子舞、ホテル館内での初詣も 2月には一夜限りのガラディナーを開催!': ('開業',), '10大学連携・SPeakが運営するJPort主催「外国人留学生向け就活セミナー『就活101』」を実施': ('連携',), '宮崎本社に常設展示する九州14事業者の工芸品・食品、Webでも購入相談が可能に': ('事業',), 'TVアニメ『ブルーロック』×THEキャラCAFEが池袋にオープン!': ('オープン',), 'ikkaq株式会社、第9号「美容関連商品販売ファンド」の募集を開始': ('株式',), '県庁のカフェに、調理師をめざす学生のマジパン細工・飴細工が並ぶ 中川学園調理技術専門学校×パンダマーケット、作品展示と焼き菓子販売を12月29日から開始': ('学校',), '資格や経験不問・旅行代金は当社負担! 視覚障害者の旅を支える「トラベル・ボランティア」の募集を開始': ('障害',), '【横須賀市ふるさと納税】 横須賀に泊まって魅力を体感!さとふるで「じゃらんふるさと納税クーポン」の寄附受付を新たに開始しました!': ('ふるさと納税',), '『ナスバちゃん』が2026年もアニメで大活躍!独立行政法人自動車事故対策機構(ナスバ)の広報プロジェクトをDLEが担当、動画第2弾を続々公開。『秘密結社 鷹の爪』コラボ動画も。': ('事故', '行政'), '最優秀賞決定!12/24最終選考会開催「ふくしまベンチャーアワード2026」(主催:福島県、企画運営:エイチタス株式会社)': ('株式',), '【2027年度開催スケジュール公表!】歯科医師限定 合同就職説明会「MEETUP」、広島で歯科衛生士との合同イベントを初開催―全国7エリア・全14回で実施決定': ('公表', '医師'), '銀行公式アプリ「Wallet+」のクーポンを大幅拡充!全国で使える割引チケットも新登場◆日常のお買い物から休日のお出かけまで、リロクラブが暮らしをおトクに【リロクラブ】': ('銀行公式アプリ', '拡充', '銀行'), '「拠点別年間集客大賞」を受賞 新潟で高性能ローコスト住宅を展開する株式会社アップデート': ('拠点', '株式'), 'ケイアイスター不動産が手掛ける平屋IKIの特設VRサイトがオープン!': ('オープン',), 'NY を拠点に世界で活躍するジャズ・ギタリスト、高免信喜(たかめんのぶき)。ギター教則本第 3弾の発売を記念し、2027年1月10日に YouTube スペシャルライヴ配信が決定!': ('拠点',), '【2/17(水)開催】公開セミナー「データとテクノロジーで解決する地政学リスク」': ('地政学',), '「FanGrowth(ファングロース)」、ウェビナーのサムネイルをAIが自動で作成する「AIサムネイル生成機能」を提供開始': ('提供開始',), '介護施設の「紹介ルール」改正をどう受け止める? シニア世代のAI利用率から考える、新たな集客の入口|セミナー開催': ('介護', '改正'), '【2月15日~19日】TWOSTONE AIvita、AIで前提が変わる中、次の成長の描き方を問う過去最大規模・5日間のハイブリッドカンファレンス「MARKETING LEADERS WEEK」開催': ('大規模',), '投資先企業のマーケティング支援に係る学生向け長期インターンシップ募集のお知らせ': ('支援',), '【国土交通大臣賞】EISが3年間伴走した愛媛・大洲の長浜機設が受賞/採用とAI・DXを、社員の手で続く仕組みに': ('交通', '採用'), '関内駅徒歩1分の好立地に完全個室18室と会議室5室を備えたコワーキングスペース&貸会議室「いいオフィス関内」がオープン': ('オープン',), '≒JOY 全国ツアー2026「この夏 全部 全部 僕にください」ツアーファイナル公演を東京都・TOYOTA ARENA TOKYOにて開催!全7都市15公演、自身最大規模となる合計約4.3万人を動員!': ('大規模',), '【新春!浜松東警察署×ヤタロー地産地消工場店 コラボ企画!】  ヤタロー地産地消工場店にて「地域の安心・安全イベント」を開催!': ('警察',), '賞金総額1,250万円。リツアンSTCがエンジニアの実践的なAI開発を支援する「リツアンAIコンペ2026」を開催': ('支援',), '<フローラノーティス ジルスチュアート>大丸札幌店が1月22日(金)にオープン。': ('オープン',), '住友生命とファミワンの共創プロジェクトの一環として、大阪府の摂津市立味舌小学校にて性教育出前授業を開催': ('学校',), '福島県警と専門学校生が飲酒運転根絶へ!啓発マンガ全4作品を動画化、取り組みが評価され感謝状を受贈': ('学校',), '鳴門の海に抱かれる、新しいリゾートステイ【アオアヲ ナルト リゾート】2027年5月1日リニューアルオープン。展望風呂「瑠璃」・露天風呂「縹」誕生、新クラブラウンジが誕生。': ('オープン',), '【丸眞株式会社】アパレルブランド「キャラジャン」ポップアップストアがSHIBUYA TSUTAYAに期間限定オープン!': ('オープン', '株式'), '【社長限定】IR Robotics主催、上場企業社長を囲んだ新年会を1月に3日程開催': ('上場',), '事務職向け無期雇用派遣サービス「Ready Career」東京・大阪・名古屋の3拠点で社員約130名が集うクリスマス会を開催': ('拠点', '雇用'), '佐久スキーガーデンパラダ、12月27日(日)シーズンオープン!初滑り特別料金&キッズランドも営業': ('オープン', '料金'), '【愛媛・松山】南吉田町4LDK新築住宅「オープンハウス」早期終了のお知らせ': ('オープン', '終了'), '唐津の離島・高島小学校でフライングディスク体験会。別の離島・小川島の取り組みから生まれたディスクを、西九州大学の学生2名と児童15名が投げました': ('学校',), '【2月2日(火)17:30~無料開催】人手不足時代の中小企業経営を変える!オンライン秘書×リモートワーカー10名で売上140%増を実現した「一人社長の組織化術」を公開!!': ('人手不足', '売上'), '定価3万円の高級サプリ「REVAGLA」、発売1年で売上3000万円を突破 広告費なしでSNSから広がった理由': ('売上',), '沖縄・国際通りエリアの「琉球ソフトクリーム」が開業2周年、累計販売89,000点突破 Googleマップのクチコミ950件以上、評価4.9': ('開業',), '【開催決定!】関西コレクションプロデュース日本最大規模の女子学生参加型イベント 2027 SUMMER in YOKOHAMA': ('大規模',), '【開催決定!】関西コレクションプロデュース日本最大規模の女子学生参加型イベント GAKUSEI RUNWAY 2027 SUMMER in OSAKA @Zepp難波': ('大規模',), '【開催決定!】関西コレクションプロデュース日本最大規模の女子学生参加型イベント GAKUSEI RUNWAY 2027 SUMMER in OSAKA @なんばHatch': ('大規模',), '【開催決定!】関西コレクションプロデュース日本最大規模の女子学生参加型イベント GAKUSEI RUNWAY 2027 WINTER in SAPPORO': ('大規模',), '女性の4割超が睡眠6時間未満。“重み”で休む加重アイマスク(R)の新モデル「NELAX ZEN」 、ハンズ12店舗にて販売開始(12月下旬~企画終了まで)': ('終了',), '韓国で15年連続売上No.1*1 を誇る『MEDIHEAL(メディヒール)』のエッセンシャルマスクが「LDK the Beauty」で総合評価Aを受賞!': ('売上',), '国の蓄電池戦略はなぜ名称ごと変わったのか――「蓄電池・電源産業戦略」への改称を読み解くウェビナーを開催': ('蓄電',), '山代温泉で機体を囲み、旧小学校で飛ばす。「ドローンエンジニア会議 2027 in KAGA」1月23日・24日に石川県加賀市で開催': ('学校',), '株式会社アースリボーン、Amazon「スマイルSALE 初売り」でMEIZU、MOVAなどの対象製品を最大50%オフの特別価格で販売': ('株式',), '自社サイトに貼るだけで、来訪者がペットの避難先をその場で検索できる。企業・団体向け「ペット避難所検索窓」ウィジェット、月額1,980円(税込)・14日間無料で販売開始': (), 'パパゲーノ公式YouTubeチャンネルの登録者数が2,000人を突破!障害福祉の報酬改定を解説した動画は16万回再生に': ('福祉', '障害'), '【CHAVATY嵐山限定】焼きたてスコーン食べ放題&ティーフリー 京都府産「完熟いちご」が主役の『ストロベリーミューズ・アフタヌーンティー』2027年1月13日(水)より提供開始': ('提供開始',), '開業10ヶ月で会員数2000名突破、堀江サウナシバコヤに次ぐ2店舗目のオープン決定': ('オープン', '開業'), '創業50周年『花友フェスタ大阪』が大盛況!新商品『カルスにPlus+』が開始2時間半で完売': ('創業',), '『鴻巣市防犯講習会』で防犯セミナー実施': (), '令和9年紀の川市消防団出初式を開催します': ('消防',), '住友不動産芝公園ファーストビルに“商品スキャン不要”の無人決済コンビニ3号店がオープン': ('オープン', '3号店'), '【銀座おのでら】12月22日(火)より、「海鮮丼 銀座おのでら 羽田空港第一ターミナル店」メニューをリニューアル!「MONOQLOグルメ大賞2026」金賞受賞メニューもラインナップ': ('空港',), '【愛媛・松山】アート不動産、管理入居者様限定「無料備品レンタルサービス」を順次提供開始': ('提供開始',), '三井住友銀行・三井住友カード、「こどもNISAスタート記念キャンペーン」を2027年1月4日(月)に開始予定': ('開始予定', '銀行'), '住友生命とファミワンの共創プロジェクトの一環として、神奈川県の横浜市立さちが丘小学校にて性教育出前授業を開催': ('学校',), '「NAFICレストラン」の参加者募集について': (), 'サンクゼール×山ノ内町、連携2年目の新商品。ワイン用プレス機で搾った「志賀高原のふもと 山ノ内町産りんごジュース」を、本日12月28日オープンの湯田中分店で先行販売': ('オープン', '連携'), '「100億キャラバンin奈良」を初開催!〈令和9年2月9日(火)開催〉': (), '【データセンター時代の新商機】系統用蓄電池ビジネスに注目、1月セミナー開催決定': ('蓄電',), '【一押しの逸品に出会える!】おいしい食と技を持つ約40社が集結「とやま農商工連携マッチングフェア2027in富山県中小企業研修センター」開催決定!': ('連携',), '年末寒波対策!大雪による立ち往生に心強い、Bears Rockの車載用防災セット新発売': ('防災',), '2026年度「千葉大学環境エネルギーマネジメント実務士」資格認定証授与式を開催 22年間で843名の実務士を輩出': ('エネルギー',), '住友生命とファミワンの共創プロジェクトの一環として、長崎県の長与町立長与第二中学校にて性教育出前授業を開催': ('学校',), '農業と再生可能エネルギーの両立へ、営農型太陽光発電の先行事例を有識者と視察。現場で学ぶフィールドツアーを開催': ('エネルギー', '発電'), '松山市溝辺町に「中華そばとめしSimple」がオープン!SANPUKUフューチャーがテナント仲介を担当': ('オープン',), '株式会社エスケイワード、コーポレートサイトを全面リニューアル': ('株式',), '沖縄の果実と日本のお茶が出会う。「YUM GELATO」が名護に誕生、プレオープンを含む6日間で1,000人以上が来店': ('オープン',), '松村沙友理、餅田コシヒカリが出演決定!『おにぎりサミット(R)2027』1月26日(火)東京ミッドタウン八重洲で開催。全国18自治体が参画し、日本のおにぎりを世界の日常食へ': ('自治体',), 'バイタリフィ、1月20日・21日開催「AI博覧会 Osaka 2027」に出展決定。AIエージェント導入支援と、社内試作品の安全な本番化を叶える開発サービスを展示': ('支援',), 'ビジネス対談番組「bizpot」、サービスサイトを新設 ── 番組の特長・活用方法・配信までの流れを一つのサイトで紹介': ('新設',), 'DCM DIY place、子どもたちへの支援を広げる「SAJこども夢食堂」にてクリスマスにぴったりのワークショップを開催': ('支援',), '27名の若手大工が真剣勝負に挑む「実技・公開模擬試験」を1月16日(土)神奈川県海老名市で開催!白熱する大工集団の様子とともに平成建設の大工拠点を当日限定で特別公開。': ('拠点',), '徳島県三好市で2027年2月20日開催の「四国酒まつり」入場チケットがふるさと納税返礼品に登場': ('ふるさと納税',), '【2027年和牛福袋】松阪牛・飛騨牛・近江牛から肉師が厳選!1957年創業の田中精肉店が、合計1.05kgの贅沢なブランド和牛福袋を販売': ('創業',), '【東京都主催】海外スタートアップ15社が登壇!Mobility・CleanTech分野のピッチイベントを1/12・1/14に開催(2026年度 X-HUB TOKYO INBOUND PROGRAM)': ('【東京都主催',), '【スキー&スノーボードデビューは滝野で!】「ファミリーゲレンデ」12/29(火)全面オープン!!(国営滝野すずらん丘陵公園)': ('オープン', '国営'), 'ゴルフ距離計ブランド「Dormie」、名門・廣野ゴルフ倶楽部で開催の「第20回木村化工機のじぎくオープンゴルフ選手権大会」をサポート': ('オープン',), 'NEWWAVE、創業15周年記念イベント「Synergy Day 2026」を開催': ('創業',), '【イベントレポート】株式会社Bliss、大阪で「Skull Shaver」体験会をノーブルヘッドと共同開催。“頭の輝き”を競うゲームで交流': ('株式',), '大吉はルーム料金完全無料!ジャンカラで運試しハズレなし!「年末年始おみくじクーポン」を12月28日より実施!': ('料金',), '【ロフト】「イオンモール新潟亀田インターロフト」2027年春 オープン!': ('オープン',), 'ららぽーと新三郷に「リトルプラネット」が4年ぶりに復活!未来のアソビに出会える新感覚キッズパーク、2027年3月6日オープン決定': ('オープン',), 'TKP、渋谷駅徒歩1分の好立地にパーティースペースをオープン ―食事も遊びも自由に楽しめる「TKP SHIBUYA LOUNGE」「TKP SHIBUYA SPACE」―': ('オープン',), 'Crowxisから、Ergohuman監修の高機能フルメッシュゲーミングチェア「GUIDE (ガイド)」シリーズを発売。通気性と伸縮性に優れたメッシュ素材「Matrex Quantum 4.0」を採用': ('採用',), '小松島市、企業版ふるさと納税に係る大臣表彰を受賞!': ('ふるさと納税',), '疲労回復の先へ。寝返りまで設計した一般医療機器リカバリーパジャマ「Renew Sleep」冬モデルが一般販売開始!': ('医療',), 'グローバルに活躍するクリエイター育成を支援。100studio×国立雲林科技大学「2Dアニメ作画ワークショップ」開催報告': ('国立', '支援'), '【2027年1月開始】主婦の友社限定!SBI証券『こどもNISA応援キャンペーン』開催 - 口座開設でもれなく人気電子書籍3冊、抽選でクレイツのヘアアイロンが当たる': ('開設',), 'aiESG、CDP2027の最新動向と本質的な開示支援を解説する無料ウェビナーを開催': ('支援',), '【長野県東御市】市内5小学校の児童234人がパラスポーツで交流!「第3回パラ小学祭 in とうみ」開催': ('学校',), '『ゴシックは魔法乙女~さっさと契約しなさい!~』抽選で「最大54,900個の聖霊石」などが当たる「メェ~でたい★ロトくじキャンペーン」や最大201連無料ガチャが引ける豪華キャンペーン実施!': ('契約',), '蓄電池は容量だけで選べるのか――NITEが示した安全性の新しいものさしを読み解くウェビナーを開催': ('安全性', '蓄電'), '【2月5日(金)17:30~無料開催】広告費高騰・新規開拓難の時代に、名刺交換を売上に変える!交流会とコミュニティを活用した「新しい営業戦略」を公開!!': ('売上', '新規'), '【開催レポート】IRの第一人者・浜辺真紀子氏が登壇!企業価値向上と資本市場との対話を学ぶ第9回「IRスクール」を開催': ('資本',), '韓国eスポーツチーム『T1』2027 T1公式メンバーシップをb.stage基盤の「t1.fan」でオープン': ('オープン',), '第8回 東京都競馬グループ・東京サマーランド 『チャリティー音楽会』 開催決定': ('チャリティー',), '創作中華の店 チャイナ梅の花が創業祭を開催。できたて豆腐が味わえる懐石が特別価格で': ('創業',), '五感を通じて体験をデザインするTOTONOW株式会社、「宵」「暁」2つの新たな香りを2027年1月1日に発売': ('株式',), '歴史と文化が息づく京都市右京区の「カワサキ プラザ京都五条」が2026年12月18日(金)にリニューアルオープン!': ('オープン',), '【開業35周年】浜名湖オーベルジュ キャトルセゾン、35年の感謝を込めた記念ブライダルフェアを開催!浜名湖の絶景と美食で叶える特別なウェディング': ('開業',), 'TVアニメ『葬送のフリーレン』から「いらすとや」の新規オリジナルイラストが登場!イラストを使用したグッズがビックカメラ&アニメガ×ソフマップ一部店舗で先行販売開始!': ('新規',), 'L&B、受賞・選出実績特設ページを開設': ('開設',), '『機動警察パトレイバー』2027新春POP-UPショップ開催決定!パトレイバー初めは錦糸町マルイ、大宮マルイへ': ('警察',), '港町神戸の中心部、国道2号線沿いの「カワサキ プラザ神戸兵庫」が2026年12月26日(土)にリニューアルオープン!': ('オープン',), '「全国大家祭りオンライン 3DAYS」申込1,000名突破、無料チケットが完売し受付終了 協賛企業は引き続き募集中': ('終了',), 'EVエコホーム、「かんたん自動見積」を全面リニューアル。個人情報の入力なしで、EV充電器・V2H(充放電システム)・蓄電池の概算金額と補助金適用後の目安をその場で表示。': ('補助金', '蓄電'), '熊谷市銀座に「ケイトステージラッシュ熊谷店」が12月9日オープン 男性の眉毛メニューや学割も用意': ('オープン',), '「眼の整体院」が駅ナカに。アイケアLaBo、西宮北口・町田に12月、2店舗オープン': ('オープン',), '練馬駅そばに「ケイトステージラッシュ練馬店」が12月19日オープン まつ毛パーマと眉毛を1人の担当者が仕上げまで施術': ('オープン',), '大阪で間借り開業、初期費用ゼロで飲食店に挑戦。「間借りオーディション」第一弾を新町のカフェで開催、朝昼・夜の2枠を募集': ('開業',), '渋谷駅徒歩6分の閑静なエリアに65平方メートル 超のラグジュアリーアパートメント『SHOGUN PRIVATE RESIDENCE Shibuya Sakuragaoka』が2026年12月30日(水)にオープン': ('オープン',), '【岡山大学】岡山大学附属特別支援学校高等部で「タペストリーワークショップ」を開催~生徒たちが光の軌跡で描く、世界に一つだけのアート作品~': ('学校', '支援'), '【岡山大学】「光創ネクサス」第9回ミーティングを開催~サンゴ研究と韓国研究交流から広がる異分野・国際連携~': ('連携',), 'デリケートな部位のくすみ・黒ずみに特化したメラニンケア専門店。「Dr. Melanin Labo TOKYO」渋谷がオープン1周年': ('オープン',)}
ROUTINE_DEC29_0004_TITLES = frozenset(ROUTINE_DEC29_0004_CONTEXT)

def routine_dec29_0004_proof(t):
    # Exact reviewed publicity titles only. Never override material facts.
    context=ROUTINE_DEC29_0004_CONTEXT.get(t)
    if context is None or MATERIAL.search(t):return None
    check=t
    for word in context:
        check=check.replace(word,' ')
    if any(rx.search(check) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    return 'title_routine_dec29_0004',t

ROUTINE_DEC29_0045_CONTEXT = {'Instagramのストーリーズ自動投稿「SNS Pilot」、Lightプランを月額490円(税込)に改定して再リリース': ('月額490円(税込)に改定',), '数えて発見!中部国際空港 その先 関係者のみ!': ('空港',), '松山店の移転・リニューアルに関するお知らせ': ('移転',), '開院1か月半で見えた「脱毛後に残る毛の悩み」 来院顧客200人の相談内容を集計、約6割がレーザー脱毛後の硬毛化とAGA治療中の体毛【TOKYO NEEDLE CLINIC調べ】': ('治療', '開院'), 'ムスビー/2026年 中古スマホ・タブレット年間流通額ランキングを発表': ('年間流通額ランキング', '流通額'), 'Modern-G、支援受付中の海外クラウドファンディング製品をまとめた新特設ページ『Crowdfunding Now』を公開': ('支援',), '新年会・歓迎会などの社内イベント向けに、会話がカギを握るチーム対抗の謎解きゲームを提供開始': ('提供開始',), '多職種連携プラットフォーム「LYNXS」、ChatworkでのQR連携とログインに対応': ('連携',), '【聖蹟桜ヶ丘に新設置!】京王アートマンにスマホケース自販機「PickMe!Case」が登場!お気に入りの写真が約3分でスマホケースに': ('新設',), 'AIナレッジ管理サービス『NotePM』がクラウド人事労務ソフト「SmartHR」との連携機能を提供開始': ('提供開始', '人事', '連携'), 'ASUS JAPAN、ROG設立20周年デザインのフルタワーゲーミングデスクトップPC「ROG G1000 Edition 20」を発表': ('設立',), '株式会社ハートビーツ、フラグアウト主催カンファレンス「セキュリティ対策の実践 ~AI時代の実例とノウハウから、来期の打ち手を考える~」に登壇': ('株式',), 'Athena、自社環境内で完結するAI議事録サービス「Athena Minutes」のブラウザ拡張機能を提供開始': ('提供開始',), '学校教育特化型AIエージェント「AI-Bou」、「AI自習室」に音声ロープレとリスニング練習を追加': ('学校',), 'ブリューアス、LINEを活用した「駅伝×ファンタジースポーツ」第8弾をTBSテレビ、博報堂と共同開発。TBSファンタジー駅伝(R)「ニューイヤー駅伝2027」ゲーム': ('共同開発',), '【価格改定のお知らせ】サンコー株式会社、2027年4月1日よりデジタルマイクロスコープ「Dino-Lite」シリーズ一部商品の価格を改定': ('価格改定', '株式'), 'GamerStormブランド製、PCI Express 5.1に対応し、カスタムスリーブケーブルを採用した電源ユニット「PK-D V2」シリーズを発表': ('採用',), '栃木県立鹿沼南高等学校の生徒が手掛けた純米大吟醸「星継(ほしつぐ)」が栃木県鹿沼市のふるさと納税返礼品として登場!': ('ふるさと納税', '学校'), '【スマート農業・最新技術】ドローンスペシャリスト科が「農薬散布実習」を実施!': ('新技術',), '【公益社団法人全国認定こども園研修研究機構】「幼保連携型認定こども園 教育・保育要領 伝達研修会」(2027/1/25)': ('保育', '連携'), '「シェアモビリティは地域の移動をどう変えるか」 武蔵野大学で経営学部生約100名に特別講義を実施': ('モビリティ',), '福井の鉄道4社が皆様の“輝く未来”を応援!(JR西日本、ハピラインふくい、えちぜん鉄道、福井鉄道)~夢へのレールは、突破から始まる。~難関突破の願いを込めた「突破石」の配布を実施します': ('鉄道',), 'オリックス・バファローズと連携した「バファローズトレカ×JR西日本 第2弾!4駅を巡る新春電子トレカ(R)ラリー」実施について': ('連携',), '新幹線の運転士から、ドイツ高速鉄道「ICE」の運転士へ。立志舎卒業生が2つの夢を実現': ('鉄道',), '医師の情報発信スクール「Dr.SHI-GYO」、関連28チャンネルのYouTube Ch.登録者数が合計60万人を突破': ('医師',), '「まんが日本昔ばなし」公式見放題サービス『まんが日本昔ばなし Plus』提供開始 月額400円(税込440円)': ('提供開始',), '奈良日野自動車株式会社様より奈良県立王寺工業高等学校バスケットボール部にバスケットボールが寄贈されました': ('学校', '寄贈', '株式'), '第43回 障害者のためのふれあいコンサート': ('障害',), '全国高等学校ラグビーフットボール大会開幕!12月27日からのおもてなしコンテンツをご紹介': ('学校',), '株式会社フロンティアワークス 「ゲゲゲの鬼太郎」70’s BD-BOXパッケージデザイン&法人特典デザイン公開!': ('株式',), '2027年度 小杉湯スタッフ採用をスタート': ('採用',), '熱海の老舗温泉宿「古屋旅館」、創業220周年記念で地元出身力士・熱海富士関に化粧まわしを制作': ('創業',), '「年末最後の返礼品に!」福島県矢吹町が参加した三鷹の街と人がつながる12月M-マルシェが終了!雨にも負けず地域に賑わいをもたらし、町自慢のうまいお米「にじのきらめき」「ゆうだい21」等をPRしました!': ('終了',), '終了まであと1か月!ラプラス・ダークネスさんゆかりの栃木を巡るデジタルスタンプラリーがいよいよ大詰め!全25か所のスタンプを集めると抽選で直筆メッセージなどが当たるチャンス': ('終了',), 'エコランド、3年間の家具引き取り実績57,379点を分析・公表 タンス・棚が全体の約65%を占める': ('公表',), '【イベント登壇レポート】リンクソシュール、日本IR協議会主催「IRカンファレンス2026」IR分科会に登壇': ('議会',), '「薬機法チェックで企画からやり直し」を減らす。300本以上の広告事例で学ぶ「薬機法・景品表示法マスター講座」を提供開始': ('提供開始',), '中部国際空港・国際線到着出口前に「Aichi Side Trips」の大型タペストリーを設置!': ('空港',), '自院が選ばれない理由、Googleマップにありませんか?~患者様の比較・検討から考えるMEO集患戦略~': ('患者',), 'アルパカ共同創業者兼CEOの横川毅、Forbes JAPAN「日本の起業家ランキング2027」に選出': ('Forbes JAPAN', '創業'), '「歯科医師向けオンライン教育サービス」に関する市場調査《“No.1”検証調査》 結果': ('医師',), '【シントトロイデン】 有限会社山崎マーク様とのスポンサー契約締結に関して': ('契約締結', '契約'), '内田有紀さんが美容師・カフェ店員・キャンパーの3役を演じる自動車保険の新CM「ヒントをくれる内田さん」シリーズを放映開始': ('保険',), '人事制度改定のための基本的なノウハウ(グランドデザイン編) ~等級・評価・報酬制度の設計に入る前に、何を決めておくべきか~': ('人事', '制度'), '【レック】Qoo10と共同でフェムケアの商品開発へ「香りの総選挙」に7,764票が集まる!': ('選挙',), 'オーラス株式会社、ホームオートメーションの特別イベント「インテグレーターが織りなすLutron『HomeWorks』」をレポート': ('株式',), '「#15」竹久夢二のふるさとで受け継がれる菓子づくり。昭和23年創業「敷島堂」のお菓子が、岡山県瀬戸内市のふるさと納税に定期便として新登場!': ('ふるさと納税', '創業'), '『超RIZIN.6 師走の尾張名古屋下剋上祭り』12月30日(水)午後3時30分から前日公開計量をABEMAで無料生中継!同日夜10時から『超RIZIN.6 緊急特番!てっぺんまで生テレビ』も!': ('緊急',), 'ノーチラス・キャピタル、ベルトラ株式会社(東証グロース:7048)のスポンサードリサーチレポートを公開。': ('株式',), 'ラブタイプ診断×appful、恋愛専門AI「ラブチャッピー」iOS版を共同開発 累計登録数7万を突破': ('共同開発',), 'ふるさと納税サイト「こどもふるさと便」、こども食堂27団体の宮崎牛カレーから「いちばん心があったまったカレー」を選ぶ投票を開始――レシピも公開': ('ふるさと納税',), '【イベントレポート】クリスマスイブの国際空港で、小学生がマニラ便のお客様に英語でインタビュー!名古屋=セブ直行便の就航記念「クリスマス英語ミッション in セントレア」': ('空港',), '新卒向けスカウトサービス「ミーツカンパニースカウト」、関西・九州エリアで交通広告を展開': ('交通',), '障害福祉現場向けDXアプリ「AI支援さん」、面談記録から家族関係図を自動生成・編集できる「ジェノグラム生成機能」を提供開始!': ('提供開始', '支援', '福祉', '障害'), 'GINZA SIXに本社を構えるファミリーコーポレーション、銀座の消火栓標識3カ所に協賛看板を設置': (), '尾張地域の工務店「AREBA 土地善商事株式会社」、ホームページに24時間対応AIコンシェルジュ「有羽 結菜(あれば いいな)」を導入。共働き世代の「夜間の家づくり不安」を解消': ('株式',), '【日本医師会】お年玉プレゼント企画を実施中!クロスワードクイズを解いて、映画チケットなどをゲットしよう!': ('医師',), '【累計14万部突破】ICC所長・赤根智子氏の『戦争犯罪と闘う』に日本中の読者から賞賛と共感の声が続々!': ('犯罪',), '【愛媛・松山】SUMiTAS松山南店、全68店舗中で仲介契約件数「第1位」を獲得': ('契約',), '脱毛サロン・クリニック10社のAI回答を調査|「料金」20問ではリゼクリニックが言及率25.2%、「サポート」20問ではレジーナクリニックが18.9%で首位': ('料金',), '【イベントレポート】ニット、「士業アップデートナイト2026」でHELP YOUの経理・労務支援を紹介': ('支援',), '【BS日テレ】ロッチ中岡、東京・高円寺へ。『中岡、町床屋へ行く。』創業62年の老舗床屋で極上シャンプー!': ('創業',), '国土交通省登録・弁護士講師が導く 住宅宿泊管理業登録実務講習    完全オンライン型 2025年4月25日開講です!!': ('交通',), '【株式会社CIO】「Amazon スマイルセール」対象製品発表!最新スマホやPCに最適な充電ガジェットが最大55%OFF!': ('株式',), '【株式会社CIO】「Amazon スマイルセール」のCIO Mate対象商品を発表!人気のガジェットが最大48%OFF!': ('株式',), 'Stella AI、「Claude Sonnet 5.6」を提供開始': ('提供開始',), '解体工事業特化の業務管理システム「POLYCO Cloud」、注文書・注文請書と請求書の作成機能を提供開始': ('提供開始', '事業'), 'AIとの会話の横に“動くフロー図”。データ連携サービスPassworkが「MCP Apps」に対応': ('連携',), '遺贈寄付情報誌『えんギフト』を浜松いわた信用金庫の全店舗に設置開始': ('寄付',), 'ペットの写真1枚が、手のひらサイズのフィギュアに。「FigMee for Pets」提供開始': ('提供開始',), '大阪府立芦間高等学校、全国268校の頂点に! 第6回全国高校軽音楽部大会『we are SNEAKER AGES』': ('学校',), '埼玉県三郷市で「ヘリコプター利用 × 宿泊」特別プランの提供を開始': ('提供を開始',), '2027年もCEV補助金対象に*1。Model 3は実質450万円台から。': ('補助金',), '今ブームの冷凍食材をオフィスでも!オフィス向け“置き野菜”サービス「OFFICE DE YASAI」が、無添加/国産にこだわった“置き惣菜”「オフィスでごはん」を提供開始': ('提供開始',), '言葉だけでは伝えきれない医療情報を、写真で残す。モバイル Hippo に「写真」機能を搭載': ('医療',), '湘南美容クリニック 皮膚科全体統括・西川 礼華医師、「美容医療トレンドカンファレンス2026」に登壇': ('医師', '医療'), '医療情報マガジン『頼れるドクター 京王線版 2026-2027』『頼れるドクター For Area宮崎版 2026-2027』創刊': ('医療',), 'L’EAU D’ISSEY 35th ANNIVERSARY 35周年を記念し、パリ拠点の日本人フォトグラファー Kenta Umemotoによる特別ビジュアルとともに普遍の魅力を再発信': ('拠点',), '【Z会の通信教育】Asteriaシリーズに、小学3~6年生向けのAsteria Jr.(アステリアジュニア)が新規開講': ('新規',), '石川県白山市のふるさと納税返礼品に、GI白山「醸す白山」を含む4つの蔵元の銘酒が楽しめる「お酒定期便」を提供開始': ('ふるさと納税', '提供開始'), '【ココモーラ】会員数(認証済レビュアー)が2,500名を突破!ー信頼できる口コミが集まりやすくなりました': ('認証',), '累計発行枚数10万枚突破!AI×トレカ体験アトラクション「マゼモン」、リアルとデジタルをつなぐ公式ポータル&YouTubeを開設': ('開設',), '【横須賀市ふるさと納税】 GREEN×EXPO 2027のチケットがふるさと納税返礼品として登場!': ('ふるさと納税',), '【シントトロイデン】株式会社村瀬組様とのスポンサー契約締結に関して': ('契約締結', '契約', '株式'), 'サイバーステップホールディングスとトレバ、沖縄市の自治会・子ども支援施設22団体へクリスマスプレゼント1,000点を寄贈': ('寄贈', '支援'), '【年末のふるさと納税】石川県中能登町、SUGIZO氏のブランドとともに能登の織物と米づくりを全国へ': ('ふるさと納税',), '【住まいのおたすけ隊】『会津電業』スポンサー契約を結ぶプロボクサー・木谷陸選手が「フェニックスバトル1,000万円トーナメント」で見事優勝!': ('契約',), 'アナウト株式会社、アジアのサイエンスパーク関連優秀企業を選定するASPA Awards 2026にてGRAND PRIZE(最優秀賞)を受賞': ('株式',), '防災イベントに「トレカ」を。ゲームで学んで防災カードを集める「防災イベントパック」の相談受付を開始': ('防災',), '【調査結果】1月11日は「髪について考える日」!「見つけたら気になる髪のポイントランキング」発表!1位は「(??)が目立つ」(59.0%)!': ('調査結果',), '【石川県加賀市】山代・山中・片山津の三温泉で利用できる「加賀温泉郷共通利用券」がふるさと納税返礼品に登場': ('ふるさと納税',), 'ふるさと納税をきっかけに、加賀温泉郷へ。山代・山中・片山津で使える「共通宿泊利用券」令和8年12月28日始動': ('ふるさと納税',), '【コープぐんま】組合員の思いが形に。「はがき・切手回収キャンペーン」寄付金贈呈式を開催': ('回収', '寄付'), 'PlumTown株式会社、The Ryokan Tokyo YUGAWARAとコラボレーション。梅酒の製造過程で漬けた梅を再活用した「梅風呂」を通じて、西湘地域の梅の魅力を発信': ('株式',), 'ライトアップ、AIアバター社員10名が大みそかも元日も24時間対応。サービスの相談も、応募前の採用面接も、年末年始休暇中に受け付け': ('採用',), '【参加無料・1/21オンライン】特定技能の自社支援とは?専任者なし・未経験の企業が、始める前に知っておきたいこと': ('支援',), '【横須賀市ふるさと納税】横須賀の地魚・未利用魚を愛犬のおやつに!犬用ジャーキー「よこすか地魚ジャーキー」が新登場!': ('ふるさと納税',), '【愛媛・松山】新生活のスタートをもっと快適に!賃貸借契約者様へ「オリジナルダンボール」プレゼントを開始': ('契約',), 'NAロードスター1.6Lモデル用 I.L.Motorsport製 ステンレスホースジョイント採用のサーモスタットハウジング': ('採用',), '大阪公立大学医学部発ベンチャー、セレブロファーマ株式会社、サプリメント「CEREACTIS」のクラウドファンディングをCAMPFIREで開始': ('公立', '株式'), 'AIマーケティングパートナー「SENRI-GAN」、目的やペルソナ、発信に使えるものを入れるだけで、SNS運用の戦略レポートを作成する新機能「SNS戦略設計」を提供開始': ('提供開始',), '小学1年生の漢字80字が対戦カードに! 秋田の元教員・現役学童支援員が開発した「カンジバースト」がクラウドファンディングを開始': ('支援',), '薬局の従業員研修を支援、オンライン講座「薬利塾」の受講料を10万円割引 12月25日から': ('支援',), '月額2,000円から、ユニットハウスの突発的な修繕費用に備える。原状回復・経年劣化にも対応する「あんしんパック」提供開始': ('提供開始',), 'オペレーター支援AIエージェント「Helpfeel Call Assist」が「CT-e1」などのコールセンターシステムと連携開始': ('支援', '連携'), '電話応対AI「Helpfeel Voice Agent」が「Amazon Connect Customer」、「Avaya Aura」、「Avaya Infinity」、「CT-e1」などと連携開始': ('連携',), 'スペック過剰すぎる商品のショーケースを公開しました|性能と値段の関係を紹介する新企画 - 株式会社Lister': ('株式',), '家族で楽しむ「わが家の早見表」と、家族の情報を守る新しいログイン。家族アプリ「ファミリスト」が年末年始に向けて提供開始': ('提供開始',), 'Dify公式パートナーの株式会社アップグレード、Dify特設サイトを拡充。一般社団法人Dify協会理事の市村健太を中心に、Difyの情報発信を強化': ('拡充', '株式'), 'ゴムマリ、『DX認定 取得支援』の料金を30万円(税別)からに改定': ('支援', '料金'), 'セレブロファーマ株式会社、みずほ銀行主催「みずほ関西・共創フェス2026」創薬・先端医療分野のピッチに登壇': ('医療', '株式', '銀行'), 'ゴムマリ、経産省『DX認定』の取得支援を50万円(税別)固定で提供開始': ('提供開始', '支援'), '葛飾区・金町の司法書士法人ライトストーン法務事務所、相続・登記の相談サイトを開設。戸籍の収集から名義変更までまとめて対応、初回相談は無料': ('開設',), 'アート&テクノロジー分野の専門家育成プロジェクト「藝術と技術の対話(DAT)」札幌国際芸術祭2027にて、展覧会「窓中無窓」がスタート!': (), '冬の園内を彩る 「アイスチューリップ」5分咲き まもなく見頃(国営ひたち海浜公園)': ('国営',), '【徳島県内初出店】パーソナルマシンピラティス『STUDIO IVY PILATES』が、2026年12月9日(水)に、徳島県・徳島市川内町にNEW OPEN!': ('初出店',), 'GOLDMAN PRODUCTS、コーポレートサイトを全面刷新 学校向けに映像・照明設備の相談窓口を新設': ('学校', '新設'), '株式会社エンドレス 不用アクセサリー類回収・寄付のご報告(2026年11月)': ('回収', '寄付', '株式'), '【愛媛・松山】P・SPO、水素カプセルを初導入 姫原店で12月26日から会員は追加料金なしで利用可能': ('料金',), '【香川ファイブアローズ】チュクゥディエベレ・マドゥアバム選手 契約満了のお知らせ': ('契約',), '広島発のクロワッサン専門店「amelaterie」、全国のカフェ・ホテル向け卸サンプル申込窓口を新設': ('新設',), '「紹介会社からの推薦が集まらない」採用企業と、求人をシェアリングするRAへ。推薦の判断材料まで伝わる無料の求人票作成ツールを更新': ('採用',), 'YAMAHA C6Xが月額550円から!グランドピアノ7台を常設するピアノレンタルスタジオが都度利用料金を最大約42%値下げ|名古屋・金山|24時間営業': ('値下げ', '料金'), '#7 コービー・マキューエン選手 契約のご報告': ('契約',)}
ROUTINE_DEC29_0045_TITLES = frozenset(ROUTINE_DEC29_0045_CONTEXT)

def routine_dec29_0045_proof(t):
    # Exact reviewed publicity titles only. Never override material facts.
    context=ROUTINE_DEC29_0045_CONTEXT.get(t)
    if context is None or MATERIAL.search(t):return None
    check=t
    for word in context:
        check=check.replace(word,' ')
    if any(rx.search(check) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    return 'title_routine_dec29_0045',t

ROUTINE_DEC29_0145_CONTEXT = {'【MOS】令和8年度 物流パートナーシップ優良事業者表彰「大賞(経済産業大臣表彰)」を受賞': ('事業',), 'Yuinex株式会社、経済産業大臣より「事業継続力強化計画」の認定を取得': ('事業', '株式'), '「くるみん認定」取得のおしらせ': (), '「まとめて金利優遇」の対象サービスを拡充': ('拡充',), '【海外進出】「高価買取おたからや」香港5号店が銅鑼湾(Causeway Bay)にオープン!香港随一のショッピングエリアへの初進出で事業体制を強化。': ('オープン', '5号店', '初進出', '事業', '初進', '進出'), 'BEYOND AGE、子ども食堂・ヤングケアラー支援への貢献で兵庫県より感謝状を受領': ('支援',), '【岡山大学】拡張生態系の「現在地」と「可能性」を確かめる ソニーCSL/社団法人シネコカルチャー舩橋真俊氏が新見市のシネコカルチャー実証圃場を視察': ('実証',), '磨いた力が、新たなキャリアの機会につながる。Calaris Bridge、「公式アセスメント」を提供開始': ('提供開始',), '介護現場から生まれた、AI搭載・42サービス対応の介護ソフト「nicocare」、請求の機能「nicocare請求」を2027年2月上旬に正式リリース': ('介護',), 'ProzAnswers、FAQとWebサイトをまとめて検索できる「サイトサーチ」を提供開始|既存のFAQ・Webページをそのまま活かし、自己解決率の向上へ': ('提供開始',), '防災アプリ『防災me』、防災知識をカードで学べる新機能「そなえガチャ」を提供開始': ('提供開始', '防災'), 'バイオカレント歯ブラシ「TROMATZ」 米国歯科医師会(ADA)の認証を取得': ('医師', '認証'), '株式会社アップグレード、Notion公式ソリューションパートナーとして企業のNotion導入・定着支援を開始': ('支援', '株式'), '名刺や肩書きでは伝わらない魅力を、AIとの対話でインタビュー記事にする自己紹介ツール「Meishi plus(名刺プラス)」を提供開始': ('提供開始',), 'photo maison toctoc、写真集の売上の一部を児童養護施設の子どもたちのクリスマス支援に寄付': ('売上', '寄付', '支援'), '引き取ったPCのデータ消去、42.5%はストレージを壊さず処理。法人案件のストレージ2,000個以上を集計。処理後の行方と、手放す前に確かめたい3点を紹介': (), '「イオンモール小山」に、設置型ベビーケアルーム「mamaro(TM)」の2台目を設置しました。': (), '車椅子でも、知的障がいがあっても、雪山を楽しめる。山梨県・清里で障がい者専門スキー教室が今シーズンもスタート': (), '株式会社Gaudiy Group、グループ4法人で「バクラク契約管理」を導入。約2,950件の過去契約移行と申請起点の一元管理を推進': ('契約', '株式'), '静岡県藤枝市 蓮華寺池公園の日本庭園で「クロチク(黒竹)」が開花!': (), 'Speee、ホテルモントレのAEO(AI検索)対策を支援。ChatGPTでの言及率が2倍に向上': ('支援',), '不登校の小中学生が過去最多の35万人超、学校以外の学びに選択肢をフリースクール「飛鳥未来中等部・初等部」が1か月の無料体験を実施': ('学校',), 'ソニー生命、札幌市でライフプランニングを活用したひとり親家庭支援イベントを開催': ('支援',), 'Ninoutリサーチ、「AI時代の調査・リサーチに関する実態調査」を実施': ('実態調査',), '高所安全対策『アクロバット』との併用を推奨!安全ブロック「ヨコビキセーフneo」の新規取り扱いを開始': ('新規',), '経済産業省「省エネコミュニケーション・ランキング制度」において最高評価の五つ星を獲得': ('制度',), 'ミツウロコグリーンエネルギー、令和8年度「省エネコミュニケーション・ランキング制度」にて電気部門で5年連続「五つ星」、都市ガス部門で「四つ星」獲得': ('エネルギー', '制度'), '値上げ実感9割超 高騰市場に新提案 「卵白」由来のプロテイン': ('値上げ',), '医師・実業家として医療DX を牽引する加藤浩晃氏がソラストのアドバイザーに就任': ('医師', '医療'), '「2027年のQUICKサプライズ予想」を公表': ('公表',), '部活動の地域展開が進む中、野球チーム情報検索サイト「SEBANGO(セバンゴー)」が中学野球チームの無料登録を開始 硬式・軟式・部活が対象': (), '成功報酬0円の採用支援コンサルティングを提供開始。自社に採用力が残る内製支援型で、採用戦略の立案から採用ページ制作・広告運用まで一貫支援。': ('提供開始', '採用', '支援'), 'エイトデザイン株式会社監修。名古屋・丸の内に、日本の伝統色「藍」を纏う2つの宿「trive marunouchi 濃藍/KOAI・浅葱/ASAGI」誕生': ('株式',), '【愛媛・道後】アートに包まれる貸切宿「スミタスSTAY道後公園5F」開業決定': ('開業',), '株式会社ダイレクトマーケティングエージェンシー、脆弱なECシステムから最短5営業日で乗り換えられる「ECシステム 緊急移行特別プラン」を提供開始': ('提供開始', '株式', '緊急'), 'キャリアボット、中村学園大学で実証実験を重ねた「ES作成AIサポート」を刷新し本格導入': ('実証実験', '実証'), 'Lubepeak株式会社、データシンカー(R) for Kintoneの「プライムパートナー」に認定': ('株式',), '学校教育特化型AIエージェント「AI-Bou」、リフレクション機能β版で中山芳一先生との共同実証校を募集': ('共同実証', '学校'), '仕入先からの値上げの妥当性を検証するAIサービス「newji price」、事前登録を開始': ('値上げ',), '「AIによる採用面接・人事評価サービス協議会」に、XAION DATAが新たに加入': ('人事', '採用', '議会'), 'XAION DATA、AIによる採用面接・人事評価サービス協議会(AIAC)に加入': ('人事', '採用', '議会'), 'リチェルカ、サンメディックスにおける仕入計上業務の内製化を支援': ('支援',), '設立70周年記念の株主優待制度を導入': ('制度', '株主', '設立'), '博多・祇園の空に、屋上プール。全24室の「Hotel Moda」2027年5月開業予定': ('開業',), '【高知県四万十町】全校生徒とともに創る文化祭-DX技術と地元事業者約30社を繋ぎ、地域に開かれた学びの場を創出-': ('事業',), '「Jリーグサステナビリティ事業活性化プロジェクトSPL」ガンバ大阪と「ステハジ」プロジェクトが共創!3試合を通じ延べ2,000名に「ミツバチ」を通じた環境啓発活動を開始': ('事業',), 'ライオンの赤ちゃん2頭が誕生しました': (), '【新潟県南魚沼市】南魚沼市旧直江兼続公伝世館にカフェが2026年12月オープン': ('オープン',), '株式会社シーサイド、法人向けマーケティング専門AI「Codes Studio」のα版を提供開始': ('提供開始', '株式'), 'へやすぽアシスト、オンライン発達支援に関する研究演題が日本小児理学療法学会・日本臨床作業療法学会で採択': ('支援', '臨床'), 'TCG独自の課題解決フレームワーク「知・選・行」をベースに、経営者と同等の変革スキルを有する「部門経営者」を育成する体系的プログラム「部門経営者育成プログラム」提供開始': ('提供開始',), 'ORJ RACING、グランゲートモータースと連携し「FUJI-1 GP」に挑戦。Audi RS3 LMSで2027年のモータースポーツ活動へ': ('連携',), '【官公庁・大手企業・金融機関400超の組織が参加】国内最大規模のカーボンクレジット特化イベント「Carbon Credits Journal Forum 2026」アフターレポートを公開': ('大規模', '官公庁', '金融'), 'ポールトゥウィンホールディングス、上場15周年特別優待を拡充': ('上場', '拡充'), '株式会社アシスト、無料でAI検索への対応状況を可視化する「AI見つかる度診断」を提供開始。約3分で90項目をチェック': ('提供開始', '株式'), '株式会社アトムと福井県との産業振興に関する連携協定に基づく取り組み 福井県内こども食堂8施設にクリスマス限定寿司桶とオードブルを無料提供': ('連携協定', '協定', '株式', '連携'), 'アステナホールディングス、石川県の高校生を対象としたアントレプレナーシップ教育「事業計画コンテスト」に参画': ('事業',), '【埼玉県本庄市】本庄市社会福祉協議会が「PR TIMES 非営利団体サポートプロジェクト」に採択': ('福祉', '議会'), 'サイバーセキュリティクラウド、国内WAF運用監視サービス市場で2年連続売上金額シェアNo.1を獲得': ('売上',), '開業40周年の神立スノーリゾート、12月27日(日)にシーズン開幕': ('開業',), '留学キャリア、100万人以上が受検した「統合型人間力測定テスト」を就職支援に導入': ('支援', '統合'), "ハワイ大学、テネシー大学、IMGアカデミーへ――西岡良仁主催「Yoshi's CUP」の選手が学んだ英会話「マグナメソッド for アスリート」、ジュニアテニス選手に本格提供開始": ('提供開始',), 'スキルマネジメントシステム「スキルナビ」、Peachに導入': (), '企画から製造まで中学生に委ねる、亀有のジェラート店': (), 'もう紹介会社には頼らない!医療・介護特化型採用DXサービス『NURSY REACH(ナーシィリーチ)』、導入実績250社を突破': ('介護', '医療', '採用'), '「ふりふり冷感君 ポンチョ」と「ポップアップ着替えテント」が、福岡県の令和8年度トライアル優良商品等創出事業者制度に認定されました': ('事業', '制度'), '【コープぐんま】群馬県で生まれた赤ちゃんへのお祝い「はじめてばこ」、お届け累計25,000人を達成!': (), '【第6回イベント開催報告】自治体職員向けコミュニティ『小さなまちの未来フォーラム』|観光庁・文化庁と考える地域資源の磨き方': ('自治体',), 'ブルースタイル沖縄、一般社団法人「顔晴れ会」へ100万円を寄付。小児がんや難病と闘う子どもたちとその家族を支援': ('寄付', '支援'), '【12/26開催・参加費無料】北竜町での初回開催を経てスポーツ庁委託事業「eパラスポーツ講習会」を愛媛県松山市で開催、プログラムの詳細を公開': ('事業',), '【ワールド・スポーツ・サミット】世界スポーツ都市指標1位はロンドン、東京は15位(初日レポート)': (), '操作を覚えなくていい産業動物獣医師向け電子カルテ 日本初・国内唯一※のMCP対応': ('医師',), 'ユニオンテック、クリニックの改装に関する実態調査を実施。73.1%の開業医・クリニック経営者らが自院の改装を検討・実施': ('実態調査', '開業'), '【金沢彩の庭ホテル】能登のワインと石川の工芸から生まれる観光の新たな価値を、地元資本の“ホテル”がプロデュース': ('資本',), '【確定申告の税理士費用は年5万~10万円が最多】横浜市の個人事業主78人に調査!費用に満足している人は6割': ('人事',), '【IMAT2026】平均点が前年から8.8点上昇。イタリア国公立医学部共通試験の3年間の得点データを分析': ('公立',), '【開催報告】鳥取市が東京で企業と直接対話。エコプロSOCIAL2026への出展をきっかけに次の一歩へ': (), 'DX認定の取得支援の料金の公表を調査、請ける21者のうち、公式サイトに料金を載せていたのは5者、申請書の作成を含む一式は20万円から': ('公表', '支援', '料金'), '「来年の春、日本から1週間」と話しかけるだけでクルーズ探し!ベルトラ、「VELTRAクルーズ」をChatGPTとClaudeで提供開始': ('提供開始',), '新型キャンピングカーからEV、防災まで。創業31年のトイファクトリーが、旅の可能性をさらに広げた2026年を振り返り。ものづくりを原点に、次の挑戦へ': ('創業', '防災'), '【実態調査】専門家に相談した創業者の4割超が「もっと早く相談すればよかった」と回答一方で、個人事業主の7割超は一度も専門家に相談していない': ('実態調査', '人事', '創業'), '450年続く横手のかまくらを次世代へ「ゆきんこキズナの雪国えんにち」開催に向け2027年1月1日から支援募集': ('支援',), 'ホリイフードサービス、持ち帰り寿司業態「鮨桝」にてAIカメラのテスト導入を開始': ()}
ROUTINE_DEC29_0145_TITLES = frozenset(ROUTINE_DEC29_0145_CONTEXT)

def routine_dec29_0145_proof(t):
    # Exact reviewed publicity titles only. Never override material facts.
    context=ROUTINE_DEC29_0145_CONTEXT.get(t)
    if context is None or MATERIAL.search(t):return None
    check=t
    for word in context:
        check=check.replace(word,' ')
    if any(rx.search(check) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    return 'title_routine_dec29_0145',t

ROUTINE_DEC29_0245_CONTEXT = {'米軍が選んだ次期主力ライフルの原型が電動ガンに!M4カービンの後継「M7」の系譜となる『SIG AIR PROFORCE MCX SPEAR 13IN AEG TAN』2027年1月発売!': (), 'ブランド品専門の買取販売店『ギャラリーレア』九州エリアの拠点となる『福岡天神店』が2027年1月3日にオープン': ('オープン', '拠点')}
ROUTINE_DEC29_0245_TITLES = frozenset(ROUTINE_DEC29_0245_CONTEXT)

def routine_dec29_0245_proof(t):
    # Exact reviewed publicity titles only. Never override material facts.
    context=ROUTINE_DEC29_0245_CONTEXT.get(t)
    if context is None or MATERIAL.search(t):return None
    check=t
    for word in context:
        check=check.replace(word,' ')
    if any(rx.search(check) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    return 'title_routine_dec29_0245',t

# December 31 audit: only titles individually inspected after the 24-hour
# pause, and only the exact source URL. No context override or broader rules.
ROUTINE_DEC31_0350 = {'1月の限定ご朱印、「薬師如来」様・「真達羅(まだら)大将」様のご朱印を2027年1月1日より頒布開始【一畑山薬師寺】': 'https://prtimes.com/main/html/rd/p/000000062.000071311.html', '1週間の帰省は、榊の水替え7回分。留守の神棚に、やさしいかみさまの透明な「やさしい榊ミニ アクリル」を発売': 'https://prtimes.com/main/html/rd/p/000000041.000007789.html', '2027年もSTPRと!めておら・すにすて・とぅるりぷから和装姿のニューイヤーグッズが登場!': 'https://prtimes.com/main/html/rd/p/000000881.000059399.html', 'ABEMA初出演の赤西仁がゴルフ対決に参戦!三浦翔平&赤西仁、プライベートのゴルフ仲間を明かす!人気芸人も参加する豪華な交友関係とは?|『STAR CHIP GOLF season3』#1': 'https://prtimes.com/main/html/rd/p/000004589.000064643.html', 'AGM、Android 17搭載「AGM PAD P2 Active」新バージョンの予約販売を12月30日より開始': 'https://prtimes.com/main/html/rd/p/000000125.000133655.html', "BTSらアーティストたちが色を重ねたアート作品「THE SQUEEZE」が「BE@RBRICK」「たまごっち」に!『D'FESTA THE ORIGIN in TOKYO』公式グッズラインナップを公開": 'https://prtimes.com/main/html/rd/p/000000714.000022823.html', 'Billboard JAPAN編集長・高嶋直子 × Ryo’LEFTY’Miyata|ヒットはどのように生まれるのか? 音楽チャートの裏側と2027年の音楽トレンド': 'https://prtimes.com/main/html/rd/p/000000161.000104775.html', "COMFEE' 新年の暮らしを快適に。143L・198L冷凍庫スペシャルプライス販売中!": 'https://prtimes.com/main/html/rd/p/000000339.000115454.html', 'KOBEカウントダウンフェス2026-2027  日本初!夜空に「デコトラ」が出現、地上にはデコトラ約50台が大集合!約500機のドローンが描く光のアートで2027年へ': 'https://prtimes.com/main/html/rd/p/000000050.000111600.html', 'KOMOREBI、SNSで反響を呼んだデモ音源が待望のリリース!新曲「TAKE IT EASY」で描く、等身大の青春と自分らしい生き方。': 'https://prtimes.com/main/html/rd/p/000001862.000011969.html', 'NHK紅白歌合戦「紅白ファイヤーチャレンジ」新浜レオン、EIKU、杢代和人の炎の演出を『雷光炎舞かぐづち』が担当': 'https://prtimes.com/main/html/rd/p/000000052.000161977.html', 'Nozomi Lynが新作「Movies!」を12月25日配信発売。佐々木“コジロー”貴之との共同アレンジによる、オルタナティブ・ロックと80年代ニューウェーブが融合した疾走感のあるポップ&ロック作品': 'https://prtimes.com/main/html/rd/p/000000008.000093312.html', 'PixAI、コミックマーケット109で「世界からの年賀状」を展開――5カ国のクリエイターが描いた年賀状を会場とゆりかもめに掲出': 'https://prtimes.com/main/html/rd/p/000000125.000173726.html', 'STU48、結成10周年記念プロジェクト!広島市中心部で第2回フリーライブ開催!街なかで全力パフォーマンス': 'https://prtimes.com/main/html/rd/p/000000153.000136906.html', 'Snow Man 佐久間大介が『TickTockTalk♪』に登場!二度目の出演でブレゲ愛を語る。TOKYO FMにて2027年1月3日(日)より3週連続放送': 'https://prtimes.com/main/html/rd/p/000000114.000071130.html', 'TCKイメージキャラクター 横浜流星さんが来場!表彰式プレゼンターで東京大賞典を大いに盛り上げました!!': 'https://prtimes.com/main/html/rd/p/000000430.000039442.html', 'Wondershare、「TOKYO DIGICONX 2027」に出展!Filmora 16をはじめ、AI動画制作を支える3製品を紹介': 'https://prtimes.com/main/html/rd/p/000000993.000020603.html', '\\一年の締めくくりも、新年の始まりも資さんうどんで!/年末年始限定の「特大海老天」が主役の「七福年越しそば」「しあわせ新年うどん」を期間限定で販売!(店内飲食)': 'https://prtimes.com/main/html/rd/p/000000462.000037031.html', '\\金箔約240枚、高さ約1.6mの金屏風を特別展示/新春にふさわしい「黄金セレクション」が大丸福岡天神店にて1月13日から開催': 'https://prtimes.com/main/html/rd/p/000004149.000025003.html', '★イベント情報★うずまきマニアと怪魚が蠢く史上最恐のイベント!『伊藤潤二 POP UP STORE -うずまき&ギョ-』が福井で開催決定。■JUNJIITO': 'https://prtimes.com/main/html/rd/p/000000722.000073415.html', '「NPBジュニアトーナメント KONAMI CUP 2026」読売ジャイアンツJr.が4度目の優勝': 'https://prtimes.com/main/html/rd/p/000000193.000053820.html', '「OLIVE YOUNG」、世界的人気IP「ハリー・ポッター」と新年初コラボレーション。「OLIVE YOUNG Global」でも12月31日から1カ月間展開': 'https://prtimes.com/main/html/rd/p/000000006.000182597.html', '「『アークナイツ:エンドフィールド』 × 東武動物公園」が開催決定!': 'https://prtimes.com/main/html/rd/p/000010018.000016064.html', '「ウイスキーみくじ定期便」がYouTube番組「Nontitle(ノンタイトル)」で紹介!視聴者限定777口を受付中': 'https://prtimes.com/main/html/rd/p/000000275.000145472.html', '「世界三大料理はもう古い?」料理研究家ベリッシモ・フランチェスコが2050年の食文化を考察、注目の5候補を独自選出': 'https://prtimes.com/main/html/rd/p/000000012.000164934.html', '「大みそかは、売場がお祭り!」ビッグリブ小牧店・安城店、12月31日限りの「歳末大市」を開催 年内最後のお値打ち特価': 'https://prtimes.com/main/html/rd/p/000000025.000195696.html', '『あきばっか~の大阪 vol.2』開催!龍 / REAL AKIBA BOYZ、Romanとのコンビ「青春、破滅の豚野郎!」で優勝!': 'https://prtimes.com/main/html/rd/p/000001096.000060459.html', "『七つの大罪:Origin』年末年始を彩る大型アップデート「New Year's Festival」実施!原作屈指の人気キャラ「殲滅状態(アサルトモード)」メリオダスがついに登場!": 'https://prtimes.com/main/html/rd/p/000002690.000007736.html', '『超RIZIN.6 師走の尾張名古屋下剋上祭り』青木真也のMMA引退試合の相手は、かつて対戦した桜庭和志の長男・桜庭大世親子2代にわたる対戦を前に、桜庭親子のインタビュー動画を公開': 'https://prtimes.com/main/html/rd/p/000004583.000064643.html', '【2027年1月開催】AI導入をPoCで終わらせない。「AI時代のFDE人材活用ワークショップ」をオンラインで開催': 'https://prtimes.com/main/html/rd/p/000000019.000155883.html', '【K-1 WORLD MAX 2026大会事後レポート】コリセウが-70kg世界最強決定トーナメント制覇!永澤サムエル聖光が皇治を下し防衛成功、ブアカーオ引退セレモニーも開催': 'https://prtimes.com/main/html/rd/p/000000417.000030100.html', '【STPR】活動10周年を迎えたさとみ、初のソロツアーが開幕!『SATOMI UTATTEMITA TOUR 10th』': 'https://prtimes.com/main/html/rd/p/000000880.000059399.html', '【WILDSWANS×COLLECTORS】コードバンとホースバットストリップを贅沢に使用した「TONGUE」の2027年初売り限定別注モデルが登場': 'https://prtimes.com/main/html/rd/p/000000446.000008241.html', '【taskey STUDIO】12月新作マンガ3作品の連載がスタート': 'https://prtimes.com/main/html/rd/p/000000214.000012747.html', '【カレー好きからカレーのプロへ!】「カレー大學総合学部」を1月16日に開講!カレー大学院2026卒業記念キャンペーンとしてカレー大学院への進学などの特別コーチング開催。専門家を目指すなら今がチャンス!': 'https://prtimes.com/main/html/rd/p/000000851.000033279.html', '【コメントあり】3作連続でナレーションはJO1・河野純喜!<爆笑ネタ×他では見られない濃密トーク>の新感覚お笑い番組『ザ・コメデュアル3』': 'https://prtimes.com/main/html/rd/p/000005634.000029501.html', '【ショコラティエ パレドオール】ウイスキー好きの方に贈りたい!日本の蒸溜所の魅力を凝縮したショコラ': 'https://prtimes.com/main/html/rd/p/000000162.000014190.html', '【ダイアナ】まるで小さな羊のような愛らしさ。ふわもこバレエシューズがWEB・路面店限定から登場!': 'https://prtimes.com/main/html/rd/p/000000350.000047083.html', '【プラスダイアナ】HAPPY NEW SNEAKERS!新しい年は新しい一歩から。': 'https://prtimes.com/main/html/rd/p/000000348.000047083.html', '【ラジオアプリGERA】次世代パーソナリティ発掘番組「GERA NEXT」2027年1月担当は「群青団地」に決定~初回は1月7日(木)20時00分から~': 'https://prtimes.com/main/html/rd/p/000000289.000026953.html', '【入場無料】新春の奈良に全国グルメが大集合!バンビシャス奈良との特別コラボ企画も!「新春!全国うまいもんまつり2027 in 奈良」1月9日・10日開催': 'https://prtimes.com/main/html/rd/p/000000017.000057207.html', '【千葉・香取】農園野菜と千葉の恵みを一杯に。THE FARM初の「お雑煮付き宿泊プラン」を1月限定で販売': 'https://prtimes.com/main/html/rd/p/000000350.000020935.html', '【札幌・定山渓温泉 章月グランドホテル】蓋を開ける瞬間から始まる朝の愉しみ。朝食の器をリニューアルし、特製「二段重」での提供をスタート。': 'https://prtimes.com/main/html/rd/p/000002242.000019483.html', '【沖縄】白熱の「コマ回し大会」や沖縄の冬ならではの「琉球花めぐり」で、福も笑顔もメェ~いっぱい!': 'https://prtimes.com/main/html/rd/p/000000107.000019516.html', '【海浜幕張】蕎麦と喫茶「厨 蒼日」の年越しそばを、ご自宅で。八ヶ岳と尾花沢、2つの産地から選べるそばを12月30日31日の2日間限定で販売': 'https://prtimes.com/main/html/rd/p/000000022.000114473.html', '【秦野で働く人を元気に】マシンピラティススタジオRINNEが秦野で働く人を対象に80分無料体験モニター募集を開始': 'https://prtimes.com/main/html/rd/p/000000012.000192932.html', '【結果速報】キッズ&ティーンズを輝かせる新たな振付作品コンテストが開催! 16組の振付師が激突した『Legend Tokyo Youth』、初代王者はTOMOKA!': 'https://prtimes.com/main/html/rd/p/000000016.000046713.html', '【西武池袋本店】新年のご挨拶に、華やかな彩りを添える「お年賀スイーツ」': 'https://prtimes.com/main/html/rd/p/000002597.000031382.html', '【靴のヒラキ】新年恒例「お年玉市」開催決定!今年の目玉は、伝説の「180円キッズスニーカー」が復活!': 'https://prtimes.com/main/html/rd/p/000000058.000028560.html', 'かが屋主演の大人気ミステリードラマ『この動画は再生できません』がコミカライズ化!明日、2026年12月31日より連載開始!': 'https://prtimes.com/main/html/rd/p/000000495.000015126.html', 'にじさんじより新年の幕開けを彩る新グッズが2027年1月1日(金・祝)12時より発売!期間限定で送料負担キャンペーンも同時開催!': 'https://prtimes.com/main/html/rd/p/000001724.000030865.html', 'ものまね芸人・ほいけんたさんが西武園ゆうえんちにやってくる!1日限定イベント「ほい散歩」in 西武園ゆうえんちを2027年1月24日(日)に開催': 'https://prtimes.com/main/html/rd/p/000000404.000015664.html', 'アートを纏い、感性で選ぶ服。「NUUUII」2027年春夏コレクション、新作29品番が12月30日より一斉発売': 'https://prtimes.com/main/html/rd/p/000000990.000096544.html', 'キッザニア日本上陸20周年『キッザニア 20th プロジェクト』「チカとビータといっしょに仕事がしたい!」仲良し姉妹の夢を全力応援する特別企画を開催': 'https://prtimes.com/main/html/rd/p/000000454.000078157.html', 'ニフティ温泉ランキング2026で愛知県第2位に!名古屋大曽根駅徒歩5分の大曽根温泉湯の城♨コスパと食事が選ばれました': 'https://prtimes.com/main/html/rd/p/000000049.000155880.html', 'ハワイ発パワーストーン専門店「マルラニハワイ」より、強運と成功を願う2027年開運ブレスレット「LEGACY(レガシー)」新登場! 表参道店・ルクアイーレ店でも同時発売!': 'https://prtimes.com/main/html/rd/p/000001806.000006302.html', '不朽の名作RPG 『幻想水滸伝II』待望の舞台化 舞台「幻想水滸伝-デュナン統一戦争篇-」メインビジュアル第1弾&出演キャスト第2弾解禁!ナナミ役・伊藤理々杏をはじめとした注目のキャスト公開!': 'https://prtimes.com/main/html/rd/p/000009404.000016756.html', '世界累計発行部数6,500万部を突破した大人気漫画『ブルーロック』。アニメ・実写・舞台に続き、ついにミュージカル化!': 'https://prtimes.com/main/html/rd/p/000000024.000156060.html', '二十歳の晴れ姿を祝う「振袖ラベルの記念ワイン」、お祝いの席に寄り添うサプリメント『飲む日のそなえ』とのセットで発売': 'https://prtimes.com/main/html/rd/p/000000447.000032120.html', '京都・天橋立の老舗青果卸【宇野青果】が手がける、ブルーベリー×日本茶のノンアルコール飲料『CRAFT JAPANESE TEA ブルーベリー緑茶ティー』公式オンラインショップにて全国販売開始': 'https://prtimes.com/main/html/rd/p/000000002.000197281.html', '人気のお守りづくり体験「月替わりお守り袋」第7弾が登場 1月は「紅白梅」をテーマにした限定デザイン【一畑山薬師寺】': 'https://prtimes.com/main/html/rd/p/000000061.000071311.html', '出逢った人々に「時」を売り旅路をゆく、少女の物語――コミックブリーゼで好評連載中『トキウリウリコ』PV初公開': 'https://prtimes.com/main/html/rd/p/000001086.000049835.html', '創作品モール「あるる」、12月30日より新テレビCMを東海3県で放送開始': 'https://prtimes.com/main/html/rd/p/000000303.000144334.html', '尾崎世界観のポッドキャスト番組「なにが世界観だよな」、ABCラジオでスタート!': 'https://prtimes.com/main/html/rd/p/000000844.000040629.html', '山本雪菜・秋元優奈の18歳を祝う「ゆなゆな」初イベントを渋谷で開催 ゲストに森口優花さんが登場': 'https://prtimes.com/main/html/rd/p/000000467.000015757.html', '戸田公園のドライヘッドスパ「癒し~ぷ」、お得な回数券を導入 60分コースは1回あたり6,130円から': 'https://prtimes.com/main/html/rd/p/000000301.000161189.html', '捨てられるはずだった木の切れ端が、だるまに。廃材から生まれた「復活願いだるま」を発売': 'https://prtimes.com/main/html/rd/p/000000024.000135441.html', '新年の『荒野行動』はWコラボ!『進撃の巨人』第9弾&『東京リベンジャーズ』第5弾が同時開幕!': 'https://prtimes.com/main/html/rd/p/000000713.000071247.html', '書評家・杉江松恋氏が、作家に創作の裏側を聞くオンラインイベント「作家指定席『あなたの本が好きだから』」を1月24日に theLetter で開催|ゲストは木野寿彦氏': 'https://prtimes.com/main/html/rd/p/000000220.000037666.html', '東京・大手町の酒蔵併設バー「haccoba {kankan}」で、クラフトサケ2時間飲み放題の「フリーフロープラン」を開始!1名から当日OK、おつまみ付きで1人5,500円': 'https://prtimes.com/main/html/rd/p/000000090.000061904.html', '柴又帝釈天への初詣に、新春のごちそうを。船橋屋が2027年1月1日よりお正月限定ランチを提供': 'https://prtimes.com/main/html/rd/p/000000476.000030085.html', '次世代ラッパーを発掘するオーディションプロジェクト番組『RAPSTAR 2026』優勝は三重県出身の23歳・MADEINBEN10!シリーズ史上最多12,953人の頂点に立ち活動資金1,000万円獲得': 'https://prtimes.com/main/html/rd/p/000004587.000064643.html', '氣志團、MONGOL800ら20組が出演!世代を横断した温かな音楽フェス「SAMURAI SONIC vol.8」が大盛況で閉幕 終演後にvol.9を来年、幕張メッセで開催決定を発表': 'https://prtimes.com/main/html/rd/p/000000010.000171458.html', '渡辺謙が「Sky presents 柿澤勇人のカキノキ坂ラジオ」に登場!柿澤勇人との共演作の撮影秘話など裏話が続々と明らかに!?': 'https://prtimes.com/main/html/rd/p/000000841.000040629.html', '経営者コミュニティ「AKEY会」、1月6日に東京・新宿で経営者100人規模の大新年会を開催へ': 'https://prtimes.com/main/html/rd/p/000000045.000069673.html', '罪悪都市プリズン戦略RPG『無期迷途』12/29(火)よりイベント「銃火、鉛、そして薔薇」開催中!新S級コンビクト「アランチャ」が登場!西区の「ゴッドマザー」への直通番号も公開': 'https://prtimes.com/main/html/rd/p/000000066.000106768.html', '静岡の未来へ、バトンをつなぐ一杯。静岡PARCOがプロデュースする特別なクラフトビールが誕生!Teenage Brewing × Whiskey & Co.とのコラボレーション!': 'https://prtimes.com/main/html/rd/p/000004218.000003639.html', '飲食店予約サービス「food back」、アンバサダー企画・運営によるサウナイベントを開催': 'https://prtimes.com/main/html/rd/p/000000038.000054688.html', '鹿島アントラーズユースが「第50回 日本クラブユースサッカー選手権(U-18)大会」で優勝、大会連覇を達成!': 'https://prtimes.com/main/html/rd/p/000000333.000087317.html'}

def public_certification_title(t):
    # The Osaka City tier is an official certification distinct from its
    # annual awards, with potential procurement and financial benefits.
    return '大阪市女性活躍リーディングカンパニー' in t and '認証' in t and any(x in t for x in ('取得','認証を受け','認証され','認証を更新'))

def routine_dec31_0350_proof(t,url):
    if ROUTINE_DEC31_0350.get(t)!=url:return None
    if any(rx.search(t) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    return 'title_routine_dec31_0350',t

# January 1 review: individually checked routine promotions/entertainment.
# Exact normalized title plus URL only; keep all material and policy vetoes.
ROUTINE_JAN1_0450 = {
    '2026年下半期、本当に売れた服は?約17.8万枚の販売実績から紐解く、antiquaの人気商品ランキングTOP10': 'https://prtimes.com/main/html/rd/p/000000985.000096544.html',
    '2027年の恵方は「北北西」。日本料理 有栖川の恵方巻3種、予約受付中': 'https://prtimes.com/main/html/rd/p/000000400.000165726.html',
    '2027年最初の新作はステーキ!人気の「作って!」シリーズ最新作『作って!ステーキ』がNintendo Switch/Steamで予約受付中!': 'https://prtimes.com/main/html/rd/p/000000173.000009163.html',
    'Mellow、楽曲の二次創作を歓迎する「黒猫ファミリー大賞」第1回を開催。賞金10万円': 'https://prtimes.com/main/html/rd/p/000000093.000161935.html',
    'UQIYO、英語ライフスタイルメディア「The Raven Reports」の表紙特集に登場': 'https://prtimes.com/main/html/rd/p/000000031.000069490.html',
    'italki、一年の語学学習を振り返る「New Year Refresh 2027」を開催': 'https://prtimes.com/main/html/rd/p/000000016.000156716.html',
    'k4senプロデュースのVTuberブランド「UltraLMTM」、1月1日よりPatch1.2始動。2月には初のオフラインイベントを開催': 'https://prtimes.com/main/html/rd/p/000000256.000041650.html',
    '◢◤働きがいを高める対話を、36枚のカードで。『エンゲージメントスキルカード』が完成 1on1・チームミーティング・研修で使える質問例シートつき': 'https://prtimes.com/main/html/rd/p/000000092.000116406.html',
    '「D.baguette by parigot & DIA」看板商品“天白食パン”生地に大山ハムのベーコン×パルメザンチーズを合わせた1月新商品「ベーコンチーズ」を2027年1月3日より発売': 'https://prtimes.com/main/html/rd/p/000000231.000063870.html',
    '「LOVEBOAT」から、ストリートスタイルを彩る新作ボディバッグが登場!アイコニックなブランドロゴとメッシュデザインがアクセント。毎日のファッションを自分らしく楽しめる全4カラーを展開。': 'https://prtimes.com/main/html/rd/p/000000444.000085881.html',
    '『PSO2 ニュージェネシス ver.2』『PICO PARK』とのコラボ開催決定!': 'https://prtimes.com/main/html/rd/p/000007955.000005397.html',
    "『PSO2 ニュージェネシス ver.2』期間限定クエスト「ハッピーサンライズ!'27」追加!": 'https://prtimes.com/main/html/rd/p/000007958.000005397.html',
    '『ありふれた職業で世界最強 リベリオンソウル』×アニメ『この素晴らしい世界に祝福を!』コラボ開催決定!': 'https://prtimes.com/main/html/rd/p/000001679.000036635.html',
    '『ゼンレスゾーンゼロ』Ver.3.5「われらの時代に」が1月13日(水)にリリース!ロスカリファの記念日と黄金の日の二つの祭典を祝して': 'https://prtimes.com/main/html/rd/p/000000486.000096124.html',
    '『プロサッカークラブをつくろう! ロード・トゥ・ワールド』イタリアリーグのスーパースターが登場する “SUPER STAR FES LEGEND” 開催!': 'https://prtimes.com/main/html/rd/p/000007959.000005397.html',
    '【2027年1月21日・25日】ウィーン・フィルの俊英ソフィー・デルヴォー、東京フィルハーモニー交響楽団の1月定期演奏会に指揮者として初登場!': 'https://prtimes.com/main/html/rd/p/000000143.000053202.html',
    '【CELORABY】新年を記念した「LUCKY BOX」の販売開始!人気商品が最大43%OFF': 'https://prtimes.com/main/html/rd/p/000000024.000158976.html',
    '【DRIMAGE プレスリリース】『パズルSEVENTEEN』WONWOOの復帰記念イベントを開催': 'https://prtimes.com/main/html/rd/p/000000101.000162216.html',
    '【QUONチョコレート 2027バレンタイン】コラボピレーネ第3弾が登場!一口サイズが嬉しい「プティテリーヌ」など新作がラインナップ': 'https://prtimes.com/main/html/rd/p/000000009.000156684.html',
    '【えびそば一幻】監修!濃厚えびつけめん、14日間の期間限定販売!': 'https://prtimes.com/main/html/rd/p/000000207.000177867.html',
    '【ワカモノリサーチ調査】令和の若者!お年玉をもらっていい年齢は18歳まで!約半数が回答!': 'https://prtimes.com/main/html/rd/p/000000288.000162122.html',
    '【先着10社】月5万円で営業相談し放題「カチトル顧問」モニター募集': 'https://prtimes.com/main/html/rd/p/000000008.000193390.html',
    '【兵庫・加古川】新年会は牡蠣小屋で。アリオ加古川「カキダオレ」、38日間限定の海鮮BBQがWEB予約受付開始': 'https://prtimes.com/main/html/rd/p/000001272.000045400.html',
    'お宮参りの産着、購入とレンタルが同率32.5%。初めてのお宮参りでも準備しやすい、オンライン産着レンタルという選択肢': 'https://prtimes.com/main/html/rd/p/000000142.000163515.html',
    'オンラインから店頭へ。女性に寄り添う充電ブランド「RORRY(ロリー)」、ヨドバシカメラ6店舗で店頭販売を開始': 'https://prtimes.com/main/html/rd/p/000000200.000159488.html',
    'カフェインの量で選べる3種のコーヒー「SUIGYOKU(翠玉)」、公式サイトで一般販売を開始': 'https://prtimes.com/main/html/rd/p/000000002.000197523.html',
    'パワーハウスジム札幌ジャパン、筋トレ初心者に向けた男性限定グループセッションを1月9日から定期開催': 'https://prtimes.com/main/html/rd/p/000000010.000183999.html',
    'リナシェンテ、CareTEX広島’27に出展 夢歩・ルネチェアなど5製品を体験': 'https://prtimes.com/main/html/rd/p/000000010.000188494.html',
    '冬休み、クレーンゲームで本物の宝石との出会いを! クレーンゲーム専門店「エブリデイ」に新景品「ひみつの宝石箱」が12月31日(木)より登場!': 'https://prtimes.com/main/html/rd/p/000000442.000024989.html',
    '加賀美ハヤト(VTuberグループ「にじさんじ」所属)、YouTubeチャンネル登録者数100万人突破!': 'https://prtimes.com/main/html/rd/p/000001715.000030865.html',
    '和装専門スタジオの東京装苑、日本の装いをめぐるウェブマガジン「和装文化」を創刊': 'https://prtimes.com/main/html/rd/p/000000002.000197525.html',
    '幅広・太めの結婚指輪にも「快適な着け心地」を。機能性ジュエリー「serensway」が美しさと実用性を両立': 'https://prtimes.com/main/html/rd/p/000000004.000189414.html',
    '年越しそばは「ずずず」と啜って、踊る。蕎麦をすする音から生まれた「ずずずダンス」公開、「年越しずずず」の参加者を1月1日まで募集': 'https://prtimes.com/main/html/rd/p/000000008.000190398.html',
    '新年のスイーツ初めは、和の味わいを楽しむチーズタルトで。PABLO mini「いちご大福」「とろける紅芋」が期間限定で登場!': 'https://prtimes.com/main/html/rd/p/000000115.000012783.html',
    '日本エクスレディア、E17 LED電球「S100N」のAmazon.co.jpでの一般販売を決定': 'https://prtimes.com/main/html/rd/p/000000042.000173067.html',
    '日本エクスレディア、E26 LED電球「D180D」のAmazon.co.jpでの一般販売を決定': 'https://prtimes.com/main/html/rd/p/000000041.000173067.html',
    '日本エクスレディア、E26 LED電球「D180N」のAmazon.co.jpでの一般販売を決定': 'https://prtimes.com/main/html/rd/p/000000040.000173067.html',
    '早稲田佐賀中「新思考入試」に5名合格!1月・2月入試にも1対1で伴走するオンライン完全個別指導塾Soleado、新年度生を募集中': 'https://prtimes.com/main/html/rd/p/000000013.000166070.html',
    '暮らしのなかに、自分の神社。参拝と祈りで育てる「デジタルの神社」アプリ『8000000(やおよろず)』、公式サイトを公開': 'https://prtimes.com/main/html/rd/p/000000002.000164366.html',
    '炊きたての釜飯が、早くも500杯。― 別府・ひょうたん温泉の新作「釜飯」3種が500杯を突破': 'https://prtimes.com/main/html/rd/p/000000110.000172433.html',
    '爽快パズルゲーム『刀剣乱舞ぱずぎり』「レア 山姥切国広(新年を寿ぐ丁未)」「山伏国広(迎春の未)」「堀川国広(迎春の未)」が1月1日より期間限定ピックアップ召喚に登場!': 'https://prtimes.com/main/html/rd/p/000006703.000032953.html',
    '算数・数学の「分からない」を図と動きで理解へ。横浜の学習塾BREST、塾生向けAI学習アプリに「図解モード」': 'https://prtimes.com/main/html/rd/p/000000003.000197405.html',
    '経営者コミュニティ「AKEY会」、日本KFC元CMO・サンマルクカフェ元代表取締役社長の小山典孝氏を迎え、1月18日に東京で15名限定の経営者会食を開催': 'https://prtimes.com/main/html/rd/p/000000052.000069673.html',
    '経営者コミュニティ『AKEY会』、2026年12月イベントレポートを公開。全開催回に年商10億円以上の企業の社長が参加': 'https://prtimes.com/main/html/rd/p/000000056.000069673.html',
    '謎のお面ダンスアーティスト「O-MENZ」の自己紹介ソングがREBOOT!13th Single「We are (Additional ver.)」を2026年の締めくくりとなる大晦日に配信開始!': 'https://prtimes.com/main/html/rd/p/000001090.000060459.html',
    '赤江珠緒が約1年ぶりにゲスト出演!小3になった娘とのハワイ珍道中!?を語る。『大吉ポッドキャスト いったん、ここにいます!』': 'https://prtimes.com/main/html/rd/p/000002394.000003392.html',
    '赤西仁&ダイアン・津田、出会いのきっかけはオリエンタルラジオ・藤森慎吾!?三浦翔平&赤西仁、ベストスコア158の西澤アナの一打にその場で倒れ込む!鈴木愛理も驚き「私よりうまい」': 'https://prtimes.com/main/html/rd/p/000004590.000064643.html',
    '通常販売価格165万円のコルムが107万8千円から。コルム、カルティエ、ロレックスなどヴィンテージウォッチ20本が揃う新春特別オークションを1月1日(金)9時より開催。': 'https://prtimes.com/main/html/rd/p/000000949.000016079.html',
}

def routine_jan1_0450_proof(t,url):
    if ROUTINE_JAN1_0450.get(t)!=url:return None
    if any(rx.search(t) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    return 'title_routine_jan1_0450',t

# January 2: finite exact titles reviewed after the 24-hour pause.
# The URL and normalized title must match, and all existing safeguards apply.
ROUTINE_JAN2_0503 = {
    'AI不動産投資のRENOSY、江口洋介さん・池田エライザさん出演の新CMを含む計3篇を公開': 'https://prtimes.com/main/html/rd/p/000000445.000021066.html',
    'App Store/Google Play向けアプリゲーム「キングダム 覇道」に新武将「昌平君」登場!合計2,027名様に豪華賞品がもらえるSNSキャンペーンも開催!': 'https://prtimes.com/main/html/rd/p/000002452.000051316.html',
    'Apple Watchバンド専門店「BELTIES」、東急プラザ原宿「ハラカド」で期間限定POPUPを1月7日~13日に開催!限定50個の福袋も展開!': 'https://prtimes.com/main/html/rd/p/000000060.000046265.html',
    'Awichとオーケストラの共演豪華客演を迎えた「Red Bull Symphonic」横浜公演のライブ映像を無料公開!': 'https://prtimes.com/main/html/rd/p/000000319.000049143.html',
    'SAKE Bar Hotel ASAKUSAが「浅草 木馬館」とコラボ 日本文化を体験できる大衆演劇×宿泊プランを販売': 'https://prtimes.com/main/html/rd/p/000000446.000046799.html',
    'STU48、結成10周年イヤーが開幕!「紅白出場」を目標に掲げ、3年連続のカウントダウンライブで新年の幕開!!': 'https://prtimes.com/main/html/rd/p/000000154.000136906.html',
    'VAPによるラジオ番組「DENGEKI VAP★ON」、第三弾パーソナリティはトップシークレットマンが担当!毎週月曜日24:00からOA。': 'https://prtimes.com/main/html/rd/p/000000229.000034440.html',
    'enish、『五等分の花嫁』 の完全新作ゲーム「五等分の花嫁 クインテットメモリアル」 制作決定!': 'https://prtimes.com/main/html/rd/p/000001127.000012086.html',
    '◢◤「折れない心」より、しなやかに立ち直る力を。『図解 科学でわかった レジリエンス大全』1月15日発売決定、予約受付を開始。電子ブックKindle版先行販売!': 'https://prtimes.com/main/html/rd/p/000000093.000116406.html',
    '★【大丸梅田店7階】「おさるのジョージ展~きみがいるから毎日楽しい~」2027年1月6日(水)から開催!': 'https://prtimes.com/main/html/rd/p/000004117.000025003.html',
    '★新春ルーレット★最大1,000ポイント!ハズレ無し!電子書籍の購入でポイントやクーポンが当たる!【漫画全巻ドットコム】': 'https://prtimes.com/main/html/rd/p/000001298.000005279.html',
    '☆2027年の節分は2月3日!!☆  でん六新TVCM「メリー鬼と一緒にフォークダンス」篇 1月4日(月)より放送開始': 'https://prtimes.com/main/html/rd/p/000000015.000087248.html',
    '「ぶいすぽっ!」初となる全国キャラバンを通じて、過去最大のステージとなる「GMOアリーナさいたま」へ!『ぶいすぽっ!フェス 2027』開催決定': 'https://prtimes.com/main/html/rd/p/000000729.000044525.html',
    '「わたしの朝は二回、目覚める。」トクホでおなかの調子を整える「坂元のりんご黒酢」新TVCM、2027年1月1日より放映開始!': 'https://prtimes.com/main/html/rd/p/000000015.000138862.html',
    '「高校三年生」第68回日本レコード大賞・日本作曲家協会名曲顕彰受賞、9年ぶりテレビ生放送歌唱': 'https://prtimes.com/main/html/rd/p/000005280.000019470.html',
    '『AIを育てる仕事術』を出版|生成AIとともに170ページの実用書を制作': 'https://prtimes.com/main/html/rd/p/000000009.000176066.html',
    '『アリス・ギア・アイギス』アクトレス6人の振袖が新登場!さらに最大55回分の無料スカウトも実施中!': 'https://prtimes.com/main/html/rd/p/000002132.000004473.html',
    '『オーバーロード』原作のスマホゲーム「MASS FOR THE DEAD」でイベント『失くした記憶のその先へ』を開催!【過去を纏う者】番外席次が新登場!': 'https://prtimes.com/main/html/rd/p/000000056.000121834.html',
    '『キングダム 乱 -天下統一への道-』新武将『UR/LG藺相如』が登場!『新春大戦-乱- 2027』第1弾が開催中!': 'https://prtimes.com/main/html/rd/p/000000198.000040522.html',
    '『勝利の女神:NIKKE』コミックマーケット109出展レポート!新SSRニケ「ドロシー:ゴッデス」の特殊募集が本日スタート!': 'https://prtimes.com/main/html/rd/p/000000154.000145037.html',
    '『東方幻想エクリプス』正月衣装の霧雨魔理沙が登場!育成イベント「一筆入魂!魔理沙の迎春ドリームアート」開催!': 'https://prtimes.com/main/html/rd/p/000001211.000001290.html',
    '『異世界のんびりライフ』×『狼と香辛料 MERCHANT MEETS THE WISE WOLF』コラボ開催!SSR「ホロ」が無料で仲間に!合計60回分の無料抽選券やお正月限定着物スキンも登場!': 'https://prtimes.com/main/html/rd/p/000000106.000073033.html',
    "『白猫プロジェクト NEW WORLD'S』2027年お正月イベント開催!「BRAND NEW YEAR:CHRONICLE 2027!! ~キャッチ・メェ~・イフ・ユー・金~」": 'https://prtimes.com/main/html/rd/p/000002131.000004473.html',
    '『魔界戦記ディスガイアRPG ~最凶魔王決定戦!~』MAPイベント「午年の逆襲」開催決定!': 'https://prtimes.com/main/html/rd/p/000000671.000080650.html',
    '『黒子のバスケ Street Rivals』新年イベント開催!「LAST GAME 紫原」の期間限定スキン登場!さらに、クーポン消費で超お得なクーポン還元も!': 'https://prtimes.com/main/html/rd/p/000000213.000068357.html',
    '【2027年1月スタート】P・SPOリラクゼーションで毎月お得な2つの新企画がスタート!': 'https://prtimes.com/main/html/rd/p/000000733.000004256.html',
    '【2027年1月号】俳優として活躍する伊原六花さんが『PLACOLE&DRESSY』のカバーモデルとして登場!': 'https://prtimes.com/main/html/rd/p/000001213.000021126.html',
    '【2027年最新版】新年度の生徒募集に間に合う!最新の指導法と生徒募集法を4日間で学ぶ無料イベント『オンライン教室サミット2027|春募集編』開催': 'https://prtimes.com/main/html/rd/p/000000015.000118361.html',
    '【HAPPY NEW YEAR CAMPAIGN】3か月100円で聴き放題!!': 'https://prtimes.com/main/html/rd/p/000003813.000022425.html',
    '【ももいろ歌合戦レポート】ももクロ含む109名の『Yes! 東京』でアイドルメドレー開幕!百田夏菜子による『ももたわんだーらんど』が話題に!五木ひろしが4年ぶりに会場にサプライズ生登場': 'https://prtimes.com/main/html/rd/p/000004592.000064643.html',
    '【アニメ化してほしいマンガランキング2027】ノミネート!!気になるあの娘は元アイドル......で幽霊!?『見えてますよ! 愛沢さん』が今ならなんと3巻分完全無料で読める!': 'https://prtimes.com/main/html/rd/p/000001087.000049835.html',
    '【グランプラス】ショコラで笑顔に! ショコラティエ渾身の2027バレンタインコレクション': 'https://prtimes.com/main/html/rd/p/000000015.000070458.html',
    '【メルキュール沖縄那覇】15周年記念★第一弾!冬から春へ、季節を味わう創作ビストロランチ': 'https://prtimes.com/main/html/rd/p/000001230.000052177.html',
    '【ランコム】2027年の幕開けを祝う「ニューイヤー ビューティー フォーチューン」を全国百貨店カウンターにて開催。期間限定:2027年1月1日(金)~1月24日(日)': 'https://prtimes.com/main/html/rd/p/000000352.000012459.html',
    '【一級建築士 学科対策】新年一発目!オンラインイベントのご案内': 'https://prtimes.com/main/html/rd/p/000003450.000021078.html',
    '【中学受験】過去問で見つかった課題を、プロ講師と個別に解決。「過去問特訓」受講者向けフォローアップキャンペーンを1月より開始': 'https://prtimes.com/main/html/rd/p/000000003.000194729.html',
    '【先着500名にドリンク無料券をプレゼント】完全審査制マッチングアプリ「Hills high」とEspresso D Works 虎ノ門ヒルズ店が新春コラボ!1月4日よりスタート': 'https://prtimes.com/main/html/rd/p/000000028.000179658.html',
    '【北湯沢 ホロホロ山荘】1月1日(金・祝)~5日(火)の5日間限定♪お正月はワンちゃんも華やかに晴れ着姿で記念撮影!': 'https://prtimes.com/main/html/rd/p/000002245.000019483.html',
    '【十四代6種・新政3種・而今2種】「龍泉」「双虹」「龍月」「万虹」が一堂に。希少酒11種を味わう『超希少酒の会』を1/31に新宿で開催|日本酒原価酒蔵 新宿総本店': 'https://prtimes.com/main/html/rd/p/000000617.000055180.html',
    '【失われた青春を取り戻せ!】男子校出身エンジニアが生成AIで妄想を現実に!? 全ヒロインフルボイス・無料ブラウザ恋愛ゲーム『今年は、きみと、石神井日和』を公開': 'https://prtimes.com/main/html/rd/p/000000220.000004876.html',
    '【宮城県限定】今すぐ使える眼鏡市場の『2割増商品券』を2027年1月11日(月・祝)まで販売中!': 'https://prtimes.com/main/html/rd/p/000000343.000096543.html',
    '【抽選で3,000名様に現金10,000円が当たる】眼鏡市場「初売2027」を2027年1月1日(金・祝)より開催!': 'https://prtimes.com/main/html/rd/p/000000344.000096543.html',
    '【本日12/31放送】NHK紅白歌合戦、新浜レオン「紅白ファイヤーチャレンジ」の炎の演出を『雷光炎舞かぐづち』が担当': 'https://prtimes.com/main/html/rd/p/000000059.000161977.html',
    '【東京オートサロン2027】Honda公認「シビック タイプR」サッカーボールが会場で販売スタート。CAMSHOP.JPブースNo.602で取り扱い決定': 'https://prtimes.com/main/html/rd/p/000001627.000040971.html',
    '【東急Sレイエス フットボールスクール】無料体験受付中!': 'https://prtimes.com/main/html/rd/p/000000538.000059271.html',
    '【沖縄・古宇利島】沖縄・古宇利島「One Suite Hotel & Resort」2027年新春限定の特別宿泊プランを1月1日より販売開始': 'https://prtimes.com/main/html/rd/p/000000043.000050235.html',
    '【登別 石水亭】北海道の旅をちょっと贅沢に。料理長おすすめの一品料理を販売中': 'https://prtimes.com/main/html/rd/p/000002243.000019483.html',
    '【秋田・道の駅かづの】冬の祭典「焚き火&キャンドルナイト」を2月6日(土)に開催!': 'https://prtimes.com/main/html/rd/p/000000004.000174535.html',
    '【緑の風リゾート/森のソラニワ】北湯沢の冬を遊び尽くす3つの体験アクティビティ付き宿泊プランが登場!': 'https://prtimes.com/main/html/rd/p/000002244.000019483.html',
    '【近江ちゃんぽん亭】お正月限定「年明けちゃんぽん」2027年1月1日(金)より販売開始!': 'https://prtimes.com/main/html/rd/p/000000229.000019783.html',
    '【電子版で更にお求めやすく!】”最強の応援本”「大開運BOOK2027」が電子化! 松岡修造の【日本一熱い応援】や開運のためのたくさんのヒントを、いつでもスマホで、PCでチェック!': 'https://prtimes.com/main/html/rd/p/000001424.000072639.html',
    '【BS日テレ】最新作公開記念!『グリーンランド―地球最後の2日間―』『ビーキーパー』大ヒットアクション2作品を無料放送!': 'https://prtimes.com/main/html/rd/p/000001164.000125910.html',
    'とどめない欲望で満たして。ひと塗りの快感を味わって。アフターグローコレクションより贅沢なうるおいと高いケア効果を兼ね備えたリップグロス・唇用美容液「アフターグロー リップジュレ」が登場<本日予約開始>': 'https://prtimes.com/main/html/rd/p/000000517.000022808.html',
    'わらび座、故・栗城宏の『セロ弾きのゴーシュ』を横内謙介の新演出で上演 1月16日から秋田・あきた芸術村で': 'https://prtimes.com/main/html/rd/p/000000015.000097097.html',
    'アイマスクが、あなた専属のAI睡眠コーチに!遮光も、音楽も、睡眠記録もこれひとつ。1つで3役の「Xone」が登場!': 'https://prtimes.com/main/html/rd/p/000000114.000184990.html',
    'オトクがメェーいっぱい!ノジマ初売2027開催!': 'https://prtimes.com/main/html/rd/p/000000142.000163436.html',
    'ゲームアプリ『ヒプノシスマイク -Alternative Rap Battle-』『オトメイト』とのコラボイベント「出張!オトメイト宣伝部 Part1~終遠のヴィルシュ & 薄桜鬼 真改~」': 'https://prtimes.com/main/html/rd/p/000000371.000053906.html',
    'ゲームフリークの洗濯ゲーム『雨のちハレ女』×「おもちゃのハローマック」コラボを本日より開催!': 'https://prtimes.com/main/html/rd/p/000000010.000046977.html',
    'コトダマン年末年始イベント「コトダマンの冬2026-2027“初春の光、天つ空から”」12月31日(木)より開催!': 'https://prtimes.com/main/html/rd/p/000000910.000025121.html',
    'コレクションも推し活も、飾り方で価値が変わる。日本製ディスプレイシリーズ「ピタミセ」始動': 'https://prtimes.com/main/html/rd/p/000000028.000178570.html',
    'セブン‐イレブンの人気商品がスクイーズに!セブン‐イレブンアプリ限定「買うほどランクアップチャレンジ」開催': 'https://prtimes.com/main/html/rd/p/000001449.000155396.html',
    'ダウンタウン 浜田雅功をビジュアルモデルに起用したビームスのクラシックロゴアイテムを1月9日(土)から発売': 'https://prtimes.com/main/html/rd/p/000001058.000012471.html',
    'プーマ、SEVENTEENのJEONGHANをアジア太平洋地域のブランドアンバサダーに起用 ソウルで撮影したJEONGHANとの初の「SUEDE」キャンペーンを公開': 'https://prtimes.com/main/html/rd/p/000000399.000010697.html',
    'マッチング率No.1の価値観マッチングアプリ「with」新年の良縁を後押し!「良縁祈願キャンペーン」を開催2027年1月1日(金)~1月31日(日)': 'https://prtimes.com/main/html/rd/p/000000209.000089025.html',
    'マブラヴ最新作『マブラヴ ガールズガーデン』新イベント【募る想いに酔いしれて】前半開始!新SSR「ドロテア・カークランド」登場!': 'https://prtimes.com/main/html/rd/p/000006698.000032953.html',
    'メロンブックスは「メロブ冬の大感謝祭2027」を開催いたします': 'https://prtimes.com/main/html/rd/p/000000018.000173240.html',
    'リップメイクに、妥協なき新基準を。緻密なラインからドラマチックな立体感まで、すべてを1本で叶えるマルチユースなリップライナーに、NARSならではのモダンな新4色が追加登場<本日予約開始>': 'https://prtimes.com/main/html/rd/p/000000518.000022808.html',
    'ロフテー、今年の漢字「祥」を早くも発表 ~書道家・武田双雲氏による書で、新年の幕開け~': 'https://prtimes.com/main/html/rd/p/000000057.000021054.html',
    'ロンシャン、“ロンシャン・ホース”を描いたトゥレンヌ・シュヴァレローとの絆を懐古し、ペーパークラフト絵本に着想を得たグリーティングカードを公開': 'https://prtimes.com/main/html/rd/p/000000149.000017782.html',
    'ヴァイオリニスト、石田泰尚率いる「石田組」2027年全国ツアーのスケジュールを発表': 'https://prtimes.com/main/html/rd/p/000003648.000012949.html',
    '中古車情報メディア『カーセンサー』新CM GLAYの名曲『誘惑』MVをオマージュ 菜々緒さん&ロバート秋山さんが本家さながらのロックパフォーマンスHISASHIさん愛用のギターもCMに登場!': 'https://prtimes.com/main/html/rd/p/000003295.000011414.html',
    '元日付スポーツ報知に松井新監督新春インタビュー&織田翔希投手独占インタビュー': 'https://prtimes.com/main/html/rd/p/000001074.000071317.html',
    '冬のひと息を、たんぱく習慣に。美容プロテイン「タンパクオトメ カカオミルクティー」2027年1月1日より発売開始': 'https://prtimes.com/main/html/rd/p/000000047.000096373.html',
    '冬の石垣島を食べ歩こう!石垣牛・島魚・八重山そばがお得に。てっぺんグループ5店舗合同「冬の感謝祭」を開催': 'https://prtimes.com/main/html/rd/p/000000012.000173749.html',
    '安全地帯 45周年ツアー開催決定!!~「玉置浩二が安全地帯になる最後の日。」': 'https://prtimes.com/main/html/rd/p/000003647.000012949.html',
    '戸田恵梨香×加瀬亮『SPEC』&鈴蘭高校の頂点を懸けた『クローズ』「ABEMA」にて両シリーズの劇場版6作品を3週連続無料配信!2027年1月4日(月)から毎週2作品ずつ登場': 'https://prtimes.com/main/html/rd/p/000004563.000064643.html',
    '投資デビューで現金3,000円プレゼント!【オルタナバンク】「初回投資応援プログラム」開催中!': 'https://prtimes.com/main/html/rd/p/000000997.000013809.html',
    '探索ホラーが、ボス戦で2ボタンの音ゲーに変わる。『Aiya Desire』をSteamで発売': 'https://prtimes.com/main/html/rd/p/000000003.000176394.html',
    '新年は暮らしも備えも見直そう。KEYUCA「2027年NEW YEAR フェア」1月1日(金)から開催!': 'https://prtimes.com/main/html/rd/p/000000710.000042258.html',
    '明けましておめでとうございます【一年の計は元旦にあり!今年は広報を究めよう!】広報実務スキル約50項目を最短7.5時間でお得に一気に学ぶ人気講座「広報PRスペシャリスト養成速習コース」新年キャンペーン': 'https://prtimes.com/main/html/rd/p/000000852.000033279.html',
    '星ひとみの天星術で読み解く2027年の開運特集を公開!12の天星タイプ別に三が日のおすすめの過ごし方やパワースポットを紹介': 'https://prtimes.com/main/html/rd/p/000000346.000021008.html',
    '本日開催!KOBEカウントダウンフェス2026‐2027  日本最大級のイルミネーション×ドローン×DANCE PARTY×MUSIC×エンターテインメントで新年を迎えよう': 'https://prtimes.com/main/html/rd/p/000000049.000111600.html',
    '本格モバイルレーシングゲーム『レーシングマスター』に、フェラーリが誇る伝説のスーパーカー「Ferrari Enzo」が登場!': 'https://prtimes.com/main/html/rd/p/000000712.000071247.html',
    '桃屋の企業メッセージ「FOOD IS LOVE」新CMが完成!': 'https://prtimes.com/main/html/rd/p/000000006.000100941.html',
    "櫻坂46・日向坂46 応援【公式】音楽アプリ『UNI'S ON AIR』で「UNI’S ON AIR 26⊿27」が開催中!": 'https://prtimes.com/main/html/rd/p/000000031.000170187.html',
    '母80代 VS.娘50代! 実録コミック『毒々ばあちゃん 本日も爆走中!』2027年1月1日より配信スタート': 'https://prtimes.com/main/html/rd/p/000002563.000021468.html',
    '水晶玉子が占う「2027年の運勢ランキング」を発表!12星座×干支の全144タイプであなたは何位?': 'https://prtimes.com/main/html/rd/p/000000347.000021008.html',
    '直売所発見フリーマガジン『フレマルシェ』65号発行': 'https://prtimes.com/main/html/rd/p/000000227.000089547.html',
    '糸を一本引くと「今年の一字」が出てくる、新年の特設サイト「撚る」を公開 二本の毛糸がひつじを描きます': 'https://prtimes.com/main/html/rd/p/000000013.000193729.html',
    '老舗・船橋屋で好評の「オリーブ抹茶(※)」メニュー、2027年1月も販売継続': 'https://prtimes.com/main/html/rd/p/000000017.000163878.html',
    '至福のスキンケア体験を。新発想のプレメーキャップ「ライトリフレクティング クレンジングオイル」日本限定のエクスクルーシブなデュオが登場<本日予約開始>': 'https://prtimes.com/main/html/rd/p/000000519.000022808.html',
    '鍵盤奏者・シンガーソングライター「MITSUTAKA」、初のベストアルバム『1st Best Selection』を2027年1月1日(金)にデジタルリリース': 'https://prtimes.com/main/html/rd/p/000000001.000197251.html',
    '<新連載>『用済み聖女の最後の仕事 王命なので蛮族伯と結婚します』12月31日(木)18時よりスタート!': 'https://prtimes.com/main/html/rd/p/000000763.000101562.html',
 }

def routine_jan2_0503_proof(t,url):
    if ROUTINE_JAN2_0503.get(t)!=url:return None
    if any(rx.search(t) for rx in (MATERIAL,TITLE_PROTECT,EXTRA_PROTECT,TITLE_VETO,ADDITIONAL_VETO,ROUTINE_V5_VETO,ROUTINE_V6_VETO,ROUTINE_V7_VETO,ROUTINE_V8_VETO)):
        return None
    return 'title_routine_jan2_0503',t

def title_proof(row):
    if row.get('feed')!=FEED or not date_time(row.get('date')) or not isinstance(row.get('title'),str):return None
    u=urlsplit(row.get('url',''))
    if u.scheme!='https' or u.netloc not in ('prtimes.com','prtimes.jp') or not re.fullmatch(r'/main/html/rd/p/\d+\.\d+\.html',u.path):return None
    t=normalize(row['title'])
    if not t or public_certification_title(t):return None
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
    extra=routine_dec29_1445_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec29_1345_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec29_1645_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec29_1720_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec29_1747_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec29_1847_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec29_1945_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec29_2045_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec29_2145_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec29_2325_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec29_2333_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec29_2359_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec29_0004_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec29_0045_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec29_0145_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec29_0245_proof(t)
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_dec31_0350_proof(t,row.get('url'))
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_jan1_0450_proof(t,row.get('url'))
    if extra:return {'reason':extra[0],'anchor':extra[1],'title_digest':hashlib.sha256(row['title'].encode()).hexdigest(),'version':TITLE_VERSION}
    extra=routine_jan2_0503_proof(t,row.get('url'))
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
