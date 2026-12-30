"""Local validation of the guarded, read-only final-check workflow and source."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools'))
import check_v046_prepublication as pre
import preflight_v046_promotion as gate
import verify_v046_candidate_dispatch as candidate


def identity(root):
    return {"commit":gate.old.git(root,'rev-parse','HEAD'),"tree":gate.old.git(root,'rev-parse','HEAD^{tree}'),
            "android_tree":gate.old.git(root,'rev-parse','HEAD:android-native')}


def env(source):
    ref='refs/heads/'+gate.FINAL_BRANCH
    selection={'source':source,'final_ci':{path:[i,1] for i,path in enumerate(sorted(gate.FINAL_CI),60)}}
    return dict(V046_FINAL_SELECTION=json.dumps(selection), GITHUB_REPOSITORY=gate.old.REPO,
                GITHUB_REPOSITORY_ID=str(candidate.OFFICIAL_REPO_ID),GITHUB_EVENT_NAME='workflow_dispatch',
                GITHUB_REF=ref,GITHUB_REF_NAME=gate.FINAL_BRANCH,GITHUB_REF_TYPE='branch',GITHUB_SHA=source['commit'],
                GITHUB_WORKFLOW_SHA=source['commit'],GITHUB_WORKFLOW_REF=f'{gate.old.REPO}/{pre.WORKFLOW}@{ref}',
                GITHUB_SERVER_URL='https://github.com',GITHUB_API_URL='https://api.github.com',
                GITHUB_RUN_ATTEMPT='1',GITHUB_RUN_ID='99')


class Guards(unittest.TestCase):
    def test_final_context_cannot_be_candidate_or_tag(self):
        source=dict(gate.CANDIDATE,commit='d'*40)
        good=env(source)
        sel,rid=pre.context(good)
        self.assertEqual(rid,99)
        self.assertEqual(sel['candidate_ci'],pre.CANDIDATE_SELECTION)
        for key,value in [('GITHUB_REF','refs/heads/'+candidate.BRANCH),('GITHUB_REF','refs/tags/v0.46.0'),
                          ('GITHUB_EVENT_NAME','push'),('GITHUB_WORKFLOW_SHA','e'*40),
                          ('GITHUB_RUN_ATTEMPT','2'),('GITHUB_RUN_ID','52695250305'),
                          ('GITHUB_REPOSITORY_ID','1'),('GITHUB_REF_NAME',candidate.BRANCH),
                          ('GITHUB_WORKFLOW_REF','wrong'),('V046_FINAL_SELECTION','{}')]:
            with self.subTest(key=key,value=value),patch.object(pre.live,'api') as api:
                with self.assertRaises(ValueError):pre.context(dict(good,**{key:value}))
                api.assert_not_called()
        with self.assertRaises(ValueError):candidate.exact_dispatch_context(good)

    def test_live_health_before_after_and_download_verifier(self):
        seed={'synthetic':True}
        with patch.object(pre.public_apk,'_read',side_effect=[{'build':gate.TAG},{'build':gate.TAG}]),\
             patch.object(pre.public_apk,'verify_public_distribution') as verify:
            pre.live_public(seed);verify.assert_called_once_with(gate.TAG,seed)
        for first,last in (({},{}),({'build':'v0.45.1'},{}),({'build':gate.TAG},{'build':'v0.45.1'})):
            with self.subTest(first=first,last=last),patch.object(pre.public_apk,'_read',side_effect=[first,last]),\
                 patch.object(pre.public_apk,'verify_public_distribution') as verify:
                with self.assertRaises(ValueError):pre.live_public(seed)
                if first.get('build') != gate.TAG:verify.assert_not_called()
        with patch.object(pre.public_apk,'_read',return_value={'build':gate.TAG}),\
             patch.object(pre.public_apk,'verify_public_distribution',side_effect=ValueError('bad download')):
            with self.assertRaises(ValueError):pre.live_public(seed)

    @staticmethod
    def checkout_reviewed_final(root):
        # A development descendant must not be substituted for the historical
        # website publication identity. The exact 0.46 final source remains a
        # real immutable checkout in the ancestry, not a mocked source tree.
        final = {"commit": "1dbc79cb74a9f661f0071feebf0d47b56712d736",
                 "tree": "316713299d7b9e935014a02a21f9fde6678f3176",
                 "android_tree": "ed208c01c0a321683d4bae99c9b081376d3b3854"}
        gate.old.git(ROOT, "merge-base", "--is-ancestor", final['commit'], 'HEAD')
        subprocess.run(['git','clone','--quiet','--shared','--no-checkout',str(ROOT),str(root)],check=True)
        subprocess.run(['git','-C',str(root),'checkout','--quiet','--detach',final['commit']],check=True)
        if identity(root) != final:
            raise AssertionError('historical final source identity differs')
        return final

    def test_actual_integrated_source_and_exact_candidate_remain_separate(self):
        # Run the existing strict checks on the actual published historical
        # source. New development commits are not publication candidates.
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'final'
            source=self.checkout_reviewed_final(root)
            pin,seed=gate.check_final_source(root,source,integrated=True)
            self.assertEqual(pin,pre.EXACT_PIN)
            gate.require_manifest_pin(pin,seed)
            pre.public_apk.verify_signature(seed)
            with self.assertRaises(ValueError):gate.check_final_source(root,source)
            with self.assertRaises(ValueError):gate.draft.check_materials(root,source)
        current=identity(ROOT)
        if current!=source:
            with self.assertRaises(ValueError):gate.check_final_source(ROOT,current,integrated=True)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'candidate'
            subprocess.run(['git','clone','--quiet','--shared','--no-checkout',str(ROOT),str(root)],check=True)
            subprocess.run(['git','-C',str(root),'checkout','--quiet','--detach',gate.CANDIDATE['commit']],check=True)
            self.assertEqual(gate.draft.check_materials(root,identity(root)),gate.CANDIDATE)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'final'
            self.checkout_reviewed_final(root)
            subprocess.run(['git','-C',str(root),'config','user.name','Synthetic Fixture'],check=True)
            subprocess.run(['git','-C',str(root),'config','user.email','fixture@example.invalid'],check=True)
            (root/'unreviewed.txt').write_text('synthetic')
            subprocess.run(['git','-C',str(root),'add','unreviewed.txt'],check=True)
            subprocess.run(['git','-C',str(root),'commit','--quiet','-m','synthetic unreviewed path'],check=True)
            with self.assertRaisesRegex(ValueError,'beyond required metadata-only'):
                gate.check_final_source(root,identity(root),integrated=True)

    def test_workflow_inventory_cannot_weaken_the_existing_ban(self):
        inventory = "backend/tests/test_v0350_lock_comment_stripping_scope.py"
        for old, new in (
            (b'"gitleaks.yml",', b''),
            (b'_TOKEN_HITS_EXPECTED = ()', b'_TOKEN_HITS_EXPECTED = ("v046-prepublication.yml",)'),
        ):
            with self.subTest(old=old), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)/'final'
                self.checkout_reviewed_final(root)
                subprocess.run(['git','-C',str(root),'config','user.name','Synthetic Fixture'],check=True)
                subprocess.run(['git','-C',str(root),'config','user.email','fixture@example.invalid'],check=True)
                path=root/inventory
                contents=path.read_bytes()
                # Remove just the existing name, leaving all other coverage
                # assertions intact; alternatively change the expected token hits.
                self.assertEqual(contents.count(old),1)
                path.write_bytes(contents.replace(old,new))
                subprocess.run(['git','-C',str(root),'add',inventory],check=True)
                subprocess.run(['git','-C',str(root),'commit','--quiet','-m','synthetic inventory drift'],check=True)
                with self.assertRaisesRegex(ValueError,'workflow ban inventory differs'):
                    gate.check_final_source(root,identity(root),integrated=True)

    def test_workflow_is_read_only_and_legacy_exact(self):
        import yaml
        workflow=yaml.safe_load((ROOT/pre.WORKFLOW).read_text())
        self.assertEqual(workflow['permissions'],{'contents':'read','actions':'read'})
        self.assertEqual(set(workflow.get('on',workflow.get(True))),{'workflow_dispatch'})
        job=workflow['jobs']['official_materials_and_live']
        self.assertIn('refs/heads/'+gate.FINAL_BRANCH,job['if'])
        self.assertEqual(len(job['steps']),2)
        self.assertEqual(job['steps'][0]['with']['persist-credentials'],False)
        self.assertEqual(job['steps'][1]['run'],'python3 tools/check_v046_prepublication.py')
        original=yaml.safe_load(gate.old.git_bytes(ROOT,'show',gate.CANDIDATE['commit']+':'+gate.old.WORKFLOW))
        changed=yaml.safe_load((ROOT/gate.old.WORKFLOW).read_text())
        self.assertEqual(changed['jobs']['scope']['if'],original['jobs']['scope']['if']+" && github.ref != 'refs/heads/"+gate.FINAL_BRANCH+"'")
        changed['jobs']['scope']['if']=original['jobs']['scope']['if']
        self.assertEqual(original,changed)
        self.assertIn('exit 1',changed['jobs']['code86_tag_closed']['steps'][0]['run'])
