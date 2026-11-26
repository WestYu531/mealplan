"""Launcher routing checks; these tests never start a server."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('start_web_script', ROOT / 'scripts/start_web.py')
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)


class LauncherTests(unittest.TestCase):
    def test_separate_interpreters_and_rollback_flag_without_environment_mutation(self):
        with tempfile.TemporaryDirectory(prefix='MealPlan source ') as directory:
            root = Path(directory)
            for folder in ['.venv', '.venv-langgraph']:
                executable = root / folder / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
                executable.parent.mkdir(parents=True);executable.touch()
            with patch.object(launcher, 'ROOT', root), patch.dict(os.environ, {'MEALPLAN_WORKFLOW': 'auto'}):
                for name, folder in [('langgraph', '.venv-langgraph'), ('legacy', '.venv')]:
                    command, environment = launcher.launch_command(name, 8502)
                    self.assertEqual(Path(command[0]).parent.parent, root / folder)
                    self.assertEqual(command[4], str(root / 'app.py'))
                    self.assertIn('8502', command)
                    self.assertEqual(environment['MEALPLAN_WORKFLOW'], name)
                    self.assertEqual(os.environ['MEALPLAN_WORKFLOW'], 'auto')

    def test_missing_interpreter_and_invalid_flags_fail_without_starting_anything(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(launcher, 'ROOT', Path('/nonexistent/mealplan-env')):
            with self.assertRaises(ValueError): launcher.launch_command('langgraph')
            for name, port in [('typo', 8501), ('legacy', 0), ('langgraph', 65536), ('legacy', True)]:
                with self.assertRaises(ValueError): launcher.launch_command(name, port)


if __name__ == '__main__': unittest.main()
