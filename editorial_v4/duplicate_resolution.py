"""Conservative non-publishing duplicate reconciliation across an entire intake.
Raw AI decisions are immutable. A candidate edge is not evidence of equivalence.
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from xml.etree import ElementTree as ET

from source_first import time_of

XML = '{http://xml.kishou.go.jp/jmaxml1/}'
HEAD = '{http://xml.kishou.go.jp/jmaxml1/informationBasis1/}'


def _hash(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(',', ':')).encode()).hexdigest()


def _xml_tuple(node):
    # Keep all report content, namespaces, attributes and ordering. Insignificant
    # indentation and namespace prefix spelling are the only normalizations.
    children = []
    for item in node:
        # Only Control.DateTime is a transmission timestamp, not a report date.
        if node.tag == XML + 'Control' and item.tag == XML + 'DateTime':
            continue
        children.append(_xml_tuple(item))
    return (node.tag, sorted(node.attrib.items()), (node.text or '').strip(),
            (node.tail or '').strip(), children)


def identity(row, full):
    """Called only after exact body/edition verification. Never use RSS summaries."""
    if row.get('body_kind') == 'official_xml':
        try:
            root = ET.fromstring(full)
            c, h = root.find(XML + 'Control'), root.find(HEAD + 'Head')
            if (root.tag != XML + 'Report' or c is None or h is None
                or c.findtext(XML + 'Status') != '通常'
                or not c.findtext(XML + 'PublishingOffice')
                or not c.findtext(XML + 'Title')
                or not h.findtext(HEAD + 'Title')
                or not h.findtext(HEAD + 'InfoType')
                or not time_of(h.findtext(HEAD + 'ReportDateTime'))):
                return None
            return 'jma:' + _hash(_xml_tuple(root))
        except (ET.ParseError, TypeError, ValueError):
            return None
    if row.get('body_kind') != 'publisher_article_body':
        return None
    date = time_of(row.get('date'))
    body = ' '.join(full.split()) if isinstance(full, str) else ''
    # A short identical warning/boilerplate is not a full-report identity.
    # Preserve all factual words, numbers, punctuation and the publication day.
    if not date or len(body) < 80:
        return None
    return 'article:' + _hash([date.date().isoformat(), body])


def _answer(r):
    return r.get('answer', {}) if r.get('state') == 'valid' else {}


def _eligible(a):
    return (a.get('route') in ('new_candidate', 'continuation_candidate', 'related_candidate')
            and a.get('source') == 'sufficient') or (
            a.get('route') == 'out_of_scope' and a.get('source') == 'not_needed')


def _signature(a):
    return a.get('route'), a.get('category'), a.get('case_id', '')


def _rank(records, i):
    r = records[i]
    a = _answer(r)
    return (0 if _eligible(a) else 1 if a.get('source') == 'sufficient'
            else 2 if a else 3, -len(r['input'].get('body', '')),
            r['input'].get('date', ''), i)


def reconcile(records):
    """Resolve proven exact groups globally; hold uncertain AI peer edges for review.

    Every original input, URL, answer and validation state is retained. An
    exact group has one representative, even if all AI answers point at each
    other. Never invent new_candidate from a duplicate-only cycle.
    """
    groups = defaultdict(list)
    for i, r in records.items():
        k = r.get('dedup_key')
        groups[k if k else ('single', i)].append(i)
    reps = {}
    verified = 0
    for members in groups.values():
        rep = min(members, key=lambda i: _rank(records, i))
        viable = [_answer(records[i]) for i in members if _eligible(_answer(records[i]))]
        signatures = {_signature(a) for a in viable}
        a = _answer(records[rep])
        route = a.get('route', 'unresolved') if len(members) == 1 else (
            viable[0]['route'] if len(signatures) == 1 else 'unresolved')
        if route == 'duplicate_candidate':
            route = 'unresolved'  # an AI peer proposal alone cannot suppress a row
        if len(members) > 1:
            verified += 1
        for i in members:
            reps[i] = rep
            records[i]['duplicate_resolution'] = {
                'role': 'representative' if i == rep else 'confirmed_duplicate',
                'representative_id': rep, 'group_members': sorted(members),
                'effective_route': route if i == rep else 'duplicate_candidate',
                'basis': 'verified_body_identity' if len(members) > 1 else 'single_input',
                'review_required': i == rep and route == 'unresolved',
                'may_publish': False,
            }
            if i == rep and len(signatures) == 1:
                records[i]['duplicate_resolution']['classification'] = {
                    'route': viable[0]['route'], 'category': viable[0]['category'],
                    'case_id': viable[0].get('case_id', ''),
                }

    # Across non-identical reports, the old model saw other batches' headlines
    # only. Preserve such edges for comparison, never treat a cycle or chain as
    # verified equality. A connected component here is a REVIEW queue only.
    adj = defaultdict(set)
    for i, r in records.items():
        a = _answer(r)
        peer = a.get('peer_id')
        if a.get('route') != 'duplicate_candidate' or peer not in records:
            continue
        x, y = reps[i], reps[peer]
        if x != y:
            adj[x].add(y)
            adj[y].add(x)
    seen = set()
    reviews = 0
    for i in sorted(adj):
        if i in seen:
            continue
        todo, component = [i], set()
        while todo:
            j = todo.pop()
            if j in component:
                continue
            component.add(j)
            todo.extend(adj[j] - component)
        seen.update(component)
        # If there is exactly one independently classified representative,
        # do not throw it away merely because another report named it as a
        # possible duplicate. The claimants still cannot publish separately.
        classified = [j for j in component if records[j]['duplicate_resolution']['effective_route']
                      in ('new_candidate', 'continuation_candidate', 'related_candidate', 'out_of_scope')]
        anchor = classified[0] if len(classified) == 1 else min(component, key=lambda j: _rank(records, j))
        reviews += 1
        for j in component:
            d = records[j]['duplicate_resolution']
            d.update(review_group_id=anchor, review_role='review_representative' if j == anchor else 'review_peer',
                     review_members=sorted(component), review_required=True)
            # Hold claimants and ambiguous competing representatives;
            # retain a sole independent candidate (still may_publish=False).
            if len(classified) != 1 or j != anchor:
                d['effective_route'] = 'unresolved'
    effective = Counter(r['duplicate_resolution']['effective_route'] for r in records.values())
    return {'verified_duplicate_groups': verified,
            'confirmed_duplicate_rows': sum(r['duplicate_resolution']['role'] == 'confirmed_duplicate' for r in records.values()),
            'review_groups': reviews, 'effective_routes': dict(effective),
            'effective_total': sum(effective.values())}
