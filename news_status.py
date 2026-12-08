import json
import hashlib
import os
import urllib.request
from pathlib import Path
from merge_safety import review, save_reviews
from tracking_v1 import atomic_save
from ai_cost_control import response, json_answer, BudgetExceeded
from failed_response import (already_rejected, cached_answer, note_repeat,
                             rejection_signature, remember_rejection, source_revision, safe_signature)
from queue_policy import (read, prioritize_groups, retain_group, pause_reason,
                          already_saved_group, tracking_classification_index, pending_reference)
from pending_triage import group_key
from pending_triage import fingerprint as source_fingerprint
from datetime import datetime, timezone


with open("news_groups_deduplicated.json", "r", encoding="utf-8") as f:
    groups = json.load(f)


# Retry saved groups first, but prefer this run's version for identical URL sets.
previous = json.loads(Path('status_pending.json').read_text(encoding='utf-8')) if Path('status_pending.json').exists() else []
by_urls = {}
for group in previous + groups:
    key = tuple(sorted(a.get('url', '') for a in group.get('articles', [])))
    if key:
        by_urls[key] = group
stage_state = read('status_triage.json', {'items': {}})
now = datetime.now(timezone.utc)
merged_input = list(by_urls.values())
if os.environ.get('NEWS_NOW_REPRESENTATIVE_PREVIEW') == '1':
    from publication_safety import excluded, load_corrections
    from status_representatives import preview_representatives
    registry = load_corrections()

    def eligible(group):
        prior = stage_state['items'].get(group_key(group), {})
        return (prior.get('status') in (None, 'queued')
                and prior.get('reason') in (None, 'budget_deferred')
                and not prior.get('rejected_responses')
                and not pause_reason(group, stage_state['items'])
                and not any(excluded(a, registry) for a in group['articles']))

    preview = preview_representatives(merged_input, eligible)
    print(f'代表記事プレビュー: {len(preview)}組（入力・公開とも変更しない）')
groups = prioritize_groups(merged_input, stage_state['items'], now)
pending, deferred, reviews = [], [], []
def fingerprint(group):
    value = {'event_name': group.get('event_name'), 'articles': group.get('articles', [])}
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

saved_events = read('events.json', [])
statuses = json.loads(Path('news_status.json').read_text(encoding='utf-8')) if Path('news_status.json').exists() else []
known_statuses = {fingerprint(status) for status in statuses}
tracking_waiting = tracking_classification_index(read('tracking_pending.json', []))
attempted = 0
VALID_CATEGORIES = {
    "事件・事故",
    "災害",
    "政策・制度",
    "企業・組織",
    "地域・インフラ",
    "対象外"
}


def normalize_category(category):
    category = category.strip()

    if category in VALID_CATEGORIES:
        return category

    if "インフラ" in category or "都市" in category or "再開発" in category:
        return "地域・インフラ"

    if "政策" in category or "制度" in category or "行政" in category:
        return "政策・制度"

    if "企業" in category or "組織" in category:
        return "企業・組織"

    if "災害" in category:
        return "災害"

    if "事件" in category or "事故" in category:
        return "事件・事故"

    return "対象外"


for index, group in enumerate(groups):

    if fingerprint(group) in known_statuses or already_saved_group(group, saved_events):
        continue
    destination = tracking_waiting.get((group.get('event_name'), source_fingerprint(group)))
    if destination is not None:
        retain_group(stage_state['items'], group, 'tracking_waiting',
                     'unchanged_tracking_source', now,
                     downstream_waiting=[pending_reference(destination, 'tracking')])
        continue
    reason = pause_reason(group, stage_state['items'])
    if reason:
        retain_group(stage_state['items'], group, reason, reason, now)
        continue
    prior = stage_state['items'].get(group_key(group), {})
    if attempted >= int(os.environ.get('STATUS_GROUP_LIMIT', '16')) and not prior.get('rejected_responses'):
        retain_group(stage_state['items'], group, 'queued', 'budget_deferred', now)
        deferred.append(group)
        continue

    event_name = group.get("event_name", "名称未設定")
    articles = group.get("articles", [])

    article_text = ""

    for article in articles:
        article_text += (
            f"タイトル: {article.get('title', '')}\n"
            f"公開日時: {article.get('published', '')}\n\n"
        )

    prompt = f"""
あなたは「ニュースの現在地」というニュース追跡サービスの編集者です。

以下は同じ事件・出来事について報じたニュース記事です。
記事タイトルと公開日時から確認できる範囲だけを使って、
この出来事の現在の状況を整理してください。

出来事名:
{event_name}

関連記事:
{article_text}

推測で事実を補わないでください。
分からないことは断定しないでください。

以下のJSONだけを返してください。

カテゴリーは必ず次の6つのうち1つだけを選んでください。

・事件・事故
  犯罪、逮捕、捜査、裁判、交通事故、火災など

・災害
  地震、津波、大雨、洪水、土砂災害、大雪など

・政策・制度
  法律、条例、行政制度、予算、支援策、規制など
  政治家個人ではなく、政策や制度そのものを対象にする

・企業・組織
  企業や団体の重要な動き、不祥事、経営、事業など

・地域・インフラ
  再開発、交通、道路、鉄道、公共施設、都市計画など

・対象外
  芸能、スポーツ、イベント、グルメなど、
  基本的に継続追跡する必要がないニュース

追跡価値は次の3段階で判定してください。

high = 今後重要な続報が出る可能性が高い
medium = 続報が出る可能性がある
low = 単発ニュースで終わる可能性が高い

「次に注目」は、記事から合理的に予想できる
具体的な次の動きがある場合だけ書いてください。
無理に予想せず、分からない場合は
「現時点で明確な次の動きは確認できません」
としてください。

{{
  "category": "事件・事故 / 災害 / 政策・制度 / 企業・組織 / 地域・インフラ / 対象外",
  "tracking_value": "high / medium / low",
  "current_stage": "現在の段階を短い言葉で",
  "summary": "現在までに分かっていることを簡潔に",
  "latest": "最新の動き",
  "next_watch": "今後注目すべきこと"
}}
"""

    conditions = {'group': group, 'source_revision': source_revision(prior, source_fingerprint(group))}
    signature = None
    ai_status = None
    claimed = False
    try:
        if prior.get('rejected_responses'):
            signature = rejection_signature(cached_answer(prompt), 'status', conditions)
            if already_rejected(prior, signature):
                record = retain_group(stage_state['items'], group, prior['status'], prior['reason'], now)
                note_repeat(record, now)
                pending.append(group)
                print('現在地生成を据え置き: 同じ不成立キャッシュ・記事・検証条件')
                continue
        if attempted >= int(os.environ.get('STATUS_GROUP_LIMIT', '16')):
            retain_group(stage_state['items'], group, 'queued', 'budget_deferred', now)
            deferred.append(group)
            continue
        attempted += 1
        claimed = True
        pilot = globals().get('status_pilot')
        if pilot is not None:
            ai_status = json_answer(response(prompt, pilot=pilot, group_id=source_fingerprint(group)))
        else:
            ai_status = json_answer(response(prompt))
        if ai_status.get('category') not in VALID_CATEGORIES or ai_status.get('tracking_value') not in {'high', 'medium', 'low'}:
            raise ValueError('invalid_category_or_tracking_value')

        urls = {a.get('url') for a in articles}
        statuses = [s for s in statuses if {a.get('url') for a in s.get('articles', [])} != urls]
        retain_group(stage_state['items'], group, 'classified', 'valid_ai_status', now)
        statuses.append({
            "event_name": event_name,
            "article_count": len(articles),
"source_article_count": group.get(
    "source_article_count",
    len(articles)
),
"category":
    normalize_category(
        ai_status.get("category", "対象外")
    ),
            "tracking_value":
                ai_status.get("tracking_value", "low"),
            "current_stage":
                ai_status.get("current_stage", ""),
            "summary":
                ai_status.get("summary", ""),
            "latest":
                ai_status.get("latest", ""),
            "next_watch":
                ai_status.get("next_watch", ""),
            "articles": articles
        })

    except Exception as e:
        if not claimed:
            if attempted >= int(os.environ.get('STATUS_GROUP_LIMIT', '16')):
                retain_group(stage_state['items'], group, 'queued', 'budget_deferred', now)
                deferred.append(group)
                continue
            attempted += 1
        decision = isinstance(e, (ValueError, TypeError, KeyError))
        signature = (safe_signature(cached_answer, prompt, 'status', conditions, ai_status)
                     if decision and ai_status is not None else None)
        repeated = already_rejected(prior, signature)
        status = 'queued' if isinstance(e, BudgetExceeded) else 'retry_format' if isinstance(e, (ValueError, TypeError, KeyError)) else 'retry_api'
        record = retain_group(stage_state['items'], group, status, str(e) if isinstance(e, BudgetExceeded) else type(e).__name__, now,
                              decision=decision and not repeated)
        if decision:
            remember_rejection(record, signature, str(e), now)
        if record['status'] != 'manual_review':
            pending.append(group)
        reviews.append(review('status_generation', type(e).__name__, {'group': group}))

        print(
            f"現在地生成エラー: {event_name}: {e}"
        )


with open(
    "news_status.json",
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        statuses,
        f,
        ensure_ascii=False,
        indent=2
    )


atomic_save('status_pending.json', deferred + pending)
atomic_save('status_triage.json', stage_state)
save_reviews(reviews)

print(
    f"{len(statuses)}件のニュースの現在地を作りました"
)
