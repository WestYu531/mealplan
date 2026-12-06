"""Real Streamlit panel with a deterministic provider; no GPU required."""
import copy
import json
import sys
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
import test_grounded_answers as fixtures
from meal_agent.grounded_answers import answer_question


class GroundedAnswerUITests(unittest.TestCase):
    setUp = fixtures.GroundedAnswerTests.setUp
    tearDown = fixtures.GroundedAnswerTests.tearDown

    def panel(self):
        script = ('import sys\nfrom pathlib import Path\n'
                  f'sys.path.insert(0,{str(self.root.parent)!r})\n'
                  'import streamlit as st\n'
                  'from meal_agent.grounded_answer_ui import render_grounded_answer\n'
                  f'request=st.session_state.get("request",{self.request!r})\n'
                  f'render_grounded_answer(Path({str(self.root)!r}), request=request, key_prefix="rag")\n')
        app=AppTest.from_string(script, default_timeout=30).run()
        self.assertEqual(len(app.exception),0)
        return app

    def test_panel_citations_download_and_failure_preserve_previous(self):
        from unittest.mock import Mock
        client=Mock()
        def pick(messages,schema):
            row=json.loads(messages[1]['content'])['passages'][0]
            return dict(status='answered',passage_ids=[row['passage_id']]),{}
        client.chat.side_effect=pick
        result=answer_question(self.root,'How to cook?',request=self.request,client=client)
        app=self.panel()
        app.text_input(key='rag_question').set_value('How to cook?')
        with patch('meal_agent.grounded_answer_ui.answer_question',return_value=result) as model:
            next(b for b in app.button if b.label=='Answer with evidence').click().run()
            model.assert_called_once()
        self.assertEqual(len(app.exception),0)
        self.assertTrue(any('#evidence-' in m.value for m in app.markdown))
        self.assertTrue(any(t.value==result['claims'][0]['text'] for t in app.text))
        self.assertTrue(app.get('download_button'))
        before=copy.deepcopy(app.session_state['rag_answer'])
        with patch('meal_agent.grounded_answer_ui.answer_question',side_effect=ValueError('malformed output')):
            next(b for b in app.button if b.label=='Answer with evidence').click().run()
        self.assertEqual(app.session_state['rag_answer'],before)
        self.assertTrue(any('retained' in w.value for w in app.warning))
        app.session_state['request']={**self.request,'query':'changed'}
        app.run()
        self.assertTrue(any('changed' in i.value for i in app.info))
        self.assertFalse(any(t.value==result['claims'][0]['text'] for t in app.text))

