import concurrent.futures
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from status_pilot_claim import ClaimStop, REF, claim_once, run_git

class TestReceipt(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        root = Path(t.name)
        self.remote = str(root / 'remote.git')
        self.a, self.b = root / 'a', root / 'b'
        self.git(root,'init','--bare','-q', self.remote)
        self.git(root,'init','-q','-b','main',str(self.a))
        (self.a/'public.json').write_text('{"untouched":true}')
        self.git(self.a,'add','public.json')
        self.git(self.a,'-c','user.name=t','-c','user.email=t@example.test','commit','-qm','base')
        self.git(self.a,'remote','add','origin',self.remote)
        self.git(self.a,'push','-q','origin','main')
        self.git(root,'clone','-q','-b','main',self.remote,str(self.b))
        self.head=self.git(self.a,'rev-parse','HEAD').strip()

    def git(self, root, *args):
        return subprocess.check_output(['git',*args],cwd=root,text=True)

    def claim(self, repo, run, attempt='1'):
        return claim_once(repo, run, attempt, self.head, 'a'*64, allowed_remotes={self.remote})

    def test_separate_checkout_cannot_repeat_paid_run(self):
        receipt = self.claim(self.a,'123')
        with self.assertRaises(ClaimStop):
            self.claim(self.b,'124')
        self.assertEqual(self.git(self.a,'ls-remote','origin',REF).strip(),receipt+'\t'+REF)
        self.assertEqual(self.git(self.a,'ls-remote','origin','refs/heads/main').split()[0],self.head)
        self.assertEqual(self.git(self.a,'rev-parse',receipt+'^{tree}'),
                         self.git(self.a,'rev-parse',self.head+'^{tree}'))

    def test_actual_race_has_exactly_one_winner(self):
        def attempt(path, run):
            try: return self.claim(path,run)
            except ClaimStop: return None
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            a, b = [ex.submit(attempt,p,n) for p,n in [(self.a,'123'),(self.b,'124')]]
            self.assertEqual(sum(r.result() is not None for r in (a,b)),1)

    def test_missing_readback_has_no_success_and_prevents_restart(self):
        fetched=0
        def missing(root,*args):
            nonlocal fetched
            if args[0]=='ls-remote':
                fetched+=1
                if fetched==2:
                    return subprocess.CompletedProcess(args,128,'','disconnected')
            return run_git(root,*args)
        with patch('status_pilot_claim.run_git',side_effect=missing):
            with self.assertRaisesRegex(ClaimStop,'claim_not_read_back'):
                self.claim(self.a,'123')
        with self.assertRaises(ClaimStop):
            self.claim(self.b,'124')

    def test_attempt_two_is_denied_without_claim(self):
        with self.assertRaisesRegex(ClaimStop,'non_initial_attempt'):
            self.claim(self.a,'123','2')
        self.assertEqual(self.git(self.a,'ls-remote','origin',REF),'')
