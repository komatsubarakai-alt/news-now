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
 ('sapporo_city','https://www.city.sapporo.jp/s360/204875.html','（仮称）もみじ台地域土地利用再編方針','2026-12-08T00:00:00+09:00'),
 ('sapporo_city','https://www.city.sapporo.jp/s016/241385.html','令和8年度第14回定例市長記者会見記録','2026-11-24T14:00:00+09:00'),
 ('sapporo_city','https://www.city.sapporo.jp/s016/242940.html','令和8年度第15回定例市長記者会見記録','2026-12-18T14:00:00+09:00'),
 ('sapporo_city','https://www.city.sapporo.jp/s016/210251.html','令和7年度臨時市長記者会見記録','2026-01-28T13:30:00+09:00'),
 ('sapporo_city','https://www.city.sapporo.jp/s016/237821.html','令和8年度第12回定例市長記者会見記録','2026-10-29T14:00:00+09:00'),
 ('sapporo_city','https://www.city.sapporo.jp/s023/237807.html','令和9年度予算の編成過程','2026-12-09T00:00:00+09:00'),
 ('sapporo_city','https://www.city.sapporo.jp/s075/50114.html','札幌市南区ヒグマ出没情報','2026-11-10T00:00:00+09:00'),
)
SCHOOL_KEYS=('053e8aa4bfaeb247ca214d68','2b8878fec22ee2dae97f1c1c','ff6bbde881bed1378cf89eed')
TAXI_KEYS=('9ee434a19445065f3d3efafa','79aa3c4c2287bb5c8e2f782e','7d86f9fa2b79c0edbaf99898')
VICE_KEYS=('8497bfdc86c0f08791f114da','04e8c2605c055ea8be42a262')
SCHOOL_EVENT='91f93057-10f0-4a7b-b557-87023c0335da'
TAXI_EVENT='e07d39ee-7cf2-4895-a948-14fd727c0d76'
SCHOOL_URL=_SOURCES[0][1]
VICE_URL=_SOURCES[1][1]
TAXI_URLS=(_SOURCES[2][1],_SOURCES[3][1])
MOMIJI_URL=_SOURCES[4][1]
MOMIJI_KEYS=('5774f4e821285c56776767b1',)
SAFARI_URLS=(_SOURCES[5][1],_SOURCES[6][1])
SAFARI_KEYS=('6a82d3c8a09e6b1914482c22','590f050f66d4f2c6a938df34')
FINANCE_URLS=tuple(r[1] for r in _SOURCES[7:10])
BEAR_URL='https://www.city.sapporo.jp/s075/50114.html'
BEAR_KEY='11aaf8d390b802116bae0a6d'
BEAR_EID_NAME='news-now:sapporo-minami-muine-bear-2026-10-11T06:50:00+09:00'
BEAR_PROOF='28 | 2026年10月11日（日曜日）06時50分 | 南区定山渓無番地（無意根山登山口第2ゲートから東に約500mの道路上） | 地図 （グーグルマップへのリンク） | ヒグマを目撃'

FINANCE_KEYS=('8fa43d49ff662cc0ff374cc8','c84915abc7f97497c1c264db')
LEDGER='operator_legacy_manual_review.json'
# Exact human-reviewed legacy snapshot keys. Stale source revisions are never closed.
_EXPECTED_REVISION={'5c57831de1615223de6d62e9': ('aec53dc4e3acc6305f4945bacaa8ece25b849d90b680e3af548720058d882090', '7c0e9f308c041f42e2d86677a92dc7eaab8775828baa8a5befdb6dc23a40619b'), '7d7b7a1b733baccae6181710': ('68159af7d71426ed62c44535498091f80088947440fd9f96ed2bdcc53c54fb36', '306a3e1f1656c3a9a75679b1fb3f8683a08056dd90d3024d7166d49a6eb411d8'), '11958db3738691cfd916009f': ('154e81bcf2040f41d298ebae1be8e0828e26f1b846a0b2fb8a845ba4dc222340', '4d50cb010978ab8bc260fbf6f277ec9095cee05702e6a3c223115253e04a7c92'), 'e3da3b0c65048c32925cdbf3': ('1757d0554898ae2775bb27595d23b8af3927a0a46ae72af9af353829deb18eeb', 'cde05d89a2816716d648b691f0b9e913be3f02dd0b319c7d720eea8f1396e371'), 'd9549f3a650f0475cc3ae0d7': ('47ee6de10c8d774d61341e143c8d50c3b7f97c5f5dbde760866be7a4d2ab8988', '6b988702cd153a94e1e5a69235108ecc5812925d1792fe70819ca770f3b3058c'), '9b843993a64c89c60899159e': ('b65f00a100d22f70307198c16fb33a73f85360213e4c9f0f92647722af23633e', '4d3102072976d4179c444388ec0af5c831b30315413846c2562db75d841a11dc'), '49cd4b2df137079a2883f46a': ('4a18ec327c81690a90cd419af76363aed9c8bf54acd408c9cef5adc3a0df9cd9', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), '65b83b562631a927296c7dc0': ('72255b222e31e2eaff35f611ce857d9bccad3ad1fefb6a7cc76dc22ba1da2331', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), '5342d9a5efbf58f2ad246856': ('11e9e938e5039c002c11196066ddf80dac593bf4cdd219117141f024239f97e1', '902a2c4d339aab7503a4d5edd936f4211607cd57c11a90b6506456bf5c91ad81'), '372bb1d3c9344ebd4ffe717d': ('f70c77e2a0bbba0384d0ca75e8469cd665ebb8dc5feac2e146bf03cbd7fc8730', '3972081ba8c7a54342221ee587f95d0a9aa679bd0013063d3e43cf7115e56d2f'), 'ce15eb7c4c233b314fbfbecb': ('c272b56eaf1a8f160000bc2cf490df7b8b337d8beadbe9f740d669cba23f3c5d', '766c0cf7c62028644f7e62329c1edcf807871d4fe11dfa11938e2bbfb1999e4b'), 'b3b90b9c40940be0f70cd1ff': ('4016319e38e2750ab846f2986a6324899b71dabf9ef39a5649ef231e29fafa02', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), '78ec50a302dd64a22d7e6ed7': ('6d7099085a8b1146490b0817d6c9ca8e74c34a17f812210cc686667406c74703', '4c01a0c767e598dfc68f1b16eb2e0d3f5a7689e2d6347dab0d86e5a67fc42609'), 'a2e0de2082f559439d588cbe': ('8d580dce41ce151b5fb43deaed70ec78b8c36276fb4c40675524f78457feef9f', '36e0e0f4296ec43b0785dfd26530479d7061a510ee710142a46be117fe56aafa'), '9844413e639f164b8f0561f4': ('032f93afc95125a9694589c3334d2470cfa37b15d4b64fb523bb9a648330bef9', '0bc9141a8e9743e8ec38908cb9ed0c33f9c17e281f17a5e6aa1f3252f941b6b5'), '98abda78236248739c819d8f': ('3d0f9d3b4b6e1b87f5c8ee8e2c14d2c331f12dcbeca5cfa026a17b11ae190850', '64b07e6befab4e1cea02305147e18dc2b1d50a99e9de5eb63910e80b5d02d2d7'), 'd33f6d3e3e2c5236484810b2': ('0394232c35e3d5d353ae8844026e711f3e9fb1be7fd4274042446e5f66c9e24b', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), 'fea6b8aca01e48df33a9b509': ('30a2ba95a2f502fa95f14ddbedfac4440a58c6a9867e0e6ab1d7365c49f92421', 'e96202b58130b3798fdaeff7c31196629265b35b0851a62d61b723a03065b443'), '080bff416732db4561acfa84': ('fd0bc7191bc8139e125c21b45ed668ed8a5ba717f1def7a5450a7d5f7fbf4026', '4321b23667e558c4c33d83bb6fbc333e8e8ba3c6909b3ef1dc0f61fa6d3639fb'), 'bb63bc1ff7a2265314135ffd': ('2f2a72612d391fc60f4b8e028ba6224bb1568bb96e711df251bd7c6f7a19271d', '54a45f005b0d3624e928a5850617ecede1c05e53cbafb1f252dd83b9dbb6e000'), '323dbac015600fc151d3eebb': ('34f70f4e853b90e3d2dab32bbb781c9ecf61df04c6b56a96587351ffb2033fc9', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), 'e769652a938d04e6792b3950': ('d596d656fd842a7ba53f431ec4f332c72690cb0bc77e0180245b865cd0e6511d', '5a4954120944e29a8b7b187d4bebe4157ce5dfa4504a87eef9086cc262c97619'), 'ffcc0d4b3ee85e29dde85c1f': ('1d5c7f5c7340b0bb472048bbcbd00691b1004e7864f9a4a85f2adb3c5e2f67e7', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), '29956871c5d8250724a479d6': ('ef7d3b0a6aadecaf96839cc0bed0c2152f3c4b305728eb4502b68bcd3f70242e', '3972081ba8c7a54342221ee587f95d0a9aa679bd0013063d3e43cf7115e56d2f'), '9f59e4ecb2eb6e7d335fc363': ('7897ce5b24521bbfd0fa512abf6ddbe9c61cc88af76762da31a51c6ce8d26f0e', '6af823a9e5e46c9ca9653860acab80e38c72e9a9de88c2d562f7ca5afdf9c6af'), 'c8e4919dd5362f5179299a36': ('0fcc04f2807e0ae2f40327663472bd815dcacab695af02ead76b214a834773d7', '610e4d7632b42c7b5710f04646595fa3e7376bdcffb359ee4e75e3cf26a9aa47'), '7fbc55c421d306b6a9ca0fa6': ('7448cf8d8ab681f5f7820ca6cc2b26d382ec367f11418d619aedd63b7b3de910', '53c23d19fd671a9f5208fa69422450748700eb1936d9b769bb3815c92fb3e63e'), '053e8aa4bfaeb247ca214d68': ('72f23e71db42e256302d0dc611e6a3b9c775024247edeeb9b4fc3bf2e1e74e9d', '7a2fe86f60a6159e0cab28f9d5723e32e8cb00b706b610d0623d2450d6c0aa6b'), '2b8878fec22ee2dae97f1c1c': ('1fef3552f1adad8f781a6f86104991fc05839573a3ed5e79118e2cc4413cdaee', 'f8372395cd9fad07d4e8fc28146832e4872a231534b236961e8a10199d413f74'), 'ff6bbde881bed1378cf89eed': ('9e5506aa715f6647350bc597cee8f9c6a021e0d86e5002ce3db4d26cacee9d18', '9a3bce6ba19e2d55e7ab1cbd3383247ead45fb7ea6815429fd2180e023f2b848'), '9ee434a19445065f3d3efafa': ('fe42fcc545fc1c8bc6100b938a4ec915ab52661e7a80724144c727d47dd0effe', '8b9aa0e4ae51a7a58d534458759d9b4b4eb486036c53af2bd4fa7b77ecbcc2c0'), '79aa3c4c2287bb5c8e2f782e': ('06a6ee6ebc98d161e3f24a7417f2c8b6ed077a346683e2ace82dc7b1876c3de4', 'b8464c9e33d3882171a11eae8794c80dfabcd31e3cab30b02e19994fa6be8c69'), '7d86f9fa2b79c0edbaf99898': ('de53988d32990440278ad34795adcd726da907eaec5c469094af20660d131557', 'e73c00019555162e922f02e6c871984cb0fa6a78530183d6987f3779d66c049e'), '8497bfdc86c0f08791f114da': ('775247bdd994667e28a84b91ce150bc9807926940ddb46caf9dc3a6fa9071f82', 'd08d1fdb3ccec0b824061c01bb218c9c1783eeb57f655900abb7ff95323af2eb'), '04e8c2605c055ea8be42a262': ('3d82cc200d9f25b2a260692ecc054aba3666da9136018a0d4f2f1cd1c3c7c8e7', '9c59988e4900ce7c5ceb2c1b5703f4452416a1ea29c9294e1e23423f05d7d9a3')}
# The analyst read these direct originals in full and checked the existing
# published case. These are case-level evidence decisions, not permission
# to automatically collect the publishers or republish their protected text.
_DIRECT_READ_DECISIONS=[(('5c57831de1615223de6d62e9', '7d7b7a1b733baccae6181710', '11958db3738691cfd916009f', 'e3da3b0c65048c32925cdbf3', 'd9549f3a650f0475cc3ae0d7', '9b843993a64c89c60899159e'), 'fab8ff4a-59a8-4e3f-b7d9-312007f89467', ['https://www.uhb.jp/news/single.html?id=62704'], '10月8日の札幌市東区共同住宅火災と70代女性搬送を発行元本文で照合。既存公開案件。'), (('49cd4b2df137079a2883f46a', '65b83b562631a927296c7dc0'), '800e34e2-0a12-484c-b7cb-31a2349bc3ff', ['https://m.stv.jp/news/stvnews/kiji/stc943d22b47ac4a30a5c9db895145c952.html'], '市有施設LED事業の参加申請様式の不備に関する10月9日の第三者判断を発行元本文で照合。'), (('5342d9a5efbf58f2ad246856', '372bb1d3c9344ebd4ffe717d', 'ce15eb7c4c233b314fbfbecb', 'b3b90b9c40940be0f70cd1ff', '78ec50a302dd64a22d7e6ed7'), 'e7de3c44-9ece-4d4f-86e7-b18cfa1cd98d', ['https://m.stv.jp/news/stvnews/kiji/st8d49fc6b1703401c96154a3945fb9338.html'], '明道香風園の10月6日破産開始決定と概算負債額を発行元本文で確認。既存公開案件。'), (('a2e0de2082f559439d588cbe', '9844413e639f164b8f0561f4'), '09ca7666-428d-40df-bdc9-7d75a21acbe1', ['https://www.city.sapporo.jp/documents/237237/20261008_influ_warning_2.pdf'], '札幌市の10月8日の注意報発令と定点報告10.95を公式資料全文で確認。報道の他の数値は同一原文未確認。'), (('98abda78236248739c819d8f', 'd33f6d3e3e2c5236484810b2'), '3d976e07-60c2-4d73-9240-b8e66fa3cdf9', ['https://www.city.sapporo.jp/s369/230010.html'], '市公式の排雪制度見直し・10月提言案の審議・12月10日答申の記録を確認。同じ既存政策案件であり廃止確定とはしない。'), (('fea6b8aca01e48df33a9b509', '080bff416732db4561acfa84', 'bb63bc1ff7a2265314135ffd', '323dbac015600fc151d3eebb'), 'c3cff280-0e7c-4e41-a21c-f3a36fc40db6', ['https://www.uhb.jp/news/single.html?id=62708'], '10月6日札幌市白石区における公安調査庁の立入検査を発行元本文で確認。既存公開案件。'), (('e769652a938d04e6792b3950', 'ffcc0d4b3ee85e29dde85c1f'), 'eeee866d-7be8-410c-9d23-8a9c35babde3', ['https://www.uhb.jp/news/single.html?id=62713&img_name='], '10月9日札幌西区の交差点の衝突事故、歯科医院への車両衝突・女性2人搬送を発行元全文で確認。既存公開案件。'), (('29956871c5d8250724a479d6', '9f59e4ecb2eb6e7d335fc363', 'c8e4919dd5362f5179299a36', '7fbc55c421d306b6a9ca0fa6'), '0b21a274-d26e-44f3-b8f6-d78f5a018c03', ['https://www.stv.jp/news/stvnews/kiji/stc47b1c424f064042908f751d7c600590.html', 'https://www.uhb.jp/news/single.html?id=62771'], '10月12日札幌南区石山の住宅火災の初報を発行元2社の本文で照合。鎮火後報道は別途確認。')]

_EXPECTED_REVISION.update({'5774f4e821285c56776767b1':('eea913413396cc23a8e9f07c3218a8e9682a0f928f74b998e6c5324ae985782e','1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd')})
_EXPECTED_REVISION.update({'6a82d3c8a09e6b1914482c22':('672e843bc65ddf77418e92616696f66261118eb6862c7dddb4377d60026fafc1','1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),'590f050f66d4f2c6a938df34':('5ff4899383129f89f1a1ca915e650bc97075c8bb6316460dc4cc76b55b51a05f','1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd')})

# Additional case-level direct-source review, 2026-12-26.
_EXPECTED_REVISION.update({'0922ca6232313196ef4f583d': ('24196e92abb737a3aa1aa1fc00d307728fab54287c4e82ba2715c89624a00795', 'b8df9997e8f921d670719d5f644594adb520dda1066c49b672306acb24d4cac9'), '156a352a0162b3df4afd37b0': ('06d624848eb37980bd2a8e2f10416b810f001f8b1692d3ca15e2dc4e68aa2742', 'e733bee7a37486ac25e9bd612129ebdb36334856bd9843078ff6ae8829ff1927'), 'cd30194d70d395cb978144ba': ('3c770773ff880ec6e168334c89ad1444125e7f37cec7f9596ea66bf859b3be34', '6c67a2ce85f68abc624d024a42a2c037e16423aa4cf10dd47a292a3978ad9e0c'), '2aa9ef7e19f379785a2ccd01': ('a15ead907ba34a041df8e0e500c16811171ec45add9cfa0518aef840929858c0', '9fcfaf53ef92b593b1d94c1b7cd33af31b606d2f7a23301b2ddc1418d45a6002'), '4ba76ecd594f7bb60f459cdf': ('1fd867912347bb3bfafb85ab6ed8114819e359034fc9e197d78b9010155faedb', '6c67a2ce85f68abc624d024a42a2c037e16423aa4cf10dd47a292a3978ad9e0c'), 'f704be34798e798598c19df1': ('98c34f2b3d8ca7303b940126659f16cadff860fb13a6a2ee5279fb670360270e', '6c67a2ce85f68abc624d024a42a2c037e16423aa4cf10dd47a292a3978ad9e0c'), 'b339f0fc40e95336301b7e2e': ('ebebec372c801240f613823df9e92e6c2d457e59a58dcf71973cfda1b550ad8f', '210bab2add27a793e4e4e7d3cd5f383ce9f101253831f6a73a83fb7b234d6ef6'), '8003a6b5b04c008230f34fbc': ('9a1a2134b81c9159e3c37c7c232905fb1bf4d9e1a2fa3b11e93e2add8f15d28e', '247bd0a153a0b04cc51fbaea9fb34d07c87991ee5350590faaac061863a64cb3'), '30178416bdc5824e77627773': ('32e32a268d750a87a985e81fb467b3b5d960498eb85923974cd2d1b02c6c015a', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd')})
_DIRECT_READ_DECISIONS.append((('0922ca6232313196ef4f583d', '156a352a0162b3df4afd37b0', 'cd30194d70d395cb978144ba', '2aa9ef7e19f379785a2ccd01', '4ba76ecd594f7bb60f459cdf', 'f704be34798e798598c19df1', 'b339f0fc40e95336301b7e2e', '8003a6b5b04c008230f34fbc', '30178416bdc5824e77627773'), 'f350708b-b10d-4399-8000-a7587bcc35f4', ['https://www.fnn.jp/articles/-/1130411'], '3月10日札幌市豊平区の交通事故と10月9日の逮捕を発行元全文で照合。既存公開案件。'))

# Finite two-case revisions, independently reviewed full source facts.
_LEGACY_DUPLICATE_PLANS=[('e090c8ec-0654-4677-bbdb-a0c73843f2e3', 'd67fc4c0-3967-4371-83d3-12a03d1b430b', '62914ca3908848ec0515ae70b117cfff96122e4a409449a687ebdf2a95bc9f66', '7280939ec8a638450857fa252d01b8c897abff0c73d478fc262d7b8cf000900d', ('0b40095c8de41138930ee1ab',), ['https://www.stv.jp/news/stvnews/kiji/stee463a050bbb4c19a740cce148d4f784.html', 'https://www.uhb.jp/news/single.html?id=62793&img_name='], '10月13日札幌市北区太平の自転車と車の事故、学生の搬送を発行元2本文で照合。'), ('8402e218-cae2-418d-9d9b-77207ebd89f6', '0b21a274-d26e-44f3-b8f6-d78f5a018c03', '74fac160dc8875a7a35f1e81169e7dd934082b5196c61e7490409748007d4689', '8c1d12e0447c098a65917562ede557ff5a48d5abc63215026fa00f6da94d4064', ('4b32c837d1fcf9db0e401a0e', '008b01945b62f2d70295745c', 'be47540363694f43bc15e822', 'dd5b2fa55186b05f75a443a6', 'f8f17795228222d113e4ca3b'), ['https://www.stv.jp/news/stvnews/kiji/stc47b1c424f064042908f751d7c600590.html', 'https://www.khb-tv.co.jp/news/16958298', 'https://www.kab.co.jp/news/article/16958351', 'https://www.htb.co.jp/news/archives_39945.html'], '10月12日南区石山の火災のSTV初報とANN系列本文、HTB後報の検索索引全文をケース単位で照合。HTB直URLは現時点404、未取得の別後報は保留。'), ('7c750c9e-3449-4a0d-b176-62b7f749c838', '9dd03701-c4a1-44d2-a6bf-f8279ba02bfd', '31f94d4ef4d26f744d77f2dd4be0455f9630d37c7909e37917ca65c2fc2b863a', '15cac5dca541fd71dc31e061c60eb15eb457f388ff81f64cfb7eda4a5111a217', ('2bfaa3ceb4c2a6736d166f79', '8123dd2c38d83d83f01a1c77', '9b00f33c857c7fadc76112c3', '0b13e7b0ce6b6ff26c816772', 'e3f12540da44650c96c53e8e', '324b3a95c1116f13b48ae650', 'b955f6550ada165cc2253e33', '1f9f6224d039e135a7488080'), ['https://www.city.eniwa.hokkaido.jp/soshikikarasagasu/soumubu/shokuinka/jinji_shokuin/3/8518.html', 'https://www.fnn.jp/articles/-/1130821'], '10月10日の同一市職員逮捕について市公式発表と発行元全文で照合。'), ('b565866f-bfb4-4888-b054-97e69d71a3f2', '2af412e0-853d-4a8c-9aae-3be20f337075', '9c931aa581cefb2158dcad7e3f13ae527c89a3bc4d2d8b79e2b5d329cc98617a', 'cd89bea838cf3afd4d45cf915e8047a7fad4e9a40a814c7cbce6813dec3aea07', ('36b4eb5a7230cd29f10874c8', 'cdf58d2acd7159f65224e34e', '9c35f6e55743bb1d9eb9b564', '1b44aee8e3098f70f6f417b6', '0e96942867d0c8a0faf38b5d', '3ef1e48c2ab55c33f48c6540'), ['https://news.livedoor.com/article/detail/32534421/', 'https://www.fnn.jp/articles/-/1130413'], '10月9日札幌市白石区の工具窃盗容疑について正規STV配信の全文と同一日時・場所・事件内容を照合。FNN直URLは現在404。')]
_EXPECTED_REVISION.update({'0b40095c8de41138930ee1ab': ('3403e896d3a3960c95b98d450c412bc2d957a5aa53eada57d10d309223c1b6bd', 'a10ca33cd76ae29f3320abed7f347a45e796b01adcbf9cc0e48f77007fefc99a'), '4b32c837d1fcf9db0e401a0e': ('1578054a5c5340aedbeb4628ce5f7e93da04cbbf83a151bb589f145f252ad0ca', 'd44b6d9e2c58bdc6c3a926bca82b5dfbe142a78f8dbe4e33b45f4c8062faf4fb'), '008b01945b62f2d70295745c': ('313d45039f247f9d0ad77e919c16dced56a066a772a8b82804ec967a827a9305', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), 'be47540363694f43bc15e822': ('3328d7b3ae4684f92fba5fd9e62f896c5a6d4a66b734bcb0575a6cc4b8bb29ee', '325270a440b1b71b67c4366f0c7de00a4355f2dca7b73366e572cb0a02fc6fb4'), 'dd5b2fa55186b05f75a443a6': ('969d7dc377f1a490bf852f59b10e5fa0db1afca053fb44f655be412cebc4597a', 'b21324c07398b143e597fde17d9907ba5ef592328583fbe8011cf16d442c2d88'), 'f8f17795228222d113e4ca3b': ('372ef07070dd2e1a63133c3cf71b03129815f3d79ec71c65fc54fee0c51d0826', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), '2bfaa3ceb4c2a6736d166f79': ('314b703e942cbea54337883f6e70098b501a901cb44e9e5bc218c623d2c6fb8e', '4435162c32d3f21be73f907e38b49189cd48013820c017b9163b778f6a09869d'), '8123dd2c38d83d83f01a1c77': ('bc461fa3fe8173fa1f3805ec909482710f1930608a50b482161bef6e5f41924d', 'd92c23cd1004a2b30d93bc6c41774902939b699d4ffb39ceb91f30d6e5b3ea85'), '9b00f33c857c7fadc76112c3': ('61e91cdcc52d203772295db41c8e37823e5f46ffc0416a763710306df1d0496d', '9969b0679931cc10ced9f282d61d4f3f3b7ab730c9f229ace90beff3710be070'), '0b13e7b0ce6b6ff26c816772': ('e1467ea03e1963fb22edbd793093b36c7fe805fcb5c02e37097311662ba42352', '58b2c90ae1e1eba327533e80bf81075913d164c8ae5224b8821b69aeb4e61674'), 'e3f12540da44650c96c53e8e': ('d5968cdbd77fee8e38b8e630f5847ab4007c2d75c8b444b2052d2054e78f00b7', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), '324b3a95c1116f13b48ae650': ('b9b3dda4ced09861648a5ffb228e3c209eadd0d485eecf39ee16993c88ee5058', '3972081ba8c7a54342221ee587f95d0a9aa679bd0013063d3e43cf7115e56d2f'), 'b955f6550ada165cc2253e33': ('ceab24c28a6add3567106ceb2c8751ad8a230a2ff46c53bfd441ed1b998a734a', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), '1f9f6224d039e135a7488080': ('51a79850d6a5d302c1f4d8d504829229582dfd7ac3dbb1f555eb71035bd1ba0f', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), '36b4eb5a7230cd29f10874c8': ('e8f47414bce65ddfe3a5483715511b83389515f7a6730b6fb67f75c9d04850c8', '680f026a9c374d30e04049617191485bed70f2d096d4cca1cbdd826bdb6c956b'), 'cdf58d2acd7159f65224e34e': ('fbf6b3acd1cc215dd13677b05624974e4668bbc02cc68d87a688891ae3e48283', '09eb9f71c9423636687fad895ef492535216338a57a571ea3a2809c2610d0ec1'), '9c35f6e55743bb1d9eb9b564': ('2c7b7e269018ab14a38cdd897930e33d59d3b3c09103715f724a4e11d898bcc1', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), '1b44aee8e3098f70f6f417b6': ('cd33133c16c221cc73b250c0c07f3c8c9acd3de634ab5eac406f1ca4dbf3f8e6', '042b9a67cde9060cbc81cbc32c46533e9a2e1eaf8780c21027ff6e948c12984f'), '0e96942867d0c8a0faf38b5d': ('ae9836549ef3772a594aaf0d6a8a7a440e7df75362c3dee9858022c8800fb647', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), '3ef1e48c2ab55c33f48c6540': ('7bf66f827793d8e2712f032b1b41c4782daff2bfce68d50aa9f0319f88ebb611', '8253f6cf70d2c1a41f7a66aa331d07203d0fea35412f07c1ced9f3348d445da7')})

MERGE_LEDGER='operator_legacy_case_merges.json'
_DIRECT_READ_DECISIONS.extend([(('bab5ba4f28b1d49c445d9c8c', '6f4509e3b2d23cac9ce71a56'), 'a344ef1c-cae5-424d-805f-ad8a69c27939', ['https://news.livedoor.com/article/detail/32521089/', 'https://www.htb.co.jp/news/archives_39889.html', 'https://www.uhb.jp/news/single.html?id=62677'], 'STV正規配信全文とHTB・UHBの検索掲載内容で、10月8日発表の同一事件を確認。HTB/UHB原ページは再取得できず、記事本文同一性でなく既存事件への照合。'), (('ec2b4bd6ca730171118b89b2', '861d1ab35d7e8798459acd28'), '94f0509e-43e6-462e-b16e-20841b269827', ['https://www.keidanren.or.jp/speech/kaiken/2026/1008.html', 'https://www.keidanren.or.jp/journal/times/2026/1029_01.html'], '経団連公式の10月8日共同記者会見と同日懇談会の開催報告を確認。IRについては会長の見解であり誘致決定ではない。旧同日会合ケースに照合。'), (('51b533107f8cacb227a5c8b1', '4e0839a0eaecaec34059786e'), '45d087ed-d6ca-4e09-a2aa-ba536362355e', ['https://www.ce-hd.co.jp/wp-content/uploads/2026/10/20261009_heigou.pdf', 'https://www.jpx.co.jp/news/1023/20261215-11.html'], '会社10月9日適時開示にて先行TOB成立と1月13日上場廃止予定の根拠を確認、取引所12月15日決定も確認。元10月記事の同一性を断定せず既存取引案件に照合。')])
_EXPECTED_REVISION.update({'bab5ba4f28b1d49c445d9c8c': ('dbd88443edcbb5c5c905dd763eeffc37666680b437b241af5e8525a9f24c9882', '362b75c630c848d6b6d9ed502821c2a7980e07d3ae33911921dfb11037f6dfdb'), '6f4509e3b2d23cac9ce71a56': ('918602823c6712589e32ecca7116b090193b7cdb828b98f97d7253b542f2983d', 'f8782dfbda7b1efb412bedbff2abf62f2aa00e841d7a68f9534ff97a05383fff'), 'ec2b4bd6ca730171118b89b2': ('9332c3401f2fdef67dc20b7f89c5bc767025c88a0d9cb9eefd72bf0f8c568685', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), '861d1ab35d7e8798459acd28': ('bbb11a102790def7bd4f4f860e11e9380a2695a5972223315a63143fe07f39b2', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), '51b533107f8cacb227a5c8b1': ('f63c1c7525f12f61cb68ec62753adf3e8501667bb3c53fc23d9f41ec8229caf0', '3972081ba8c7a54342221ee587f95d0a9aa679bd0013063d3e43cf7115e56d2f'), '4e0839a0eaecaec34059786e': ('1de69bf2022d170cd25fd71d896a97fa5e07651509af14c6a1482c13f036bd62', '3972081ba8c7a54342221ee587f95d0a9aa679bd0013063d3e43cf7115e56d2f'), '909a56cbf8409bf59104f2f3': ('fc88e6618bf42b0f1d83930fe11808ea3c8569dd5c1fc3918706df25c84fc078', '3972081ba8c7a54342221ee587f95d0a9aa679bd0013063d3e43cf7115e56d2f'), '1c1598f0754c564290442436': ('05454b7d7cb8850e31fc8c1d702d0e6512d70199db3a7277da37e36a5c5352a6', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), '82e03a34bea4c12a8e08daf6': ('6e58c4d3f72eb0e5ce1398026fdf8b710d67a2ffe4ae1f17f420aa1b4bcccb5e', 'c6885ad395beba8435e21b6f38258f704ae2664cec9940fc871fba7887ade9a6')})
_LEGACY_DUPLICATE_PLANS.append(('bed0281a-e6f2-4cdf-89e1-09d1e20f1a13', 'fb3fcaa7-b236-4ffa-92f6-26c9d27817fe', 'fcdaa81e52e843a21fb4d58b9861480152a96a80b9c1d7f64147b59d12535f5d', 'c185ac8855b6448381821eda7393321927c4b89925570f8dd981426a7df10f1d', ('909a56cbf8409bf59104f2f3', '1c1598f0754c564290442436', '82e03a34bea4c12a8e08daf6'), ['https://news.livedoor.com/article/detail/32547433/?from_page=internal', 'https://news.livedoor.com/topics/detail/32547609/', 'https://www.stv.jp/news/stvnews/kiji/st78d034b06ed44ff7b0f291dedf0b159b.html', 'https://www.youtube.com/watch?v=H0BuEYvRaDU', 'https://www.htb.co.jp/news/archives_40014.html', 'https://www.fsc.hokudai.ac.jp/saikai/'], '10月12日午後3時の北大植物園のシカ出没をSTV速報正規配信全文、STV公表索引とHTB公式動画説明、10月16日後報全文・大学公式再開報告で確証。負傷・事故ではないため地域・インフラ側を維持し、旧別分類ケースは履歴に保存。初報・中継・同日後報は同一案件。'))
# Explicit manually verified category conflict, limited to the exact known pair and revisions above.
_LEGACY_CATEGORY_OVERRIDE=('bed0281a-e6f2-4cdf-89e1-09d1e20f1a13', 'fb3fcaa7-b236-4ffa-92f6-26c9d27817fe', 'fcdaa81e52e843a21fb4d58b9861480152a96a80b9c1d7f64147b59d12535f5d', 'c185ac8855b6448381821eda7393321927c4b89925570f8dd981426a7df10f1d', '地域・インフラ', '事件・事故')

_DIRECT_READ_DECISIONS.extend([(('3410c421d101a2a77fdadd80', 'a4117792943aefea9261184c', 'd5321feb2296be7b79e5cf9f'), 'fbecb958-e0f1-470b-a84c-37f73542972b', ['https://www.uhb.jp/news/single.html?id=62731'], 'UHB発行元の全文と旧同日公園事件の年代・当事者・状況の個別一致を確認。元リレー本文の同一性は断定しない。'), (('b52fa58ee7c44c9574c96a82', '5b08e05ce6b342563238d2fb', '230460951873ea4914380b1d'), 'cd3f5f7e-7ba9-4e72-886f-550866a8433d', ['https://kumanichi.com/articles/2044923', 'https://www.fnn.jp/articles/-/1130228'], '共同通信の正規配信全文とUHB/FNN全文で10月9日の控訴審期日と船体返還見通しを確認。10月原報の時点を12月の実進展と混同しない。')])
_EXPECTED_REVISION.update({'3410c421d101a2a77fdadd80': ('62f3a7773f6a2b4075ebd8e3ebaa2e3a35abf354bf5aa0e3d9d5281bf264e323', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'), 'a4117792943aefea9261184c': ('1fa8d77f9645f01ba0356875142867a91c8679035f486b2a6355f97c0d076cc3', 'b319e4a86cf287ffdb8f0a23c4d59a7b31bd5c6d179db0cd982e63304a04907e'), 'd5321feb2296be7b79e5cf9f': ('0083fa4d874e68b55e59c98c6e35fc5e1c29ac8a6bd6c10c5e0589b6172395a6', 'acc94f0c07403606b27da7d44a300ed9f188c17e312521d3b688c8436cd76889'), 'b52fa58ee7c44c9574c96a82': ('a7873683669d5f1fb2412bfa6ee40809d11e6191e25934d2c36775c57b435f4f', '1f34deabe2c4b5cc281a279460be8e74503d4ad31e3e2b01259aab03c662a51a'), '5b08e05ce6b342563238d2fb': ('418576d9af2650b9d4ae5407e14b17a070912753193c2273b58d97b79a7b749b', 'a7363bc6bcf54240aaa14456e067b85d815650f108747fd6d1dd48578e89f0cd'), '230460951873ea4914380b1d': ('343231cb90865939e878d90d6cf881c48f22315aade771385c30043e89e07054', '50948d39fad5bf6e0a456b7fdd3ae6500499ad66e0c9497da287ad448a67b422'), '7a1671682b1cf0d14bb50ca7': ('6788d79d46155c4c29dcb994b1e1db7aa22a1bc47265851ba1769a5074a53f3f', 'f6b826d954d690498180973bff72652fd2d705611f7734db9eb961235eff3870'), '85146421524dc7ac90af3282': ('e38134af0a5086f41f3ef464ee62bae14774fc34abd10aef2f255220299cfa58', '8b4c7dcf7f0683849221659e5b3b7363727fd941bdb41b3d08809fa98a7b9105'), 'eb78d46fd6be00da0684c9ac': ('c17970d3e34cbd3b82e13b28d08a657856495a7ceb2f182999b9f194b9244d55', '6b33a105c7357b3df71fdd988967bd46c4cc621ff2408ec4de258d7f7e7e5330'), 'd48a7c8a764e6b433c104767': ('2352cc319107e68bdf5c1a1bbb4da980485966fcad99ed4ef03781f58bb81c17', '8de59bdb02b8a88f3bb691c4a5375bebb6b333f99e10f00ff9fab6f8c5890f1e'), '05c962363a18b8f9af2228dc': ('4c9f9db538a83d1929bf26707bee96031e4da04a9c75db3626938fcfa1a53d96', 'a1939c9350082416a67ba549e10f872ddddfc3015d0d21f78dbb7da5fe8e1b8b'), 'e515d567c1fbdaef38c940cb': ('a983f8a6a006f737fa62e1baf86d2fd4d5b44b511e168991fc32b6efcdf02317', 'dbdf3693883ea9f30c3c4e7717c962969d37dcdbb8ee79949cdeb9344949f96f'), '9fd1cc99f5bd6cd5fc3ecf16': ('1803782ed6cc88360bb044750dd4973832f59f1560ecb7abececd1d347194279', '0d210e2ce6519f0fc466cb845f73137442687ac5cac3cc4933f45dcb7b0dba0a'), '39497aec9d4a2bc8f5f0dced': ('0305a83b4bb2261ac4b00f2e9e7fe95b818bc4456d853765280ce5440240674c', '0dcf6479e357908be48c9efd1bf95dd606407f80f8d3d1de72dff8fed684205b'), '190c2ef1c52600a7f304e055': ('a81b81cd590a5e9e14210f36b5221fcd895dbf654b26614c8d7b86a68808fff0', '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd')})
_LEGACY_DUPLICATE_PLANS.append(('9306d825-ed38-4ba3-a70b-df864f172f2d', '1bd9c7a6-b3e1-4e54-beab-60115b5e0726', 'c43f0de57f8d7538ac6af5197a1bc0c165a9a2d79e7f5a38d111c06dd208d40b', 'fa3e4dce08dbfa68a8bcc7def96fe5540776029c548c4082f69476cfe7a00171', ('7a1671682b1cf0d14bb50ca7', '85146421524dc7ac90af3282', 'eb78d46fd6be00da0684c9ac'), ['https://www.fnn.jp/articles/-/1130410', 'https://newsdig.tbs.co.jp/articles/hbc/3003757'], '10月9日逮捕の同一事件をUHB/FNN全文およびHBC同日同題名・同発行時刻の原掲載面で照合。HBC本文の完全取得とは区別。'))
_LEGACY_DUPLICATE_PLANS.extend([('c5514141-1147-4ab7-b1c4-ee24ae6c94dd', '0b65c57a-4dc7-4ff6-a818-fdaaf5d25ac3', '2e5bb12888dbbc3cb3fd7ef0f1cf64a9ef315e897e1cafd839353e7079dc910c', '68859155f27ef51c01a750194fa043ee4ff2702cbac74d977e2d9c3e2c104c54', ('d48a7c8a764e6b433c104767', '05c962363a18b8f9af2228dc', 'e515d567c1fbdaef38c940cb', '9fd1cc99f5bd6cd5fc3ecf16', '39497aec9d4a2bc8f5f0dced', '190c2ef1c52600a7f304e055'), ['https://www.fnn.jp/articles/-/1131549', 'https://www.uhb.jp/news/single.html?id=62784', 'https://newsdig.tbs.co.jp/articles/hbc/3005135'], '10月11日豊平区の同一学校侵入事件についてUHB/FNN全文で原報と相互照合。STVの2つの同時刻同題名とHBCの同日独立題名は一つの案件として扱う。未取得の旧元本文の同一性は断定しない。'), ('c5514141-1147-4ab7-b1c4-ee24ae6c94dd', 'c3db09a6-f6aa-490a-a3eb-c1a52a93bdbd', '2e5bb12888dbbc3cb3fd7ef0f1cf64a9ef315e897e1cafd839353e7079dc910c', 'c84be1724fef95ebbd426e8ddf2341d2dcc832cacf450302834e31cc1e9e2b65', (), ['https://www.fnn.jp/articles/-/1131549', 'https://www.uhb.jp/news/single.html?id=62784', 'https://newsdig.tbs.co.jp/articles/hbc/3005135'], '10月11日豊平区の同一学校侵入事件についてUHB/FNN全文で原報と相互照合。STVの2つの同時刻同題名とHBCの同日独立題名は一つの案件として扱う。未取得の旧元本文の同一性は断定しない。')])

# Further source-level adjudications without re-fetching old relay URLs.
_DIRECT_READ_DECISIONS.extend([
 (('da462b0cbfd711d8d61f2bdb',),'4002f5d8-6c3f-4678-afee-87597a7cb104',['https://www.fnn.jp/articles/-/1129543','https://www.uhb.jp/news/single.html?id=62693','https://kumanichi.com/articles/2044420'],'2026年10月8日の2名の再逮捕をUHB/FNN全文・共同通信正規配信で確認。同じ捜査上の進展。個々の犯罪事実の混同を避け、旧Google元本文の同一性は断定しない。'),
 (('f1512838b6c9a2b621184e35','61aa60985bcf3f5eef99710a'),'8402e218-cae2-418d-9d9b-77207ebd89f6',['https://newsdig.tbs.co.jp/articles/hbc/3005780','https://www.htb.co.jp/news/archives_39945.html','https://www.uhb.jp/news/single.html?id=62771'],'10月12日南区石山の火災を独立2発行元の全文、HBCの原掲載時刻・同一見出しで確認。HBC全文未取得は維持、事件単位で既存案件に照合。'),
 (('45d483a471fec2303b4d0072',),'5476859f-fa90-4ad0-a0ff-f12c0115af0c',['https://www.youtube.com/watch?v=u4SNhREfeKo'],'HTB公式配信の同一見出しと公開説明により10月5日夜から6日の警報・冠水の既存案件を確認。元Yahoo本文の同一性は断定しない。')
])
_EXPECTED_REVISION.update({
 'da462b0cbfd711d8d61f2bdb':('e137c802e423b5ea8ed2a6f5cf330f3aa8f0bc0a87e53b4613d3f8f53776b243','a9e059b1d55eeabb653da00b08a17e83d877d1d05a08b3947e2bd76263f7d605'),
 'f1512838b6c9a2b621184e35':('85ff9074eb8c1feda0974fee4141524a905ca6a902be5ac3920376f2510694ff','89070fbdd309536119c543141a9b99e946e3dc920fc44b99868ed7c650596e32'),
 '61aa60985bcf3f5eef99710a':('d1fc7191233009574d730ce693d9572a60bf24b813ac47ba0ec2e662b3830545','024582f2744781082df5334027e8748bedf2befd7fe9a22cf6792b6018e6e648'),
 '45d483a471fec2303b4d0072':('dc754f2726424ff4e706b3c6ff6cf9c14c6c3b9356189ccecbc8a0f427b0f06b','1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd')
})

def _reconcile_exact_group(events,public,outbox,records,now,plans):
    # Only explicitly supplied, revision-pinned plans for one target. All
    # secondary cases are checked before any mutation; do not fold one first
    # and strand the others across an ambiguous revision or a partial save.
    from merge_safety import validate_saved_update,UpdateHeld
    from publication_safety import publication_issues
    keep=plans[0][0];expected=plans[0][2]
    if len(plans)!=2 or any(x[0]!=keep or x[2]!=expected for x in plans) or len({x[1] for x in plans})!=len(plans):return 0
    a=next((e for e in events if e['event_id']==keep),None)
    pa=next((e for e in public if e['event_id']==keep),None)
    if not a or a.get('merged_into') or a.get('publication_status')=='held' or outbox.get(keep,{}).get('status') in ('withdrawn_editorial','conflict'):return 0
    others=[]
    for _,other,_,eh2,_,urls,note in plans:
        b=next((e for e in events if e['event_id']==other),None);pb=next((e for e in public if e['event_id']==other),None)
        if not b or a.get('category')!=b.get('category') or outbox.get(other,{}).get('status')=='conflict':return 0
        if b.get('merged_into') and b.get('merged_into')!=keep:return 0
        if not b.get('merged_into') and (b.get('publication_status')=='held' or _hash(b)!=eh2 or not pb or pb!=b):return 0
        if b.get('merged_into') and (not records.get(other) or records[other].get('original_source_digest')!=eh2 or records[other].get('target_event_id')!=keep):return 0
        if pb and _hash(pb)!=eh2:return 0
        others.append((other,b,pb,eh2,urls,note))
    if _hash(a)==expected:
        if a!=pa or any(b.get('merged_into') for _,b,_,_,_,_ in others):return 0
        merged=deepcopy(a);articles={x['url']:deepcopy(x) for x in a.get('articles',[])}
        for _,b,_,_,_,_ in others:
            for article in b.get('articles',[]):
                if article['url'] in articles and articles[article['url']]!=article:return 0
                articles.setdefault(article['url'],deepcopy(article))
        merged.update(articles=list(articles.values()),article_count=len(articles),source_article_count=max(len(articles),a.get('source_article_count',0)),last_article_added_at=now,updated_at=now)
        merged['legacy_merged_event_ids']=list(dict.fromkeys(a.get('legacy_merged_event_ids',[])+[other for other,*_ in others]))
        try:validate_saved_update(a,merged)
        except UpdateHeld:return 0
        if publication_issues(merged):return 0
        for other,b,_,eh2,urls,note in others:
            records[other]={'target_event_id':keep,'source_event_id':other,'original_target_digest':expected,'original_source_digest':eh2,'target_digest':_hash(merged),'source_urls':urls,'note':note,'reviewed_at':now,'source_count':len(articles)}
    else:
        # Private outbox may already have been applied to target; verify all
        # durable group members against the exact final target revision.
        if any(other not in a.get('legacy_merged_event_ids',[]) or records.get(other,{}).get('target_digest')!=_hash(a) or records.get(other,{}).get('original_target_digest')!=expected or records.get(other,{}).get('original_source_digest')!=eh2 for other,_,_,eh2,_,_ in others):return 0
        if pa and _hash(pa) not in (expected,_hash(a)):return 0
        merged=deepcopy(a)
    n=sum(1 for _,b,pb,_,_,_ in others if not b.get('merged_into') or pb)
    if not n:return 0
    baseline=outbox.get(keep,{}).get('base_digest') if outbox.get(keep,{}).get('status')=='prepared' else _hash(a)
    outbox[keep]={'base_digest':baseline,'event':merged,'status':'prepared'}
    events[events.index(a)]=merged
    for other,b,_,eh2,_,_ in others:
        held=deepcopy(b);held.update(publication_status='held',merged_into=keep,publication_reason='原文照合済み同一案件。既存掲載先に統合。')
        events[events.index(b)]=held;outbox[other]={'base_digest':eh2,'event':held,'status':'withdrawn_editorial','merged_into':keep}
    public[:]=[e for e in public if e['event_id'] not in {keep,*[other for other,*_ in others]}]+[merged]
    return n

def reconcile_public_duplicates(state,events,public,outbox,now,plans=_LEGACY_DUPLICATE_PLANS):
    """Manual, revision-pinned historical case correction. Never delete sources."""
    from merge_safety import validate_saved_update,UpdateHeld
    from publication_safety import publication_issues
    path=Path(state)/MERGE_LEDGER
    ledger=json.loads(path.read_text()) if path.exists() else {'version':1,'records':{}}
    records=ledger['records'];n=0
    from collections import defaultdict
    grouped=defaultdict(list)
    for plan in plans:grouped[plan[0]].append(plan)
    for keep,items in grouped.items():
        if len(items)>1:n+=_reconcile_exact_group(events,public,outbox,records,now,items)
    for keep,other,expected_keep,expected_other,keys,urls,note in plans:
        if len(grouped[keep])!=1:continue
        a=next((e for e in events if e['event_id']==keep),None);b=next((e for e in events if e['event_id']==other),None)
        if not a or not b or a.get('merged_into') or a.get('publication_status')=='held' or (a.get('category')!=b.get('category') and (keep,other,expected_keep,expected_other,a.get('category'),b.get('category'))!=_LEGACY_CATEGORY_OVERRIDE):continue
        pa=next((e for e in public if e['event_id']==keep),None);pb=next((e for e in public if e['event_id']==other),None)
        old=records.get(other)
        if b.get('publication_status')=='held' and b.get('merged_into')==keep and old and old.get('target_event_id')==keep and old.get('target_digest')==_hash(a):
            # Finish removal if the two public files were saved separately.
            if pb and _hash(pb)==expected_other and (not pa or _hash(pa) in (expected_keep,_hash(a))):
                public[:]=[e for e in public if e['event_id'] not in (keep,other)]+[deepcopy(a)];n+=1
            continue
        if b.get('publication_status')=='held' or b.get('merged_into') or _hash(b)!=expected_other:continue
        if (not pa or pa!=a or not pb or pb!=b or outbox.get(keep,{}).get('status') in ('conflict','withdrawn_editorial') or outbox.get(other,{}).get('status')=='conflict'):continue
        if _hash(a)==expected_keep:
            merged=deepcopy(a);articles={x['url']:deepcopy(x) for x in a.get('articles',[])};conflict=False
            for article in b.get('articles',[]):
                if article['url'] in articles and articles[article['url']]!=article:conflict=True;break
                articles.setdefault(article['url'],deepcopy(article))
            if conflict:continue
            merged.update(articles=list(articles.values()),article_count=len(articles),source_article_count=max(len(articles),a.get('source_article_count',0)),last_article_added_at=now,updated_at=now)
            merged['legacy_merged_event_ids']=list(dict.fromkeys(a.get('legacy_merged_event_ids',[])+[other]));
            try:validate_saved_update(a,merged)
            except UpdateHeld:continue
            if publication_issues(merged):continue
            record={'target_event_id':keep,'source_event_id':other,'original_target_digest':expected_keep,'original_source_digest':expected_other,'target_digest':_hash(merged),'source_urls':urls,'note':note,'reviewed_at':now,'source_count':len(articles)}
        elif old and old.get('target_event_id')==keep and old.get('original_target_digest')==expected_keep and old.get('original_source_digest')==expected_other and old.get('target_digest')==_hash(a) and other in a.get('legacy_merged_event_ids',[]):
            # Target outbox already applied after a partial previous save.
            merged=deepcopy(a);record=old
        else:continue
        held=deepcopy(b);held.update(publication_status='held',merged_into=keep,publication_reason='原文照合済み同一案件。既存掲載先に統合。')
        prior=outbox.get(keep,{});baseline=prior.get('base_digest') if prior.get('status')=='prepared' else _hash(a)
        outbox[keep]={'base_digest':baseline,'event':merged,'status':'prepared'}
        outbox[other]={'base_digest':expected_other,'event':held,'status':'withdrawn_editorial','merged_into':keep}
        events[events.index(a)]=merged;events[events.index(b)]=held;public[:]=[e for e in public if e['event_id'] not in (keep,other)]+[merged]
        records[other]=record;n+=1
    if n:atomic_save(path,ledger)
    return n

def repair_legacy_subject_error(state,events,public,outbox,now):
    # This one old headline-derived summary misattributed the agency.
    # The October original was independently read in full; preserve the
    # historical reporting date and do not fabricate a new case or progress.
    from merge_safety import validate_saved_update,UpdateHeld
    from publication_safety import publication_issues
    eid='cd3f5f7e-7ba9-4e72-886f-550866a8433d'
    original='dad25d6ae32ea54b6f086aa0a2b5956a8efd51aebbb4b6a61cddc3a927791390'
    a=next((x for x in events if x['event_id']==eid),None);v=next((x for x in public if x['event_id']==eid),None)
    if not a or a!=v or _hash(a)!=original or a.get('publication_status')=='held' or a.get('merged_into'):return 0
    o=outbox.get(eid,{})
    if o.get('status') in ('withdrawn_editorial','conflict'):return 0
    fixed=deepcopy(a)
    fixed.update(summary='10月9日の報道時点では、知床沖の観光船沈没事故の控訴審は12月17日に札幌高裁で始まる予定だった。一方、証拠として保管していた船体は釧路地検が12月にも運航会社側へ返還する見通しとされた。',latest='10月9日、控訴審の初公判予定と釧路地検の船体返還方針が報じられた。',updated_at=now)
    fixed['editorial_correction_sources']=['https://kumanichi.com/articles/2044923','https://www.fnn.jp/articles/-/1130228']
    try:validate_saved_update(a,fixed)
    except UpdateHeld:return 0
    if publication_issues(fixed):return 0
    baseline=o.get('base_digest') if o.get('status')=='prepared' else original
    outbox[eid]={'base_digest':baseline,'event':fixed,'status':'prepared'}
    ledger=Path(state)/'operator_legacy_fact_repairs.json'
    items=json.loads(ledger.read_text()) if ledger.exists() else {'records':{}}
    items['records'][eid]={'original_digest':original,'corrected_digest':_hash(fixed),'previous_summary':a['summary'],'previous_latest':a['latest'],'source_urls':fixed['editorial_correction_sources'],'reason':'原文の返還主体は釧路地検。札幌高裁は控訴審を開く裁判所。','checked_at':now}
    atomic_save(ledger,items);events[events.index(a)]=fixed;public[public.index(v)]=fixed
    return 1

_EXPECTED_REVISION.update({
 '8fa43d49ff662cc0ff374cc8':('87740f4406c91b40ebe93a159a3d13b3984715ac86972721423bd69efe6f9887','1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
 'c84915abc7f97497c1c264db':('03b5ea407f9f770560867b217556e277755f32f681b80332029713bbd3e93b76','1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
})

# Completed manual source investigation, 2026-12-27. Exact archived revisions only.
# Notes are original editorial facts, not copied publisher bodies.
_REMAINING_REVIEW_REVISIONS = {'759e7842c97b408bf49d2dca': ('c5b137c805083511787057dd13abab8c0141f38611c9e3211a528a8f809eb101',
                              '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
 '7fd31984630b55b22ef23081': ('e197f0250514ff790beb80bad40c2241e96e29a179fdb764d974c64f269debe7',
                              '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
 'c5281b810d2f91da6b94b41c': ('3221d470abbb8be98a9e223253a8b82aaee772946b2b77e8f3cf9e449b37582c',
                              '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
 '7122cb591c82600e489757e5': ('887132eb966096bd1eb951b9a613e4514a4998b3c37b9ac15e2a4e17942171ff',
                              '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
 '6c1659512e0e40f27c84ae44': ('01734fc3ce13ce914d730e6586fd3f57beefa299b1a0b9a7a8dd897fb4cf9f19',
                              '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
 '14c150015679a619e1884a8e': ('576d3eba2f3a13f82a20c6150ad6d7afc64ac288f1140e2a6b9da320c1eb6937',
                              '3972081ba8c7a54342221ee587f95d0a9aa679bd0013063d3e43cf7115e56d2f'),
 '7902d0ab50a5bf3cec7189db': ('3d54bf876e4c12fe8ee9e39aaf4fc0e1374c6e4bc799b37fc8ed12f63605afbb',
                              '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
 '1bec8c2c0ae8a8320214b627': ('3e3e6cc5997558a607ab3bf97de727feca07e5e028c5d8eb6fc84176ef8187f4',
                              '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
 'd5658e2e0b1b78ed214f0980': ('8c989836c45a30ecdadc6ce865b5c059617f367bde4fe38117565cc2cef504ab',
                              '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
 '72ee180a789912badb7b443f': ('4a95e3789fea236ae944075af4834b4f85cb9e7a346597371995ff6756e56409',
                              '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
 'ee2a8aad3edb46f46e5fc978': ('7780ea1f938f69b5923e270fcebec065c4734e6c7e0c74b87044df4559c81606',
                              '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
 '066af60b8d9a305921abb12b': ('fd1e466d1f7fd80bec490271114c21d7e59be71a2640d497f40660ba9b2ef6d8',
                              '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
 'a85dd5b47de48894d2457c36': ('9e26adc59f508062e9962f6c791ef9687b1b35057d5ce1aabd53990522092ad9',
                              '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
 '68d6e5dfc53286bb8a89c28f': ('4bf6f825c1d8aca8feee85d7af0781e3b967f028a42f5bd9c90ae25759f47c0b',
                              '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
 '268e02569d0f966a769d6d9c': ('6b524f9e3eecaab077e07b51668e2c5b995d9b1208b40c2b259cb245ef6dcf18',
                              '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
 '7c2b9d5577a548b644422998': ('6cf2c565ca1161f83adc94ac626c28ad1adf7e88a382dbd85c8aef1de7ba1f02',
                              '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
 '1a306ad2d8cdb0b91a5d759c': ('b73372377c0d32e4a887811d752557ba1d0cbbc8a28acfb8d858d616392ae28c',
                              '1220b5c6e4722ce39df2abcc5f963369168dcebfc9c61c84c135c44be33761bd'),
 '11aaf8d390b802116bae0a6d': ('aaddac48ea0e1d92d985e87f8d95b6b620147340eb1656b3dce0c44af40705ea',
                              '3972081ba8c7a54342221ee587f95d0a9aa679bd0013063d3e43cf7115e56d2f'),
 'c1eb8577d6408b0beac26b75': ('0aa3cd36cb9a6e383dd9b326695dc66b503b0951f1c4b69c83cbc2f38fbcdc59',
                              'b4c4ba4f26c526c615561ac82e2a6c4f78c28fd28486657f3dc54d6e891cffed')}
_REMAINING_REVIEW_RESULTS = {'759e7842c97b408bf49d2dca': ('verified_submission_publication_pending',
                              ['https://luhu.sakura.ne.jp/wp/archives/506', 'https://www.hokudai.ac.jp/news/2026/08/post-2433.html'],
                              '大学教職員組合の情報公開ページは市から受領した10月1日付報告書の存在を確認できる。原報告書全ページと掲載経路の確認が残る。'),
 '7fd31984630b55b22ef23081': ('source_detail_unverified', ['https://luhu.sakura.ne.jp/wp/archives/506'], '市への報告書提出は確認。管理帳簿失念の事実は報告書原文全ページ未確認のため断定しない。'),
 'c5281b810d2f91da6b94b41c': ('verified_new_case_publication_pending',
                              ['https://www.uhb.jp/news/single.html?id=62670'],
                              '発行元の10月8日本文で2016年札幌市豊平区の事件の起訴を確認。小樽・千歳の別事件と混同せず、正規本文保全・公開ゲートへ回す必要あり。'),
 '7122cb591c82600e489757e5': ('verified_official_prior_request_publication_pending',
                              ['https://news.livedoor.com/article/detail/32510914/', 'https://www.sapporo-cci.or.jp/web/request/details/post_22.html'],
                              '10月7日記事はスポーツ評論と9月24日付公式要望の再紹介。開催決定ではない。既存のホテル予約案件とは別個の公式要望として取込可否を確認。'),
 '6c1659512e0e40f27c84ae44': ('verified_official_prior_request_publication_pending',
                              ['https://news.livedoor.com/article/detail/32510914/', 'https://www.sapporo-cci.or.jp/web/request/details/post_22.html'],
                              '同題の正規配信本文と9月24日札幌商工会議所要望を確認。10月開催決定ではない。要望のケースとして扱う。'),
 '14c150015679a619e1884a8e': ('source_conflict',
                              ['https://www.shintoku-town.jp/oshirase/3171/', 'https://kachimai.jp/article/index.php?no=2026100900581'],
                              '旧施設閉院は町公式で確認。10月9日別報道は12月見通しで旧報道の11月と不一致。公式再開日、運営者、本文確認まで保留。'),
 '7902d0ab50a5bf3cec7189db': ('identity_unverified',['https://www.fnn.jp/articles/-/1130198','https://www.police.pref.hokkaido.lg.jp/map/map.html'], '10月9日既存公園事件をUHB正規配信原文で再確認したが、旧道新記事の本文は取得不可で当事者・場所を特定できない。北海道警察公式の10月9日原発表も未取得。誤統合を防止して保留。'),
 '1bec8c2c0ae8a8320214b627': ('excluded_no_actual_new_change',
                              ['https://www.train-times.net/article/jrhokkaido2027pre-1'],
                              '発行元本文全体は利用統計を材料に2027年または翌年の減便を独自予測している。減便の会社決定はない。実績統計・後日の正式発表は別途扱う。'),
 'd5658e2e0b1b78ed214f0980': ('identity_unverified',
                              ['https://www.stv.jp/news/stvnews/kiji/st8d49fc6b1703401c96154a3945fb9338.html'],
                              '同日明道香風園破産の別発行元報道あり、既存掲載案件も確認。旧TVh報道の本文・対象企業名を確認できず同一性を断定しない。'),
 '72ee180a789912badb7b443f': ('original_unavailable', [], '石狩の現場診断に対応する原記事・事故日時を確定できない。別の石狩バイク事故との混同を防止。'),
 'ee2a8aad3edb46f46e5fc978': ('official_original_unavailable',
                              ['https://anzen.jp47.net/p1/m57/2665325.html'],
                              '警察発表を転載した第三者アーカイブは所在確認したが、署の公式原文は未確認。転載のみに基づく掲載はしない。'),
 '066af60b8d9a305921abb12b': ('excluded_no_actual_new_change',
                              ['https://www.uhb.jp/news/single.html?id=62740'],
                              '発行元の全本文は政治家の発言に対する反応と説明要求。道路予算の具体的な行政決定・変更は未確定。追跡対象の制度変更としない。'),
 'a85dd5b47de48894d2457c36': ('excluded_no_actual_new_change',
                              ['https://go2senkyo.com/seijika/186595/posts/1531206','https://go2senkyo.com/seijika/186595/posts/1531061','https://sapporo.gijiroku.com/voices/'],
                              '旧記事と題名・公開日が一致する議員自身の10月10日原文全文と前日質問文を確認。一般的な市答弁と議員の要望のみで、制度創設・減免決定・具体的な検討日程なし。市議会記録の発言者指定検索も実施したが結果は令和6年5会議のみで、令和8年10月9日の公式記録未確認。個人の要望を追跡対象の政策決定とせず非掲載、将来の正式決定は別途評価。'),
 '68d6e5dfc53286bb8a89c28f': ('original_unavailable', [], '日経原本の全文未取得。長期滞在需要を扱う記事の掲載価値は本文なしで確定しない。'),
 '268e02569d0f966a769d6d9c': ('verified_rumor_and_later_reporting',
                              ['https://hre-net.com/real_estate/95216/', 'https://hre-net.com/real_estate/95680/', 'https://hre-net.com/real_estate/95943/'],
                              '旧記事原文は10月7日閉鎖と交渉段階を報じ、登記変更なし。後日取得・駐車場再利用の報道があるため別発表又は直接の確認を要する。売買価格と建設計画は断定しない。'),
 '7c2b9d5577a548b644422998': ('verified_official_prior_plan_publication_pending',
                              ['https://hotelbank.jp/investment/jr-hokkaido-station-hotels-806-rooms-kitami-sapporo-asahikawa-ownership-required-adr-2026/',
                               'https://www.jrhokkaido.co.jp/CM/Info/press/pdf/20260520_KO_nexthotel.pdf'],
                              '原記事の主要情報は5月20日のJR北海道の3ホテル出店計画と市場分析。公式全ページで概略を確認。10月の新たな出店決定ではなく、計画資料を別検証。'),
 '1a306ad2d8cdb0b91a5d759c': ('identity_unverified',
                              ['https://www.hokkaido-np.co.jp/article/1387120/','https://www.city.sapporo.jp/s048/155523.html','https://www.city.sapporo.jp/keizai/kanko/minpaku/documents/kensuu20261031.pdf'],
                              '道新原記事URLを特定したが本文取得はrobots等の制限により不能。札幌市の10月31日付届出資料には3307件とあるが旧記事10月9日と異なる時点であり、既存報道の3126件の旧記事と同一性を断定しない。投資物件化・災害対応懸念や因果関係は証明できない。'),
 '11aaf8d390b802116bae0a6d': ('verified_official_observation_publication_pending',
                              ['https://www.city.sapporo.jp/s075/50114.html', 'https://newsdig.tbs.co.jp/articles/hbc/3005304'],
                              '札幌市南区公式リストNo28で10月11日6:50無意根山登山口付近の目撃を確認。HBC原記事は見出しと日時のみ。体長等を断定せず、公式観測事実を別経路で掲載判断。'),
 'c1eb8577d6408b0beac26b75': ('verified_separate_events_publication_pending',
                              ['https://www.city.hakodate.hokkaido.jp/docs/2026113000094/',
                               'https://www.youtube.com/watch?v=Vtnt2iMcwCw',
                               'https://newsdig.tbs.co.jp/articles/hbc/3008295'],
                              '札幌市豊平区役所の電話障害と函館市ANSINメールの不正アクセスは別事件。HBC公式動画の公開説明で札幌側復旧、函館市公式全ページで停止・復旧・調査報告を確認。別2件の掲載・既存復旧更新を確認するまで閉じない。')}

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
    if MOMIJI_URL in found and SCHOOL_URL in found:
        target=next((eid for eid,e in by_id.items() if all(any(a.get('url')==u and a.get('verified_body_key')==found[u][0] for a in e.get('articles',[])) for u in (MOMIJI_URL,SCHOOL_URL))),None)
        if target:close(MOMIJI_KEYS,(SCHOOL_URL,MOMIJI_URL),target,('もみじ台東公園','6案を検討','今後もさらに対話','第7回検討会議','11月20日','市営住宅レイアウトの方向性'),'公式市長会見と市の第7回再編検討会議記録を確認。住民対話継続・案検討中で、工事決定ではない。旧報道本文同一性は断定しない。')
    if all(u in found for u in (SCHOOL_URL,*SAFARI_URLS)):
        target=next((eid for eid,e in by_id.items() if all(any(a.get('url')==u and a.get('verified_body_key')==found[u][0] for a in e.get('articles',[])) for u in SAFARI_URLS)),None)
        if target:close(SAFARI_KEYS,(SCHOOL_URL,*SAFARI_URLS),target,('サクセス観光側の請求が棄却','ノースサファリサッポロ','11月20日付けで履行催告','22棟の建築物が残存','動物の移送は重要'),'旧報道のノースサファリの施設撤去・動物移送と同じ案件を公式10月会見と11月・12月市長会見の全文で照合。旧Google等の本文同一性や220匹の現在数は断定しない。')
    if all(u in found for u in FINANCE_URLS):
        target=next((eid for eid,e in by_id.items() if all(any(a.get('url')==u and a.get('verified_body_key')==found[u][0] for a in e.get('articles',[])) for u in FINANCE_URLS)),None)
        if target:close(FINANCE_KEYS,FINANCE_URLS,target,('毎年の予算編成における収支不足を基金で補填し続けた場合','令和13年度には基金が枯渇する見込み','全体の数量はやはり一定程度抑えていく必要','令和9年度予算要求の概要(令和8年12月9日公表)'),'同じ札幌市財政運営の継続案件として、条件付きの基金枯渇推計、建設事業抑制方針と次年度予算要求の公表を市公式3資料で照合。財政破綻の断定や再開発単独原因は採用しない。')
    if BEAR_URL in found:
        target=next((eid for eid,e in by_id.items() if e.get('event_name')=='札幌市南区・無意根山登山口第2ゲート付近のヒグマ目撃（10月11日）' and any(a.get('url')==BEAR_URL and a.get('verified_body_key')==found[BEAR_URL][0] for a in e.get('articles',[]))),None)
        v=triage.get(BEAR_KEY,{})
        if target and v.get('group') and (_hash(v['group']),review_revision(v))==_REMAINING_REVIEW_REVISIONS.get(BEAR_KEY):
            close((BEAR_KEY,),(BEAR_URL,),target,(BEAR_PROOF,), '札幌市公式一覧の同一表行で10月11日06:50の無意根山登山口付近の目撃を確認し、公式資料に基づく案件として掲載済み。HBC原報道の体長や車との位置関係は採用しない。')
    for keys,eid,urls,note in _DIRECT_READ_DECISIONS:
        original_eid=eid
        if eid not in by_id:
            merged=next((e for e in events if e['event_id']==eid and e.get('merged_into') in by_id),None)
            if not merged or eid not in by_id[merged['merged_into']].get('legacy_merged_event_ids',[]):continue
            eid=merged['merged_into']
        for k in keys:
            if k not in records or records[k]['status']!='waiting' or k not in triage:continue
            v=triage[k]
            if v.get('status')!='manual_review' or group_key(v['group'])!=k or (_hash(v['group']),review_revision(v))!=_EXPECTED_REVISION.get(k):continue
            records[k].update(status='manual_direct_source_case_already_public',event_id=eid,
                direct_source_urls=urls,verified_body_keys=[],note=note,reviewed_at=now,
                scope='case-level corroboration; no copied original body, no new publication')
            if original_eid!=eid:records[k]['merged_from_event_id']=original_eid
    mergepath=Path(state)/MERGE_LEDGER
    mergeledger=json.loads(mergepath.read_text()).get('records',{}) if mergepath.exists() else {}
    for keep,other,eh1,eh2,keys,urls,note in _LEGACY_DUPLICATE_PLANS:
        m=mergeledger.get(other,{})
        if keep not in by_id or other not in by_id[keep].get('legacy_merged_event_ids',[]) or m.get('target_event_id')!=keep or m.get('original_target_digest')!=eh1 or m.get('original_source_digest')!=eh2:continue
        for k,r in records.items():
            if r.get('event_id')==other and r.get('status') in ('manual_direct_source_case_already_public','independent_official_evidence_case_linked'):
                r['merged_from_event_id']=other;r['event_id']=keep
        for k in keys:
            if k not in records or records[k]['status']!='waiting' or k not in triage:continue
            v=triage[k]
            if v.get('status')!='manual_review' or group_key(v['group'])!=k or (_hash(v['group']),review_revision(v))!=_EXPECTED_REVISION.get(k):continue
            records[k].update(status='manual_direct_source_case_already_public',event_id=keep,direct_source_urls=urls,verified_body_keys=[],note=note,reviewed_at=now,scope='manual case-level corroboration, no copied relay original, public duplicate consolidated')
    # Preserve all original records. Source investigation and publication are
    # distinct: confirmed no-new-fact articles may close; unresolved evidence
    # and positive facts awaiting safe publication remain waiting.
    for k,(outcome,urls,note) in _REMAINING_REVIEW_RESULTS.items():
        if k not in records or k not in triage:continue
        v=triage[k];r=records[k]
        if r.get('status')!='waiting' or v.get('status')!='manual_review' or group_key(v['group'])!=k or (_hash(v['group']),review_revision(v))!=_REMAINING_REVIEW_REVISIONS.get(k):continue
        if (r.get('source_review_outcome'),r.get('source_review_urls'),r.get('source_review_note'))!=(outcome,urls,note):
            if r.get('source_review_outcome'):
                r.setdefault('source_review_history',[]).append({f:deepcopy(r[f]) for f in ('source_review_outcome','source_review_urls','source_review_note','source_reviewed_at') if f in r})
            r.update(source_review_outcome=outcome,source_review_urls=urls,source_review_note=note,source_reviewed_at=now)
        if outcome=='excluded_no_actual_new_change':
            r.update(status='manual_direct_source_excluded',direct_source_urls=urls,verified_body_keys=[],note=note,reviewed_at=now,scope='manual full-source review; no new publication')
    atomic_save(p,ledger)
    counts=Counter(v['status'] for v in records.values())
    return {'total':len(records),'waiting':counts.get('waiting',0),'official_evidence_linked':counts.get('independent_official_evidence_case_linked',0),'source_verified':len(found),'manual_direct_source_existing_cases':counts.get('manual_direct_source_case_already_public',0),'manual_direct_source_excluded':counts.get('manual_direct_source_excluded',0),'investigated_waiting':sum(v.get('status')=='waiting' and bool(v.get('source_review_outcome')) for v in records.values())}
