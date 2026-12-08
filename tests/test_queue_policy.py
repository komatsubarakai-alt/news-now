import copy
import io
import json
import os
import runpy
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from queue_policy import obvious_out_of_scope, triage_articles, prioritize_groups, retain_group, pause_reason, article_fingerprint
from pending_triage import group_key, fingerprint
from queue_monitor import build_health
from test_tracking import NOW

def article(title="地域の発表", url="https://example.test/a", published="2026-10-07T10:00:00+00:00"):
    return {"title": title, "url": url, "published": published}
from test_merge_safety import group


class QueuePolicyTests(unittest.TestCase):
    def test_clear_sports_and_food_are_free_triage(self):
        self.assertEqual(obvious_out_of_scope(article('コンサドーレ きょうアウェー磐田戦')), 'sports_result_or_fixture')
        self.assertEqual(obvious_out_of_scope(article('高校野球 秋季全道２回戦 適時三塁打')), 'sports_result_or_fixture')
        self.assertEqual(obvious_out_of_scope(article('札幌スイーツ 新メニュー')), 'entertainment_or_food_announcement')

    def test_safety_and_policy_veto_sports_filter(self):
        for headline in ['ファイターズ選手を逮捕', '音楽フェスで火災', 'サッカーチーム破産',
                         'スポーツ施設の条例改正', 'グルメ店で食中毒 死亡', 'ライブ会場の建設計画',
                         'ファイターズ球場で事故', 'コンサート会場の閉鎖']:
            self.assertIsNone(obvious_out_of_scope(article(headline)), headline)

    def test_ambiguous_news_is_not_removed(self):
        for title in ['札幌で重要な動き', 'スポーツ企業の発表', '高校生の地域活動', '地域イベントに関する調査']:
            self.assertIsNone(obvious_out_of_scope(article(title)))

    def test_archive_preserves_sources_and_updated_sports_reopens(self):
        a = article('高校野球 ２回戦勝利', 'https://example.test/new')
        state = {}
        self.assertEqual(triage_articles([a], [], [], state, NOW), [])
        self.assertEqual(state[a['url']]['article'], a)
        changed = copy.deepcopy(a); changed['title'] = '高校野球の選手を逮捕'
        self.assertEqual(triage_articles([changed], [], [], state, NOW), [changed])
        self.assertEqual(state[a['url']]['source_history'][0]['article'], a)

    def test_saved_or_classified_unchanged_source_does_not_use_upstream_ai(self):
        a = article('容疑者を起訴', 'https://example.test/new')
        state = {}
        self.assertEqual(triage_articles([a], [{'articles': [a]}], [], state, NOW), [])
        self.assertEqual(state[a['url']]['status'], 'already_saved')
        status = group(a); status['category'] = '事件・事故'
        self.assertEqual(triage_articles([a], [], [status], state, NOW), [])
        self.assertEqual(state[a['url']]['status'], 'classified_waiting')
        changed = copy.deepcopy(a); changed['description'] = '新たな根拠'
        self.assertEqual(triage_articles([changed], [], [status], state, NOW), [changed])

    def test_priority_has_fairness_slot_for_oldest(self):
        ordinary = group(article('地域の発表', 'https://example.test/old'))
        urgent = [group(article('容疑者を起訴', 'https://example.test/' + str(i))) for i in range(5)]
        state = {group_key(ordinary): {'first_seen_at': (NOW - timedelta(hours=12)).isoformat()}}
        ordered = prioritize_groups([ordinary] + urgent, state, NOW)
        self.assertEqual(ordered[0], urgent[0])
        self.assertEqual(ordered[3], ordinary)
        self.assertCountEqual([group_key(g) for g in ordered], [group_key(g) for g in [ordinary] + urgent])

    def test_priority_wait_computed_once_per_input_position_with_stable_fairness(self):
        ordinary = group(article('地域の発表', 'https://example.test/old'))
        urgent = [group(article('容疑者を起訴', 'https://example.test/' + str(i))) for i in range(5)]
        groups = [ordinary] + urgent + [urgent[0]]
        def waits(entry, a):
            return [NOW - timedelta(hours=12)] if a is ordinary['articles'][0] else [NOW]
        with patch('queue_policy.revision_wait_times', side_effect=waits) as calls:
            ordered = prioritize_groups(groups, {}, NOW)
        self.assertEqual(calls.call_count, len(groups))
        self.assertEqual([call.args[1] for call in calls.call_args_list], [g['articles'][0] for g in groups])
        expected = urgent[:3] + [ordinary] + urgent[3:] + [urgent[0]]
        self.assertEqual([id(g) for g in ordered], [id(g) for g in expected])

    def test_priority_same_key_positions_keep_distinct_revision_waits(self):
        recent = group(article('地域の発表', 'https://example.test/same'))
        old = copy.deepcopy(recent)
        old['articles'][0]['description'] = 'previous revision'
        self.assertEqual(group_key(recent), group_key(old))
        with patch('queue_policy.revision_wait_times', side_effect=[[NOW], [NOW - timedelta(hours=60)]]) as calls:
            ordered = prioritize_groups([recent, old], {}, NOW)
        self.assertEqual(calls.call_count, 2)
        self.assertIs(ordered[0], old)
        self.assertIs(ordered[1], recent)

    def test_new_sources_rank_above_same_evidence_retry(self):
        old = group(article('地域の発表', 'https://example.test/old'))
        new = group(article('地域の発表', 'https://example.test/new'))
        state = {group_key(old): {'status': 'needs_evidence', 'source_fingerprint': fingerprint(old)}}
        self.assertEqual(prioritize_groups([old, new], state, NOW), [new, old])

    def test_repeated_format_failures_pause_but_api_failures_do_not(self):
        g = group(article())
        state = {}
        for _ in range(4):
            retain_group(state, g, 'retry_api', 'HTTPError', NOW)
        self.assertEqual(state[group_key(g)]['decision_attempts'], 0)
        for _ in range(3):
            retain_group(state, g, 'retry_format', 'JSONDecodeError', NOW, decision=True)
        self.assertEqual(pause_reason(g, state), 'manual_review')
        changed = copy.deepcopy(g); changed['articles'][0]['description'] = 'new'
        self.assertIsNone(pause_reason(changed, state))
        retain_group(state, changed, 'retry_format', 'JSONDecodeError', NOW, decision=True)
        self.assertEqual(state[group_key(g)]['decision_attempts'], 1)
        self.assertEqual(state[group_key(g)]['source_history'][0]['group'], g)


class QueueIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.before = os.getcwd(); self.tmp = tempfile.TemporaryDirectory(); os.chdir(self.tmp.name)
        self.root = Path(__file__).resolve().parents[1]
    def tearDown(self):
        os.chdir(self.before); self.tmp.cleanup()
    def put(self, path, value):
        Path(path).write_text(json.dumps(value))

    def test_status_pauses_invalid_output_after_three_without_losing_sources(self):
        g = group(article('容疑者を起訴', 'https://example.test/new'))
        self.put('news_groups_deduplicated.json', [g])
        with patch('ai_cost_control.response', side_effect=ValueError('invalid result')) as calls:
            for _ in range(4):
                runpy.run_path(str(self.root / 'news_status.py'), run_name='__main__')
            self.assertEqual(calls.call_count, 3)
        state = json.loads(Path('status_triage.json').read_text())['items'][group_key(g)]
        self.assertEqual(state['status'], 'manual_review')
        self.assertEqual(state['group'], g)
        self.assertEqual(json.loads(Path('status_pending.json').read_text()), [])

    def test_old_saved_status_pending_does_not_call_ai_or_count_as_waiting(self):
        a = article('容疑者を起訴')
        g = group(a)
        self.put('events.json', [{'articles': [a]}])
        self.put('status_pending.json', [g])
        self.put('news_groups_deduplicated.json', [])
        self.assertEqual(build_health(NOW)['waiting_article_count'], 0)
        with patch('ai_cost_control.response', side_effect=AssertionError('already saved')) as calls:
            runpy.run_path(str(self.root / 'news_status.py'), run_name='__main__')
            calls.assert_not_called()
        self.assertEqual(json.loads(Path('status_pending.json').read_text()), [])

    def test_monitor_runs_while_ai_paused_and_deduplicates_stages(self):
        a = article('容疑者を起訴', 'https://example.test/new')
        g = group(a)
        state = {a['url']: {'article': a, 'status': 'queued', 'first_seen_at': (NOW - timedelta(hours=60)).isoformat()}}
        self.put('news_inbox.json', [a]); self.put('collection_triage.json', {'items': state})
        self.put('status_pending.json', [g]); self.put('tracking_pending.json', [g])
        self.put('ai_budget.json', {'billing_blocked': {'code': 'insufficient_quota'}})
        with patch('urllib.request.urlopen', side_effect=AssertionError('monitor must be free')):
            health = build_health(NOW)
        self.assertEqual(health['waiting_article_count'], 1)
        self.assertEqual(health['oldest_wait_hours'], 60)
        self.assertEqual(health['ai_pause_reason'], 'insufficient_quota')
        self.assertIn('oldest_wait_at_least_48_hours', health['alerts'])
        self.assertEqual(health['stages']['tracking']['group_count'], 1)

    def test_monitor_separates_archived_and_manual_review(self):
        sport = article('高校野球 ２回戦', 'https://example.test/sport')
        paused = group(article('地域発表', 'https://example.test/paused'))
        self.put('news_inbox.json', [sport]); self.put('collection_triage.json', {'items': {sport['url']: {'status': 'out_of_scope'}}})
        self.put('status_pending.json', [paused])
        state = {group_key(paused): {'status': 'manual_review', 'source_fingerprint': fingerprint(paused)}}
        self.put('status_triage.json', {'items': state})
        health = build_health(NOW)
        self.assertEqual(health['waiting_article_count'], 0)
        self.assertEqual(health['manual_review_counts']['status_generation'], 1)

    def test_monitor_detects_consecutive_growth(self):
        for i in range(4):
            self.put('news_inbox.json', [article(url='https://example.test/' + str(j)) for j in range(i+1)])
            health = build_health(NOW + timedelta(hours=i))
        self.assertIn('waiting_increased_three_observations', health['alerts'])


class RevisionClockTests(unittest.TestCase):
    def test_exact_revision_legacy_and_missing_times(self):
        from queue_policy import revision_wait_times
        from pending_triage import observe
        a = article(); g = group(a); state = {}; old = NOW-timedelta(hours=60)
        observe(state, g, 'needs_evidence', 'uncertain', old, decision=True)
        observe(state, g, 'needs_evidence', 'uncertain', NOW)
        self.assertEqual(state[group_key(g)]['first_seen_at'], old.isoformat())
        changed = copy.deepcopy(g); changed['articles'][0]['description'] = 'new evidence'
        observe(state, changed, 'needs_evidence', 'uncertain', NOW, decision=True)
        item = state[group_key(g)]
        self.assertEqual(item['first_seen_at'], NOW.isoformat())
        self.assertEqual(item['source_history'][0]['first_seen_at'], old.isoformat())
        self.assertEqual(item['decision_attempts'], 1)
        self.assertEqual(revision_wait_times(item, changed['articles'][0]), [NOW])
        self.assertEqual(revision_wait_times({'article':a,'first_seen_at':old.isoformat()},changed['articles'][0]), [])
        self.assertEqual(revision_wait_times({'first_seen_at':old.isoformat()},a), [old])
        self.assertEqual(revision_wait_times({'article':a},a), [])
        del item['first_seen_at']
        newer = copy.deepcopy(changed); newer['articles'][0]['description'] = 'newest'
        observe(state, newer, 'needs_evidence', 'uncertain', NOW)
        self.assertNotIn('first_seen_at', item['source_history'][-1])

    def test_partial_group_keeps_unchanged_article_age(self):
        from pending_triage import observe
        from queue_policy import revision_wait_times
        a=article(url='https://example.test/a'); b=article(url='https://example.test/b')
        g=group(a);g['articles'].append(b);state={};old=NOW-timedelta(hours=60)
        observe(state,g,'needs_evidence','uncertain',old)
        changed=copy.deepcopy(g);changed['articles'][1]['description']='updated'
        observe(state,changed,'needs_evidence','uncertain',NOW)
        self.assertEqual(min(revision_wait_times(state[group_key(g)],a)),old)
        self.assertEqual(revision_wait_times(state[group_key(g)],changed['articles'][1]),[NOW])

    def test_cross_stage_revision_age_dedup_and_fairness(self):
        from pending_triage import observe
        a=article(url='https://example.test/revised'); new=dict(a,description='new')
        g=group(new); oldg=group(article(url='https://example.test/old')); state={}
        observe(state,group(a),'needs_evidence','uncertain',NOW-timedelta(hours=60))
        observe(state,g,'needs_evidence','uncertain',NOW)
        observe(state,oldg,'needs_evidence','uncertain',NOW-timedelta(hours=60))
        self.assertEqual(prioritize_groups([g,oldg],state,NOW)[0],oldg)
        before=os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                put=lambda n,v:Path(n).write_text(json.dumps(v))
                put('tracking_triage.json',{'items':state})
                put('tracking_pending.json',[g])
                put('collection_triage.json',{'items':{a['url']:{'article':a,'source_fingerprint':article_fingerprint(a),'first_seen_at':(NOW-timedelta(hours=60)).isoformat(),'status':'downstream_waiting'}}})
                h=build_health(NOW);self.assertEqual(h['oldest_wait_hours'],0)
                put('status_pending.json',[g]);put('status_triage.json',{'items':{group_key(g):{'group':g,'source_fingerprint':fingerprint(g),'first_seen_at':NOW.isoformat()}}})
                h=build_health(NOW);self.assertEqual(h['waiting_article_count'],1)
                put('tracking_pending.json',[g,oldg])
                h=build_health(NOW);self.assertEqual(h['waiting_article_count'],2)
                self.assertEqual(h['oldest_wait_hours'],60)
                self.assertIn('oldest_wait_at_least_48_hours',h['alerts'])
            finally:os.chdir(before)

    def test_updated_group_history_preserves_old_clock(self):
        from queue_policy import revision_wait_times
        a=article();g=group(a);state={};old=NOW-timedelta(hours=60)
        retain_group(state,g,'queued','waiting',old)
        revised=group(dict(a,description='changed'))
        retain_group(state,revised,'queued','waiting',NOW)
        self.assertEqual(state[group_key(g)]['source_history'][0]['first_seen_at'],old.isoformat())
        self.assertEqual(revision_wait_times(state[group_key(g)],a),[old])

    def test_rejection_keeps_public_progress_and_budget(self):
        from event_tracker import merge_incoming
        from publication_safety import public_events
        from test_tracking import event,FakeAI
        e=event();before=copy.deepcopy(e);published=public_events([e]);state={}
        g=group(article(url='https://example.test/rejected'))
        with patch('event_tracker.load_corrections',return_value={}):
            merge_incoming([e],[g],FakeAI({'confidence':'low'}),NOW-timedelta(hours=60),triage=state)
            revised=copy.deepcopy(g);revised['articles'][0]['description']='unproved'
            pending=merge_incoming([e],[revised],FakeAI({'confidence':'low'}),NOW,triage=state)
        self.assertEqual(pending,[revised]);self.assertEqual(e,before)
        self.assertEqual(public_events([e]),published)
        self.assertEqual(e['progress_count'],before['progress_count'])
