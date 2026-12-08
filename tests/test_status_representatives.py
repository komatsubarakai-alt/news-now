import copy
import unittest
from status_representatives import preview_representatives
from pending_triage import group_key

TITLE = '札幌市の事業計画について市は新しい方針案の公表と住民説明の日程を発表した'

def item(title, name, endpoint, id_):
    return {'url': 'https://example.test/' + id_, 'title': title,
            'published': '2026-12-07T05:00:00+00:00', 'description': '',
            'rss_source': {'name': name, 'url': endpoint}}

def pair():
    return [{'articles': [item(TITLE + '（北海道ニュースUHB） - Yahoo!ニュース',
                               'Yahoo!ニュース', 'https://news.yahoo.co.jp', 'alias')]},
            {'articles': [item(TITLE + ' - UHB 北海道文化放送',
                               'UHB 北海道文化放送', 'https://www.uhb.jp', 'original')]}]

class TestPreview(unittest.TestCase):
    def preview(self, groups, eligible=lambda group: True):
        return preview_representatives(groups, eligible)

    def test_positive_and_unchanged(self):
        groups = pair()
        before = copy.deepcopy(groups)
        match, = self.preview(groups)
        self.assertEqual(match[:2], (0, 1))
        self.assertNotEqual(match[2], match[3])
        self.assertEqual(groups, before)

    def test_missing_source_credit(self):
        g = pair()
        g[0]['articles'][0]['title'] = TITLE + ' - Yahoo!ニュース'
        self.assertEqual(self.preview(g), [])

    def test_new_fact_even_if_url_matches(self):
        g = pair()
        g[0]['articles'][0]['url'] = g[1]['articles'][0]['url']
        g[0]['articles'][0]['title'] = TITLE + 'の中止（北海道ニュースUHB） - Yahoo!ニュース'
        self.assertEqual(self.preview(g), [])

    def test_independent_evidence(self):
        g = pair()
        g[0]['articles'][0]['description'] = '独自に確認した新しい事実と追加発表です。' * 4
        self.assertEqual(self.preview(g), [])

    def test_other_time(self):
        g = pair()
        g[0]['articles'][0]['published'] = '2026-12-09T05:00:00+00:00'
        self.assertEqual(self.preview(g), [])

    def test_ambiguous_primary(self):
        g = pair()
        other = copy.deepcopy(g[1])
        other['articles'][0]['url'] += '-other'
        self.assertEqual(self.preview([*g, other]), [])

    def test_existing_hold(self):
        g = pair()
        self.assertEqual(self.preview(g, eligible=lambda group: group is not g[1]), [])

    def test_multiple_sources_not_reduced(self):
        g = pair()
        g[0]['articles'].append(copy.deepcopy(g[1]['articles'][0]))
        self.assertEqual(self.preview(g), [])


class TestReadback(unittest.TestCase):
    def setUp(self):
        from status_representatives import resolve_reprint
        self.resolve = resolve_reprint
        self.groups = pair()
        self.candidate, = preview_representatives(self.groups, lambda _g: True)
        self.receipt = {
            'group_key': group_key(self.groups[self.candidate[1]]), 'revision': self.candidate[3],
            'state': 'confirmed_classification', 'readback_verified': True,
            'current_generation': True,
        }

    def test_unknown_or_failed_original_keeps_reprint(self):
        for receipts in ([], [dict(self.receipt, state='failed')],
                         [dict(self.receipt, readback_verified=False)],
                         [dict(self.receipt, current_generation=False)],
                         [dict(self.receipt, revision='older')],
                         [self.receipt, self.receipt]):
            with self.subTest(receipts=receipts):
                self.assertEqual(self.resolve(self.candidate, self.groups, receipts), 'keep_pending')

    def test_confirmed_current_original_remains_read_only(self):
        before = copy.deepcopy(self.groups)
        self.assertEqual(self.resolve(self.candidate, self.groups, [self.receipt]),
                         'eligible_for_reuse')
        self.assertEqual(self.groups, before)

    def test_new_revision_remains_queued(self):
        self.groups[0]['articles'][0]['description'] = '別の進展'
        self.assertEqual(self.resolve(self.candidate, self.groups, [self.receipt]), 'keep_pending')

    def test_readback_identity_survives_queue_reorder(self):
        reordered = list(reversed(self.groups))
        candidate, = preview_representatives(reordered, lambda _g: True)
        self.assertEqual(self.resolve(candidate, reordered, [self.receipt]), 'eligible_for_reuse')
