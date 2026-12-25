"""Finite, human-reviewed official substitute sources for legacy manual holds.
Does not retrieve Google relay links or treat different editions as identical.
"""
from collections import Counter
from pathlib import Path
from copy import deepcopy
import json, re
from personal_sources import REGISTRY
from personal_pipeline import _hash
from tracking_v1 import atomic_save,date_time
from pending_triage import group_key,fingerprint
from operator_review import review_revision

# These specific URLs were retrieved and full bodies verified via the existing
# allowlist and robots-aware source adapter on 2026-12-26.
_SOURCES=(
 ('sapporo_city','https://www.city.sapporo.jp/s016/237802.html','令和8年度第11回定例市長記者会見記録','2026-10-07T14:00:00+09:00'),
 ('sapporo_city','https://www.city.sapporo.jp/s016/238281.html','第1回北海道副首都推進会議に出席しました','2026-10-15T00:00:00+09:00'),
 ('prtimes','https://prtimes.com/main/html/rd/p/000000073.000137033.html','newmo北海道、社名・ブランドを「エゾタク」に刷新 新川通営業所を正式開業','2026-10-08T12:07:00+09:00'),
 ('prtimes','https://prtimes.com/main/html/rd/p/000000074.000137033.html','newmoグループ、北海道のタクシー会社「江別ハイヤー」の株式取得に関する契約を締結','2026-10-08T14:00:00+09:00'),
)
SCHOOL_KEYS=('053e8aa4bfaeb247ca214d68','2b8878fec22ee2dae97f1c1c','ff6bbde881bed1378cf89eed')
TAXI_KEYS=('9ee434a19445065f3d3efafa','79aa3c4c2287bb5c8e2f782e','7d86f9fa2b79c0edbaf99898')
VICE_KEYS=('8497bfdc86c0f08791f114da','04e8c2605c055ea8be42a262')
SCHOOL_EVENT='91f93057-10f0-4a7b-b557-87023c0335da'
TAXI_EVENT='e07d39ee-7cf2-4895-a948-14fd727c0d76'
SCHOOL_URL=_SOURCES[0][1]
VICE_URL=_SOURCES[1][1]
TAXI_URLS=(_SOURCES[2][1],_SOURCES[3][1])
LEDGER='operator_legacy_manual_review.json'
# Exact human-reviewed legacy snapshot keys. Stale source revisions are never closed.
_EXPECTED_REVISION={'5c57831de1615223de6d62e9': ('aec53dc4e3acc6305f4945bacaa8ece25b849d90b680e3af548720058d882090', '7c0e9f308c041f42e2d86677a92dc7eaab8775828baa8a5befdb6dc23a40619b'), '7d7b7a1b733baccae6181710': ('68159af7d71426ed62c44535498091f80088947440fd9f96ed2bdcc53c54fb36', '306a3e1f1656c3a9a75679b1fb3f8683a08056dd90d3024d7166d49a6eb411d8'), '11958db3738691cfd916009f': ('154e81bcf2040f41d298ebae1be8e0828e26f1b846a0b2fb8a845ba4dc222340', '4d50cb010978ab8bc260fbf6f277ec9095cee05702e6a3c223115253e04a7c92'), 'e3da3b0c65048c32925cdbf3': ('1757d0554898ae2775bb27595d23b8af3927a0a46ae72af9af353829deb18eeb', 'cde05d89a2816716d648b691f0b9e913be3f02dd0b319c7d720eea8f1396e371'), 'd9549f3a650f0475cc3ae0d7': ('47ee6de10c8d774d61341e143c8d50c3b7f97c5f5dbde760866be7a4d2ab8988', '6b988702cd153a94e1e5a69235108ecc5812925d1792fe70819ca770f3b3058c'), '9b843993a64c89c60899159e': ('b65f00a100d22f70307198c16fb33a73f85360213e4c9f0f92647722af23633e', '4d3102072976d4179c444388ec0af5c831b30315413846c2562db75d841a11dc'), '49cd4b2df137079a2883f46a': ('4a18ec327c81690a90cd419af76363aed9c8bf54acd408c9cef5adc3a0df9cd9', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), '65b83b562631a927296c7dc0': ('72255b222e31e2eaff35f611ce857d9bccad3ad1fefb6a7cc76dc22ba1da2331', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), '5342d9a5efbf58f2ad246856': ('11e9e938e5039c002c11196066ddf80dac593bf4cdd219117141f024239f97e1', '902a2c4d339aab7503a4d5edd936f4211607cd57c11a90b6506456bf5c91ad81'), '372bb1d3c9344ebd4ffe717d': ('f70c77e2a0bbba0384d0ca75e8469cd665ebb8dc5feac2e146bf03cbd7fc8730', '3972081ba8c7a54342221ee587f95d0a9aa679bd0013063d3e43cf7115e56d2f'), 'ce15eb7c4c233b314fbfbecb': ('c272b56eaf1a8f160000bc2cf490df7b8b337d8beadbe9f740d669cba23f3c5d', '766c0cf7c62028644f7e62329c1edcf807871d4fe11dfa11938e2bbfb1999e4b'), 'b3b90b9c40940be0f70cd1ff': ('4016319e38e2750ab846f2986a6324899b71dabf9ef39a5649ef231e29fafa02', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), '78ec50a302dd64a22d7e6ed7': ('6d7099085a8b1146490b0817d6c9ca8e74c34a17f812210cc686667406c74703', '4c01a0c767e598dfc68f1b16eb2e0d3f5a7689e2d6347dab0d86e5a67fc42609'), 'a2e0de2082f559439d588cbe': ('8d580dce41ce151b5fb43deaed70ec78b8c36276fb4c40675524f78457feef9f', '36e0e0f4296ec43b0785dfd26530479d7061a510ee710142a46be117fe56aafa'), '9844413e639f164b8f0561f4': ('032f93afc95125a9694589c3334d2470cfa37b15d4b64fb523bb9a648330bef9', '0bc9141a8e9743e8ec38908cb9ed0c33f9c17e281f17a5e6aa1f3252f941b6b5'), '98abda78236248739c819d8f': ('3d0f9d3b4b6e1b87f5c8ee8e2c14d2c331f12dcbeca5cfa026a17b11ae190850', '64b07e6befab4e1cea02305147e18dc2b1d50a99e9de5eb63910e80b5d02d2d7'), 'd33f6d3e3e2c5236484810b2': ('0394232c35e3d5d353ae8844026e711f3e9fb1be7fd4274042446e5f66c9e24b', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), 'fea6b8aca01e48df33a9b509': ('30a2ba95a2f502fa95f14ddbedfac4440a58c6a9867e0e6ab1d7365c49f92421', 'e96202b58130b3798fdaeff7c31196629265b35b0851a62d61b723a03065b443'), '080bff416732db4561acfa84': ('fd0bc7191bc8139e125c21b45ed668ed8a5ba717f1def7a5450a7d5f7fbf4026', '4321b23667e558c4c33d83bb6fbc333e8e8ba3c6909b3ef1dc0f61fa6d3639fb'), 'bb63bc1ff7a2265314135ffd': ('2f2a72612d391fc60f4b8e028ba6224bb1568bb96e711df251bd7c6f7a19271d', '54a45f005b0d3624e928a5850617ecede1c05e53cbafb1f252dd83b9dbb6e000'), '323dbac015600fc151d3eebb': ('34f70f4e853b90e3d2dab32bbb781c9ecf61df04c6b56a96587351ffb2033fc9', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), 'e769652a938d04e6792b3950': ('d596d656fd842a7ba53f431ec4f332c72690cb0bc77e0180245b865cd0e6511d', '5a4954120944e29a8b7b187d4bebe4157ce5dfa4504a87eef9086cc262c97619'), 'ffcc0d4b3ee85e29dde85c1f': ('1d5c7f5c7340b0bb472048bbcbd00691b1004e7864f9a4a85f2adb3c5e2f67e7', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), '29956871c5d8250724a479d6': ('ef7d3b0a6aadecaf96839cc0bed0c2152f3c4b305728eb4502b68bcd3f70242e', '3972081ba8c7a54342221ee587f95d0a9aa679bd0013063d3e43cf7115e56d2f'), '9f59e4ecb2eb6e7d335fc363': ('7897ce5b24521bbfd0fa512abf6ddbe9c61cc88af76762da31a51c6ce8d26f0e', '6af823a9e5e46c9ca9653860acab80e38c72e9a9de88c2d562f7ca5afdf9c6af'), 'c8e4919dd5362f5179299a36': ('0fcc04f2807e0ae2f40327663472bd815dcacab695af02ead76b214a834773d7', '610e4d7632b42c7b5710f04646595fa3e7376bdcffb359ee4e75e3cf26a9aa47'), '7fbc55c421d306b6a9ca0fa6': ('7448cf8d8ab681f5f7820ca6cc2b26d382ec367f11418d619aedd63b7b3de910', '53c23d19fd671a9f5208fa69422450748700eb1936d9b769bb3815c92fb3e63e'), '053e8aa4bfaeb247ca214d68': ('72f23e71db42e256302d0dc611e6a3b9c775024247edeeb9b4fc3bf2e1e74e9d', '7a2fe86f60a6159e0cab28f9d5723e32e8cb00b706b610d0623d2450d6c0aa6b'), '2b8878fec22ee2dae97f1c1c': ('1fef3552f1adad8f781a6f86104991fc05839573a3ed5e79118e2cc4413cdaee', 'f8372395cd9fad07d4e8fc28146832e4872a231534b236961e8a10199d413f74'), 'ff6bbde881bed1378cf89eed': ('9e5506aa715f6647350bc597cee8f9c6a021e0d86e5002ce3db4d26cacee9d18', '9a3bce6ba19e2d55e7ab1cbd3383247ead45fb7ea6815429fd2180e023f2b848'), '9ee434a19445065f3d3efafa': ('fe42fcc545fc1c8bc6100b938a4ec915ab52661e7a80724144c727d47dd0effe', '8b9aa0e4ae51a7a58d534458759d9b4b4eb486036c53af2bd4fa7b77ecbcc2c0'), '79aa3c4c2287bb5c8e2f782e': ('06a6ee6ebc98d161e3f24a7417f2c8b6ed077a346683e2ace82dc7b1876c3de4', 'b8464c9e33d3882171a11eae8794c80dfabcd31e3cab30b02e19994fa6be8c69'), '7d86f9fa2b79c0edbaf99898': ('de53988d32990440278ad34795adcd726da907eaec5c469094af20660d131557', 'e73c00019555162e922f02e6c871984cb0fa6a78530183d6987f3779d66c049e'), '8497bfdc86c0f08791f114da': ('775247bdd994667e28a84b91ce150bc9807926940ddb46caf9dc3a6fa9071f82', 'd08d1fdb3ccec0b824061c01bb218c9c1783eeb57f655900abb7ff95323af2eb'), '04e8c2605c055ea8be42a262': ('3d82cc200d9f25b2a260692ecc054aba3666da9136018a0d4f2f1cd1c3c7c8e7', '9c59988e4900ce7c5ceb2c1b5703f4452416a1ea29c9294e1e23423f05d7d9a3')}
# The analyst read these direct originals in full and checked the existing
# published case. These are case-level evidence decisions, not permission
# to automatically collect the publishers or republish their protected text.
_DIRECT_READ_DECISIONS=[(('5c57831de1615223de6d62e9', '7d7b7a1b733baccae6181710', '11958db3738691cfd916009f', 'e3da3b0c65048c32925cdbf3', 'd9549f3a650f0475cc3ae0d7', '9b843993a64c89c60899159e'), 'fab8ff4a-59a8-4e3f-b7d9-312007f89467', ['https://www.uhb.jp/news/single.html?id=62704'], '10月8日の札幌市東区共同住宅火災と70代女性搬送を発行元本文で照合。既存公開案件。'), (('49cd4b2df137079a2883f46a', '65b83b562631a927296c7dc0'), '800e34e2-0a12-484c-b7cb-31a2349bc3ff', ['https://m.stv.jp/news/stvnews/kiji/stc943d22b47ac4a30a5c9db895145c952.html'], '市有施設LED事業の参加申請様式の不備に関する10月9日の第三者判断を発行元本文で照合。'), (('5342d9a5efbf58f2ad246856', '372bb1d3c9344ebd4ffe717d', 'ce15eb7c4c233b314fbfbecb', 'b3b90b9c40940be0f70cd1ff', '78ec50a302dd64a22d7e6ed7'), 'e7de3c44-9ece-4d4f-86e7-b18cfa1cd98d', ['https://m.stv.jp/news/stvnews/kiji/st8d49fc6b1703401c96154a3945fb9338.html'], '明道香風園の10月6日破産開始決定と概算負債額を発行元本文で確認。既存公開案件。'), (('a2e0de2082f559439d588cbe', '9844413e639f164b8f0561f4'), '09ca7666-428d-40df-bdc9-7d75a21acbe1', ['https://www.city.sapporo.jp/documents/237237/20261008_influ_warning_2.pdf'], '札幌市の10月8日の注意報発令と定点報告10.95を公式資料全文で確認。報道の他の数値は同一原文未確認。'), (('98abda78236248739c819d8f', 'd33f6d3e3e2c5236484810b2'), '3d976e07-60c2-4d73-9240-b8e66fa3cdf9', ['https://www.city.sapporo.jp/s369/230010.html'], '市公式の排雪制度見直し・10月提言案の審議・12月10日答申の記録を確認。同じ既存政策案件であり廃止確定とはしない。'), (('fea6b8aca01e48df33a9b509', '080bff416732db4561acfa84', 'bb63bc1ff7a2265314135ffd', '323dbac015600fc151d3eebb'), 'c3cff280-0e7c-4e41-a21c-f3a36fc40db6', ['https://www.uhb.jp/news/single.html?id=62708'], '10月6日札幌市白石区における公安調査庁の立入検査を発行元本文で確認。既存公開案件。'), (('e769652a938d04e6792b3950', 'ffcc0d4b3ee85e29dde85c1f'), 'eeee866d-7be8-410c-9d23-8a9c35babde3', ['https://www.uhb.jp/news/single.html?id=62713&img_name='], '10月9日札幌西区の交差点の衝突事故、歯科医院への車両衝突・女性2人搬送を発行元全文で確認。既存公開案件。'), (('29956871c5d8250724a479d6', '9f59e4ecb2eb6e7d335fc363', 'c8e4919dd5362f5179299a36', '7fbc55c421d306b6a9ca0fa6'), '0b21a274-d26e-44f3-b8f6-d78f5a018c03', ['https://www.stv.jp/news/stvnews/kiji/stc47b1c424f064042908f751d7c600590.html', 'https://www.uhb.jp/news/single.html?id=62771'], '10月12日札幌南区石山の住宅火災の初報を発行元2社の本文で照合。鎮火後報道は別途確認。')]

# Additional case-level direct-source review, 2026-12-26.
_EXPECTED_REVISION.update({'0922ca6232313196ef4f583d': ('24196e92abb737a3aa1aa1fc00d307728fab54287c4e82ba2715c89624a00795', 'b8df9997e8f921d670719d5f644594adb520dda1066c49b672306acb24d4cac9'), '156a352a0162b3df4afd37b0': ('06d624848eb37980bd2a8e2f10416b810f001f8b1692d3ca15e2dc4e68aa2742', 'e733bee7a37486ac25e9bd612129ebdb36334856bd9843078ff6ae8829ff1927'), 'cd30194d70d395cb978144ba': ('3c770773ff880ec6e168334c89ad1444125e7f37cec7f9596ea66bf859b3be34', '6c67a2ce85f68abc624d024a42a2c037e16423aa4cf10dd47a292a3978ad9e0c'), '2aa9ef7e19f379785a2ccd01': ('a15ead907ba34a041df8e0e500c16811171ec45add9cfa0518aef840929858c0', '9fcfaf53ef92b593b1d94c1b7cd33af31b606d2f7a23301b2ddc1418d45a6002'), '4ba76ecd594f7bb60f459cdf': ('1fd867912347bb3bfafb85ab6ed8114819e359034fc9e197d78b9010155faedb', '6c67a2ce85f68abc624d024a42a2c037e16423aa4cf10dd47a292a3978ad9e0c'), 'f704be34798e798598c19df1': ('98c34f2b3d8ca7303b940126659f16cadff860fb13a6a2ee5279fb670360270e', '6c67a2ce85f68abc624d024a42a2c037e16423aa4cf10dd47a292a3978ad9e0c'), 'b339f0fc40e95336301b7e2e': ('ebebec372c801240f613823df9e92e6c2d457e59a58dcf71973cfda1b550ad8f', '210bab2add27a793e4e4e7d3cd5f383ce9f101253831f6a73a83fb7b234d6ef6'), '8003a6b5b04c008230f34fbc': ('9a1a2134b81c9159e3c37c7c232905fb1bf4d9e1a2fa3b11e93e2add8f15d28e', '247bd0a153a0b04cc51fbaea9fb34d07c87991ee5350590faaac061863a64cb3'), '30178416bdc5824e77627773': ('32e32a268d750a87a985e81fb467b3b5d960498eb85923974cd2d1b02c6c015a', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd')})
_DIRECT_READ_DECISIONS.append((('0922ca6232313196ef4f583d', '156a352a0162b3df4afd37b0', 'cd30194d70d395cb978144ba', '2aa9ef7e19f379785a2ccd01', '4ba76ecd594f7bb60f459cdf', 'f704be34798e798598c19df1', 'b339f0fc40e95336301b7e2e', '8003a6b5b04c008230f34fbc', '30178416bdc5824e77627773'), 'f350708b-b10d-4399-8000-a7587bcc35f4', ['https://www.fnn.jp/articles/-/1130411'], '3月10日札幌市豊平区の交通事故と10月9日の逮捕を発行元全文で照合。既存公開案件。'))

def source_rows():
    return [{'feed':f,'publisher':REGISTRY[f][0],'url':u,'title':t,'date':d,'summary':''} for f,u,t,d in _SOURCES]

def prepare_sources(db,merge_rows,now):
    """Add only missing finite approved source editions; never add relay URLs."""
    count=0
    for r in source_rows():
        matches=[v for v in db.values() if v.get('row',{}).get('url')==r['url']]
        if matches:
            for v in matches:
                if v.get('row',{}).get('feed')==r['feed']:v['operator_manual_source']=True
            continue
        merge_rows(db,[r],now)
        key=_hash([r.get(k) for k in ('feed','url','title','date','summary')])
        db[key]['operator_manual_source']=True;count+=1
    return count

def verified_sources(db,state,body):
    result={}
    for r in source_rows():
        candidates=[]
        for v in db.values():
            if v.get('row',{}).get('url')!=r['url'] or not v.get('body_key'):continue
            q=body(state,v['body_key'])
            if not q or q.get('source_url')!=r['url'] or q.get('feed')!=r['feed'] or q.get('body_kind')!='publisher_article_body':continue
            if q.get('rss_title')!=r['title'] or date_time(q.get('date'))!=date_time(r['date']):continue
            candidates.append((v['body_key'],q))
        unique={k:q for k,q in candidates}
        if len(unique)==1:result[r['url']]=next(iter(unique.items()))
    return result

def adjudicate_legacy(state,db,events,body,now,repo_root=Path('.')):
    """Resolve exact manual hold references only when independent facts are proved.
    A legacy relay is retained as distinct provenance, not republished or
    converted to a verified article. Existing published events stay intact.
    """
    p=Path(state)/LEDGER
    ledger=json.loads(p.read_text()) if p.exists() else {'version':1,'records':{}}
    triage=json.loads((Path(repo_root)/'tracking_triage.json').read_text()).get('items',{}) if (Path(repo_root)/'tracking_triage.json').exists() else {}
    records=ledger['records']
    for k,v in triage.items():
        if v.get('status')!='manual_review':continue
        record={'group_hash':_hash(v['group']),'source_fingerprint':fingerprint(v['group']),'review_revision':review_revision(v),'status':'waiting','original_reason':v.get('reason')}
        prior=records.get(k)
        if not prior or any(prior.get(f)!=record[f] for f in ('group_hash','source_fingerprint','review_revision')):
            records[k]=record
    found=verified_sources(db,state,body)
    by_id={e['event_id']:e for e in events if e.get('publication_status')!='held' and not e.get('merged_into')}
    def close(keys,urls,eid,proof,note):
        if eid not in by_id or any(u not in found for u in urls):return
        qtext='\n'.join(found[u][1]['body'] for u in urls)
        if any(x not in qtext for x in proof):return
        for k in keys:
            if k not in records or records[k]['status']!='waiting' or k not in triage:continue
            v=triage[k]
            expected=_EXPECTED_REVISION.get(k)
            if expected and (_hash(v['group']),review_revision(v))!=expected:continue
            if v.get('status')!='manual_review' or group_key(v['group'])!=k:continue
            records[k].update(status='independent_official_evidence_case_linked',event_id=eid,
                direct_source_urls=list(urls),verified_body_keys=[found[u][0] for u in urls],note=note,reviewed_at=now)
    close(SCHOOL_KEYS,(SCHOOL_URL,),SCHOOL_EVENT,('給食費の無償化','基準','量や献立'), '市長会見の学校給食質疑で同じ政策を確認。既存公開案件に一次資料を確認済み。Google再配信元本文の同一性は断定しない。')
    close(TAXI_KEYS,TAXI_URLS,TAXI_EVENT,('エゾタク','新川通営業所','江別ハイヤー','契約を締結'), '企業自身の開業・株式譲受契約の発表を確認済み。既存公開案件に対応、個別のGoogle記事を新規掲載しない。')
    # The first meeting is new verified coverage; only close after that source
    # is actually published in the linked event, not merely retrieved.
    if VICE_URL in found:
        target=next((eid for eid,e in by_id.items() if any(a.get('url')==VICE_URL and a.get('verified_body_key')==found[VICE_URL][0] for a in e.get('articles',[]))),None)
        if target:close(VICE_KEYS,(VICE_URL,),target,('北海道副首都推進会議','出席しました'),'公式の第1回会議開催報告で確認し、既存または新規の公開案件に紐付けた。')
    for keys,eid,urls,note in _DIRECT_READ_DECISIONS:
        if eid not in by_id:continue
        for k in keys:
            if k not in records or records[k]['status']!='waiting' or k not in triage:continue
            v=triage[k]
            if v.get('status')!='manual_review' or group_key(v['group'])!=k or (_hash(v['group']),review_revision(v))!=_EXPECTED_REVISION.get(k):continue
            records[k].update(status='manual_direct_source_case_already_public',event_id=eid,
                direct_source_urls=urls,verified_body_keys=[],note=note,reviewed_at=now,
                scope='case-level corroboration; no copied original body, no new publication')
    atomic_save(p,ledger)
    counts=Counter(v['status'] for v in records.values())
    return {'total':len(records),'waiting':counts.get('waiting',0),'official_evidence_linked':counts.get('independent_official_evidence_case_linked',0),'source_verified':len(found),'manual_direct_source_existing_cases':counts.get('manual_direct_source_case_already_public',0)}
