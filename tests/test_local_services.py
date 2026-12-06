"""Durable local trial services must not hijack ports or create login items."""
import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
import local_services as services


class LocalServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);py=self.root/'.venv-langgraph/bin/python';py.parent.mkdir(parents=True);py.touch()
        self.root_patch=patch.object(services,'ROOT',self.root);self.root_patch.start();self.addCleanup(self.root_patch.stop)
        self.log_patch=patch.object(services,'LOGS',self.root/'data/processed/local-services');self.log_patch.start();self.addCleanup(self.log_patch.stop)

    def test_job_is_project_local_and_crash_restarts_without_login_installation(self):
        p=services.plist('web')
        self.assertEqual(p['ProgramArguments'][-2:],['--workflow','langgraph'])
        self.assertEqual(p['KeepAlive'],{'SuccessfulExit':False})
        self.assertEqual(p['WorkingDirectory'],str(self.root))
        self.assertTrue(p['StandardErrorPath'].startswith(str(services.LOGS)))
        self.assertNotIn('LaunchAgents',p['StandardErrorPath'])
        self.assertEqual(p['EnvironmentVariables'],{'PYTHONUNBUFFERED':'1'})

    def test_open_again_does_not_restart_healthy_owned_services(self):
        with patch.object(services,'service_status',return_value=dict(loaded=True,pid=123,healthy=True)),patch.object(services,'health',return_value=True),patch.object(services,'launch') as launch:
            services.start();launch.assert_not_called()

    def test_foreign_healthy_listener_is_left_untouched(self):
        with patch.object(services,'service_status',return_value=dict(loaded=False,pid=None,healthy=True)),patch.object(services,'launch') as launch:
            with self.assertRaisesRegex(RuntimeError,'outside this launcher'):services.start()
            launch.assert_not_called()

    def test_stop_removes_owned_web_then_model_jobs_instead_of_killing_ports(self):
        with patch.object(services,'service_status',return_value=dict(loaded=True,pid=1,healthy=True)),patch.object(services,'launch',return_value=Mock(returncode=0)) as launch:
            services.stop()
            self.assertEqual([c.args[0] for c in launch.call_args_list],['bootout','bootout'])
            self.assertTrue(launch.call_args_list[0].args[1].endswith(services.SERVICES['web']['label']))
            self.assertTrue(launch.call_args_list[1].args[1].endswith(services.SERVICES['model']['label']))

    def test_model_health_does_not_accept_unexpected_runtime_version(self):
        response=Mock(status=200);response.read.return_value=b'{"version":"wrong"}'
        opener=Mock();opener.open.return_value.__enter__=Mock(return_value=response);opener.open.return_value.__exit__=Mock(return_value=False)
        with patch.object(services,'build_opener',return_value=opener):self.assertFalse(services.health('model'))


if __name__=='__main__':unittest.main()
