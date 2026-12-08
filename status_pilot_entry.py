"""Manual production-repository measurement. Reports totals; never publishes data."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from pending_triage import fingerprint
from status_pilot_candidate import staged_candidate, cohort
from status_pilot_claim import ClaimStop, REPO, SAMPLE_SHA, claim_once
from status_pilot_guard import PilotBudget, PilotStop

BASE = 'ac3e1a937638a293b8adb1c033325ef5c5000620'
PENDING_BLOB = '89f4911a0218ecaece66eee3344c3d9687f9732c'
TRIAGE_BLOB = '6ad860872ea20af2cf5dc0107ce3831b2f3bed2b'

def frozen_manifest(pending_raw, triage_raw):
    def blob_id(raw):
        return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\x00' + raw).hexdigest()
    if blob_id(pending_raw)!=PENDING_BLOB or blob_id(triage_raw)!=TRIAGE_BLOB:
        raise ValueError('original_input_mismatch')
    import datetime
    states = json.loads(triage_raw)['items']
    at = max(v['last_seen_at'] for v in states.values())
    waiting = [(k,v) for k,v in states.items() if v['last_seen_at']==at and v['reason']=='budget_deferred']
    def sources(g):
        return tuple(sorted((a.get('url',''),a.get('title',''),a.get('description',''),a.get('published','')) for a in g['articles']))
    pending = {sources(g) for g in json.loads(pending_raw)}
    manifest = {'status':'input_only_not_run','base':BASE,'pending_blob':PENDING_BLOB,
                'triage_blob':TRIAGE_BLOB,'observed_at':at,'max_usd_micros':3000000,'selected':[]}
    dt = datetime.datetime.fromisoformat
    for label, recent in (('recent', True),('older', False)):
        subset = []
        seen = set()
        for k,v in sorted(waiting,key=lambda item:hashlib.sha256(('pilot/2026-12-08/v1:'+item[0]).encode()).hexdigest()):
            age=(dt(at)-dt(v['first_seen_at'])).total_seconds()/3600
            if (age<48)!=recent:
                continue
            source = sources(v['group'])
            if source not in pending:
                raise ValueError('inconsistent_frozen_queue')
            if source in seen:
                continue
            seen.add(source)
            subset.append({'stratum':label,'sample_id':hashlib.sha256(k.encode()).hexdigest(),
                           'wait_hours':round(age,2),'group':v['group']})
            if len(subset)==50:
                break
        if len(subset)!=50:
            raise ValueError('incomplete_frozen_sample')
        manifest['selected'].extend(subset)
    raw=(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode()
    if hashlib.sha256(raw).hexdigest()!=SAMPLE_SHA:
        raise ValueError('unapproved_sample')
    return raw

def git_input(root, name):
    safe_env={k:v for k,v in os.environ.items() if k!='OPENAI_API_KEY'}
    return subprocess.check_output(['git','show',f'{BASE}:{name}'],cwd=root,env=safe_env,timeout=15)

def main():
    start=time.monotonic()
    env=os.environ
    if (env.get('GITHUB_REPOSITORY')!=REPO or env.get('GITHUB_REF')!='refs/heads/main'
        or env.get('GITHUB_EVENT_NAME')!='workflow_dispatch' or env.get('PILOT_CONFIRM')!='true'
        or env.get('GITHUB_ACTOR')!='komatsubarakai-alt'
        or env.get('GITHUB_RUN_ATTEMPT')!='1' or not env.get('OPENAI_API_KEY')):
        raise SystemExit('trial_not_started: context, confirmation, or credential unavailable')
    root=Path.cwd()
    guard=None
    try:
        normal_ledger=json.loads((root/'ai_budget.json').read_text(encoding='utf-8'))
        if not isinstance(normal_ledger,dict) or normal_ledger.get('billing_blocked'):
            raise ValueError('regular_ai_billing_stop_active')
        with tempfile.TemporaryDirectory(prefix='news-now-pilot-') as d:
            sample=Path(d)/'sample.json'
            sample.write_bytes(frozen_manifest(git_input(root,'status_pending.json'),git_input(root,'status_triage.json')))
            chosen=cohort(root,sample)
            if len(chosen)!=100:
                raise ValueError('current_cohort_changed')
            claim_once(root,env['GITHUB_RUN_ID'],env['GITHUB_RUN_ATTEMPT'],env['GITHUB_SHA'],SAMPLE_SHA)
            guard=PilotBudget.initialize(Path(d)/'paid.db',env['GITHUB_RUN_ID'],env['GITHUB_RUN_ATTEMPT'],
                                         [fingerprint(g) for g in chosen])
            try:
                with open(os.devnull,'w') as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                    output=staged_candidate(root,sample,guard)
                print(json.dumps({
                    'selected':output['selected'],'generated':output['generated'],
                    'tracking_candidates':output['tracking_candidates'],
                    'tracking_pending':len(output['tracking_pending']),
                    'tracking_reviews':len(output['tracking_reviews']),
                    'published':0,'seconds':round(time.monotonic()-start,1),**guard.summary()
                },sort_keys=True))
            except Exception:
                print(json.dumps({'result':'stopped_after_claim','published':0,**guard.summary()},sort_keys=True))
                raise SystemExit(1) from None
    except (ClaimStop,PilotStop,ValueError,subprocess.SubprocessError,KeyError,OSError):
        raise SystemExit('trial_stopped: check approved input, run claim, or accounting') from None

if __name__=='__main__':
    main()
