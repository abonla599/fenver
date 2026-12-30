"""Read-only controller tests: synthetic API responses and no real credentials."""
from copy import deepcopy
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_v046_promotion_preflight import ci, pin, manifest, signing, gate
import check_v046_official_materials as live


class ReadTests(unittest.TestCase):
    def test_no_network_on_wrong_route(self):
        for route in ('releases','actions/artifacts/1/zip','git/refs','https://example.invalid','actions/runs/0'):
            with self.subTest(route=route), patch.object(live.subprocess,'Popen') as process:
                with self.assertRaises(ValueError): live.api(route)
                process.assert_not_called()

    def test_fresh_attempt_and_drift(self):
        record=ci(gate.CANDIDATE, {next(iter(gate.CANDIDATE_CI))})[0]
        row=record['run']; jobs=record['jobs']; rid=row['id']; root=f'actions/runs/{rid}'
        with patch.object(live,'api',side_effect=[row,jobs,row]) as api:
            self.assertEqual(live.observe_run(rid,1),record)
            self.assertEqual([call.args[0] for call in api.call_args_list],[root,root+'/attempts/1/jobs?per_page=100',root])
        with patch.object(live,'api',return_value=dict(row,run_attempt=2)):
            with self.assertRaises(ValueError):live.observe_run(rid,1)
        with patch.object(live,'api',side_effect=[row,jobs,dict(row,status='in_progress')]):
            with self.assertRaises(ValueError):live.observe_run(rid,1)

    def test_ref_tag_closed(self):
        source=dict(gate.CANDIDATE,commit='d'*40)
        branch={'ref':'refs/heads/'+gate.lane.BRANCH,'object':{'sha':gate.CANDIDATE['commit'],'type':'commit'}}
        final={'ref':'refs/heads/'+gate.FINAL_BRANCH,'object':{'sha':source['commit'],'type':'commit'}}
        with patch.object(live,'api',side_effect=[branch,final,[]]):live.current_ref(source)
        with patch.object(live,'api',side_effect=[branch,final,[{'ref':'refs/tags/'+gate.TAG}]]):
            with self.assertRaises(ValueError):live.current_ref(source)
        with patch.object(live,'api',return_value=dict(branch,object={'sha':'0'*40,'type':'commit'})):
            with self.assertRaises(ValueError):live.current_ref(source)

    def test_existing_draft_refused(self):
        with patch.object(live,'api',return_value=[{'tag_name':'v0.45.1'}]):live.no_existing_release()
        with patch.object(live,'api',return_value=[{'tag_name':gate.TAG,'draft':True}]):
            with self.assertRaises(ValueError):live.no_existing_release()
        with patch.object(live,'api',return_value=[{}]):
            with self.assertRaises(ValueError):live.no_existing_release()

    def test_read_only_check_rejects_changed_observations(self):
        source=dict(gate.CANDIDATE,commit='d'*40)
        c=ci(gate.CANDIDATE,gate.CANDIDATE_CI); f=ci(source,gate.FINAL_CI,start=50)
        p=pin(); v,s,a=signing(p)
        initial=(c,f,v,s,a)
        selection={'source':source,'candidate_ci':{r['run']['path']:[r['run']['id'],1] for r in c},
                   'final_ci':{r['run']['path']:[r['run']['id'],1] for r in f},'verify_run':100}
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); archive=root/'prior.zip'; archive.write_bytes(b'SYNTHETIC-ARCHIVE')
            p.update(archive_size=archive.stat().st_size,archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest())
            a.update(size_in_bytes=p['archive_size'],digest='sha256:'+p['archive_sha256'])
            changed=deepcopy(initial);changed[4]['expired']=True
            with patch.object(gate,'check_final_source',return_value=(p,manifest(p))),\
                 patch.object(live,'current_ref') as refs,patch.object(live,'no_existing_release'),patch.object(gate,'verify_archive') as prior,\
                 patch.object(live,'observation',side_effect=[initial,changed]),\
                 patch.object(live,'download_bounded') as download,patch.object(gate,'check_materials') as materials,\
                 patch.object(gate.old,'verify_checkout'):
                with self.assertRaises(ValueError):live.check(root,selection,archive)
                prior.assert_called_once();materials.assert_called_once();refs.assert_called_once()
                args=download.call_args.args[0];self.assertIn('GET',args);self.assertNotIn('POST',args)
            with patch.object(gate,'check_final_source',return_value=(p,manifest(p))),\
                 patch.object(live,'current_ref') as refs,patch.object(live,'no_existing_release'),patch.object(gate,'verify_archive') as prior,\
                 patch.object(live,'observation',side_effect=[initial,initial]),\
                 patch.object(live,'download_bounded'),patch.object(gate,'check_materials'),\
                 patch.object(gate.old,'verify_checkout'):
                live.check(root,selection,archive)
                self.assertEqual(refs.call_count,2)
            archive.write_bytes(b'changed')
            with patch.object(gate,'check_final_source',return_value=(p,manifest(p))),patch.object(live,'current_ref') as refs:
                with self.assertRaises(ValueError):live.check(root,selection,archive)
                refs.assert_not_called()
            with patch.object(gate,'check_final_source') as source_check:
                with self.assertRaises(ValueError):live.check(root,dict(selection,publish=True),archive)
                source_check.assert_not_called()

if __name__=='__main__': unittest.main()
