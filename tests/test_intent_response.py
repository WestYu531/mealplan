import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.intent import decode_response, empty_intent, GeminiIntentParser, IntentResponseError,empty_quantity,wire_schema,INTENT_SCHEMA,validate_intent
from meal_agent.conversation import new_state


class IntentResponseTests(unittest.TestCase):
    def test_complete_plain_and_fenced_json(self):
        intent = empty_intent("plan")
        for text in [json.dumps(intent), "```json\n" + json.dumps(intent) + "\n```", "\ufeff" + json.dumps(intent)]:
            self.assertEqual(decode_response(text, "STOP"), intent)

    def test_broken_or_truncated_reply_is_safe_and_not_repaired(self):
        for text, reason in [("{\"days\":", "STOP"), ("{\"days\": None}", "STOP"),
                             (json.dumps(empty_intent()), "MAX_TOKENS"), ("", "SAFETY"),
                             ("[]", "STOP"), ("Here is JSON: {}", "STOP")]:
            with self.assertRaises(IntentResponseError) as captured:
                decode_response(text, reason)
            self.assertNotIn("line", str(captured.exception))
            self.assertNotIn("Expecting value", str(captured.exception))
            self.assertIn("已保留", str(captured.exception))

    def test_duplicate_fields_and_non_finite_numbers_are_rejected(self):
        text = json.dumps(empty_intent())
        duplicate = '{"intent":"plan",' + text[1:]
        for raw in [duplicate, text.replace('"max_minutes": null', '"max_minutes": NaN')]:
            with self.assertRaises(IntentResponseError):
                decode_response(raw, "STOP")

    def test_wire_schema_complexity_is_reduced_but_local_array_limits_remain(self):
        self.assertNotIn("maxItems",json.dumps(wire_schema(INTENT_SCHEMA)))
        parsed=empty_intent("plan")
        parsed["quantity"]={**empty_quantity(),"items":[
            {"ingredient":"鸡胸肉","operation":"set","quantity":"500","unit":"g","state":None,"basis_confirmed":False,"replaces":None}
            for _ in range(21)]}
        with self.assertRaises(ValueError):
            validate_intent(parsed)

    def test_sdk_failure_is_one_request_and_output_budget_is_explicit(self):
        try:
            from google import genai
        except ImportError:
            self.skipTest("Install requirements-chat.txt for SDK adapter tests")
        client = MagicMock()
        client.models.generate_content.return_value = SimpleNamespace(
            text='{\n"intent": "plan",\n"days":',
            candidates=[SimpleNamespace(finish_reason="MAX_TOKENS")], usage_metadata=None)
        with patch.dict(os.environ, {"GOOGLE_CLOUD_PROJECT": "offline-test-project"}), \
                patch.object(genai, "Client") as factory:
            factory.return_value.__enter__.return_value = client
            with self.assertRaises(IntentResponseError):
                GeminiIntentParser(ROOT).parse("安排三天", new_state())
            self.assertEqual(client.models.generate_content.call_count, 1)
            config = client.models.generate_content.call_args.kwargs["config"]
            self.assertEqual(config.max_output_tokens, 4096)


if __name__ == "__main__":
    unittest.main()
