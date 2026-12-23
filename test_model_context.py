"""Offline coverage for the provider-dependent request preflight."""
import os
import runpy
import unittest
from unittest.mock import Mock, patch


class ModelContextTests(unittest.TestCase):
    def test_request_budget(self):
        messages = [{"role": "user", "content": "a" * 1_800_000}]  # ~600k tokens
        cases = [
            ({"MODEL_NAME": "MiniMax-M4"}, 1_000_000),
            ({}, 524_288),  # M3 remains the MiniMax default
            ({"MODEL_NAME": "MiniMax-M4", "LLM_BASE_URL": "https://example.org/v1"}, 524_288),
            ({"LLM_PROVIDER": "custom", "MODEL_NAME": "MiniMax-M4"}, 131_072),
        ]
        for overrides, limit in cases:
            with self.subTest(overrides=overrides):
                sdk = Mock()
                env = {"LLM_PROVIDER": "minimax", **overrides}
                modules = {"dotenv": Mock(), "openai": sdk}
                with patch.dict(os.environ, env, clear=True), patch.dict("sys.modules", modules):
                    config = runpy.run_module("agent")
                    agent = config["CodebaseAnalysisAgent"](api_key="offline")
                self.assertEqual(config["MODEL_CONTEXT_LIMIT"], limit)
                self.assertEqual(config["MAX_PROMPT_TOKENS"], limit - config["PROMPT_OVERHEAD_TOKENS"])
                create = sdk.OpenAI.return_value.chat.completions.create
                if limit == 1_000_000:
                    create.return_value.choices = [Mock(message=Mock(content="ok"))]
                    self.assertEqual(agent._call_llm(messages), "ok")
                    create.assert_called_once_with(model="MiniMax-M4", messages=messages, temperature=1.0)
                else:
                    with self.assertRaisesRegex(RuntimeError, "Payload too large"):
                        agent._call_llm(messages)
                    create.assert_not_called()
