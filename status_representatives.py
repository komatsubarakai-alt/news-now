"""Read-only preview of credited reprints at the generation boundary."""
from collections import defaultdict
from pending_triage import fingerprint, group_key
from source_filter import direct, duplicate_reason, headline, publisher, stamp, yahoo
from tracking_v1 import safe_url

def preview_representatives(groups, eligible):
    """Never change groups, queue state, or publication. Exclude ambiguous originals."""
    originals = defaultdict(list)
    articles = {}
    for i, group in enumerate(groups):
        sources = group.get('articles')
        if not isinstance(sources, list) or len(sources) != 1:
            continue
        article = sources[0]
        if not isinstance(article, dict) or not safe_url(article.get('url')):
            continue
        if any(not isinstance(article.get(k, ''), str) for k in ('title', 'description', 'published')):
            continue
        text, hint = headline(article)
        if not text or not stamp(article):
            continue
        articles[i] = article, text, hint
        if direct(article):
            originals[text, publisher(article)].append((i, article))

    result = []
    for i, (article, text, hint) in articles.items():
        if not yahoo(article) or not hint:
            continue
        matches = [j for j, original in originals.get((text, hint), ())
                   if duplicate_reason(article, original) == 'credited_reprint_original_available']
        if len(matches) != 1:
            continue
        j = matches[0]
        if eligible(groups[i]) and eligible(groups[j]):
            result.append((i, j, fingerprint(groups[i]), fingerprint(groups[j])))
    return result


def resolve_reprint(candidate, groups, persisted_receipts):
    """Keep both groups by default. Only a matching durable receipt permits omission.

    The writer must obtain durable receipts by a separate readback; an in-memory
    success or a response from an incomplete/failed run is never a receipt.
    This function cannot modify or remove any source record or publish anything.
    """
    i, j, reprint_revision, original_revision = candidate
    if fingerprint(groups[i]) != reprint_revision or fingerprint(groups[j]) != original_revision:
        return 'keep_pending'
    matching = [
        receipt for receipt in persisted_receipts
        if receipt.get('group_key') == group_key(groups[j]) and receipt.get('revision') == original_revision
        and receipt.get('state') == 'confirmed_classification'
        and receipt.get('readback_verified') is True
        and receipt.get('current_generation') is True
    ]
    return 'eligible_for_reuse' if len(matching) == 1 else 'keep_pending'
