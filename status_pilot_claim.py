"""Create and verify the single-use production receipt before paid calls.

CLI is intentionally not wired into the deployed workflow by this module.
There are no API credentials or news data in the receipt.
"""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid

REF = 'refs/heads/ops/status-pilot-once-20261208'
REPO = 'komatsubarakai-alt/news-now'
REMOTES = {f'https://github.com/{REPO}', f'https://github.com/{REPO}.git'}
SAMPLE_SHA = '2809c6a4a99b9f2a2e4f680b0a750bc31b0d081f47ebb389205abb8ca4bea07e'
OID = re.compile('[a-f0-9]{40}')
DIGEST = re.compile('[a-f0-9]{64}')

class ClaimStop(RuntimeError):
    pass

def run_git(root, *args):
    try:
        return subprocess.run(['git', *args], cwd=root, check=False, text=True,
                              capture_output=True, timeout=15,
                              env={k:v for k,v in os.environ.items() if k!='OPENAI_API_KEY'})
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ClaimStop('git_unavailable') from exc

def _one_line(root, *args):
    p = run_git(root, *args)
    if p.returncode != 0 or len(p.stdout.splitlines()) != 1:
        raise ClaimStop('cannot_verify_repository')
    return p.stdout.strip()

def claim_once(root, run, attempt, head, digest, *, allowed_remotes=REMOTES):
    if not isinstance(run, str) or not re.fullmatch(r'[1-9][0-9]*', run) or attempt != '1':
        raise ClaimStop('non_initial_attempt')
    if not OID.fullmatch(head) or not DIGEST.fullmatch(digest):
        raise ClaimStop('invalid_binding')
    if _one_line(root, 'remote', 'get-url', 'origin') not in allowed_remotes or \
       _one_line(root, 'remote', 'get-url', '--push', 'origin') not in allowed_remotes:
        raise ClaimStop('unexpected_remote')
    if _one_line(root, 'rev-parse', 'HEAD') != head:
        raise ClaimStop('wrong_checkout')

    result = run_git(root, 'ls-remote', '--exit-code', 'origin', REF)
    if result.returncode != 2 or result.stdout:
        raise ClaimStop('already_claimed_or_unknown')
    tree = _one_line(root, 'rev-parse', 'HEAD^{tree}')
    message = f'News Now paid pilot receipt: run={run}; manifest={digest}; nonce={uuid.uuid4().hex}'
    receipt = _one_line(root, '-c', 'user.name=News Now Pilot', '-c',
                        'user.email=pilot@users.noreply.github.com',
                        'commit-tree', tree, '-p', head, '-m', message)
    if not OID.fullmatch(receipt):
        raise ClaimStop('invalid_receipt')
    # The empty expected value is a creation-only precondition, not permission
    # to overwrite. Different invocations never generate the same receipt.
    result = run_git(root, 'push', '--porcelain', f'--force-with-lease={REF}:',
                     'origin', f'{receipt}:{REF}')
    if result.returncode != 0:
        raise ClaimStop('claim_not_acknowledged')
    result = run_git(root, 'ls-remote', '--exit-code', 'origin', REF)
    if result.returncode != 0 or result.stdout.strip() != f'{receipt}\t{REF}':
        raise ClaimStop('claim_not_read_back')
    return receipt

def main():
    if len(sys.argv) != 2 or os.environ.get('GITHUB_REPOSITORY') != REPO or \
       os.environ.get('GITHUB_EVENT_NAME') != 'workflow_dispatch' or \
       os.environ.get('GITHUB_REF') != 'refs/heads/main':
        raise ClaimStop('not_the_approved_run_context')
    digest = hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest()
    if digest != SAMPLE_SHA:
        raise ClaimStop('unexpected_sample')
    print(claim_once(Path.cwd(), os.environ.get('GITHUB_RUN_ID', ''),
          os.environ.get('GITHUB_RUN_ATTEMPT'), os.environ.get('GITHUB_SHA', ''), digest))

if __name__ == '__main__':
    main()
