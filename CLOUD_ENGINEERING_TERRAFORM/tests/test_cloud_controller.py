"""Offline tests only. No AWS calls, Terraform executable or Docker needed."""
import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cloud_deploy as c

class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)
        self.patches=[patch.object(c,'EVIDENCE',self.path),patch.object(c,'TF',self.path),patch.object(c,'STEP',0)]
        for p in self.patches: p.start(); self.addCleanup(p.stop)
    def fake_plan(self,actions):
        def run(*args,**kw):
            if args[0]=='plan': return 'Plan: 2 to add, 0 to change, 0 to destroy.',2
            if args[0]=='show': return json.dumps({'resource_changes':[{'address':'demo.resource','mode':'managed','change':{'actions':actions}}]}),0
            if args[0]=='apply': return 'Apply complete!',0
            raise AssertionError(args)
        return run
    def test_plan_only_never_applies(self):
        with patch.object(c,'tf',side_effect=self.fake_plan(['create'])) as tf,patch.object(c,'yn') as yn:
            c.plan_apply(plan_only=True)
            self.assertEqual([x.args[0] for x in tf.call_args_list],['plan','show']); yn.assert_not_called()
    def test_deletion_in_deploy_blocked(self):
        with patch.object(c,'tf',side_effect=self.fake_plan(['delete','create'])) as tf,patch.object(c,'yn') as yn:
            with self.assertRaises(c.Blocked): c.plan_apply()
            self.assertEqual([x.args[0] for x in tf.call_args_list],['plan','show']); yn.assert_not_called()
    def test_declined_apply_does_not_apply(self):
        with patch.object(c,'tf',side_effect=self.fake_plan(['create'])) as tf,patch.object(c,'yn',return_value=False):
            with self.assertRaises(c.Cancelled): c.plan_apply()
            self.assertEqual([x.args[0] for x in tf.call_args_list],['plan','show'])
    def test_saved_plan_applied_only_after_two_confirmations(self):
        with patch.object(c,'tf',side_effect=self.fake_plan(['create'])) as tf,patch.object(c,'yn',return_value=True),patch('builtins.input',return_value='APPLY'):
            c.plan_apply()
            self.assertEqual([x.args[0] for x in tf.call_args_list],['plan','show','apply'])
            self.assertEqual(tf.call_args_list[-1].args[-1],self.path/'deployment.tfplan')
    def test_destroy_requires_exact_confirmation(self):
        with patch.object(c,'tf',side_effect=self.fake_plan(['delete'])) as tf,patch.object(c,'yn',return_value=True),patch('builtins.input',return_value='APPLY'):
            with self.assertRaises(c.Blocked): c.plan_apply(destroy=True)
            self.assertEqual([x.args[0] for x in tf.call_args_list],['plan','show'])
    def test_tfvars_literal_reader(self):
        (self.path/'terraform.tfvars').write_text('# comment\naws_region = "ap-south-1"\ncount = 2\nflag = false\n')
        self.assertEqual(c.read_tfvars(),{'aws_region':'ap-south-1','count':2,'flag':False})
    def test_bad_tfvars_not_guessed(self):
        (self.path/'terraform.tfvars').write_text('value = var.other\n')
        with self.assertRaises(c.Blocked): c.read_tfvars()
    def test_runtime_secret_has_no_master_or_migrator_credentials(self):
        self.assertNotIn('master_password',c.RUNTIME_KEYS); self.assertNotIn('db_migrator',c.RUNTIME_KEYS); self.assertNotIn('demo_password',c.RUNTIME_KEYS)
        obj=c.secret_obj('probe',{'example':'private-value'})
        self.assertEqual(base64.b64decode(obj['data']['example']).decode(),'private-value')
        self.assertNotIn('stringData',obj)

if __name__=='__main__': unittest.main()
