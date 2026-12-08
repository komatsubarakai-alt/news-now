"""Build staged outputs only. Never pushes, changes publication or invokes RSS."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pending_triage import fingerprint, group_key
from queue_policy import valid_classification
from status_pilot_claim import SAMPLE_SHA

def read(root, name, default):
    path = root / name
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default

def write(root, name, value):
    (root / name).write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

@contextmanager
def in_root(root):
    previous = Path.cwd()
    os.chdir(root)
    try:
        yield
    finally:
        os.chdir(previous)

def cohort(root, sample):
    if hashlib.sha256(sample.read_bytes()).hexdigest() != SAMPLE_SHA:
        raise ValueError('unapproved_sample')
    listed = json.loads(sample.read_text(encoding='utf-8'))['selected']
    proposed = [fingerprint(i['group']) for i in listed]
    if len(proposed) != 100 or len(set(proposed)) != len(proposed):
        raise ValueError('unexpected_sample_size')
    waiting = read(root,'status_pending.json',[])
    triage = read(root,'status_triage.json',{'items':{}})['items']
    matching = []
    for g in waiting:
        key, gid = group_key(g), fingerprint(g)
        record = triage.get(key,{})
        if gid in proposed and record.get('source_fingerprint') == gid and record.get('status') == 'queued' and record.get('reason') == 'budget_deferred':
            matching.append(g)
    if not matching or len({fingerprint(g) for g in matching}) != len(matching):
        raise ValueError('invalid_waiting_cohort')
    return matching

class NoFallbackAI:
    def ask(self, _):
        raise RuntimeError('ordinary_AI_must_not_be_used')

def staged_candidate(source, sample, pilot):
    """Run against the selected, unchanged input and return separate candidates.

    Caller still needs the durable one-use claim and isolated budget setup.
    Do not save candidate output to production without a checked writer.
    """
    source = Path(source).resolve()
    selected = cohort(source,Path(sample).resolve())
    chosen = {fingerprint(g) for g in selected}
    old_status = read(source,'news_status.json',[])
    already_known = {fingerprint(g) for g in old_status}
    events = read(source,'events.json',[])
    track = read(source,'tracking_triage.json',{'items':{}})
    reviews = []
    files=('status_triage.json','tracking_pending.json','news_status.json','events.json',
           'data_corrections.json','ai_response_cache.json','merge_review.json')
    from event_tracker import merge_incoming
    with TemporaryDirectory(prefix='status-pilot-stage-') as d:
        stage=Path(d)
        for name in files:
            path = source/name
            if path.exists():
                (stage/name).write_bytes(path.read_bytes())
        write(stage,'status_pending.json',selected)
        write(stage,'news_groups_deduplicated.json',[])
        with in_root(stage), patch.dict(os.environ,{'NEWS_NOW_PILOT_REQUIRED':'1','STATUS_GROUP_LIMIT':'100'}):
            runpy.run_path(str(source/'news_status.py'), init_globals={'status_pilot':pilot}, run_name='__main__')
            statuses=read(stage,'news_status.json', [])
            generated=[g for g in statuses if fingerprint(g) in chosen - already_known]
            candidates=[g for g in generated if valid_classification(g)]
            if any(fingerprint(g) not in chosen for g in candidates):
                raise ValueError('unapproved_tracking_group')
            pending = merge_incoming(events,candidates,NoFallbackAI(),datetime.now(timezone.utc),
                                     reviews,track['items'],status_pilot=pilot)
            return {'selected':len(selected),'generated':len(generated),'tracking_candidates':len(candidates),
                    'tracking_pending':pending,'tracking_reviews':reviews,'events_candidate':events,
                    'tracking_records':track,'statuses_candidate':statuses,
                    'status_pending_sample':read(stage,'status_pending.json',[]),
                    'status_records':read(stage,'status_triage.json',{'items':{}})}
