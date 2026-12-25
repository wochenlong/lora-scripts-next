import unittest
from unittest.mock import patch

from mikazuki.app.train_submit import get_sample_prompts
from mikazuki.tasks import Task, TaskStatus, hub


class PreviewSubmitTests(unittest.TestCase):
    def prompt(self, kind="sdxl-lora", **overrides):
        config = dict(train_data_dir=".", positive_prompts="portrait", enable_preview=True, **overrides)
        return get_sample_prompts(config, kind)[1]

    def test_sdxl_uses_native_size_and_selected_sampler(self):
        line = self.prompt(sample_sampler="heun")
        self.assertIn("--w 1024 --h 1024", line)
        self.assertIn("--ss heun", line)
        self.assertIn("--w 512 --h 768", self.prompt(sample_width=512, sample_height=768))
        self.assertIn("--w 512 --h 512", self.prompt("sd-lora"))

    def test_external_prompt_is_preserved(self):
        self.assertEqual(get_sample_prompts({"sample_prompts": "sample.txt"}, "sdxl-lora"), (None, "sample.txt"))


class NetworkFailureTests(unittest.TestCase):
    def result(self, lines, status=TaskStatus.FAILED):
        task = Task("network-test", [])
        task.status = status
        with patch.object(hub, "tail", return_value=lines):
            task._record_completion(1)
        return task.metadata

    def test_timeout_keeps_evidence_without_echoing_secrets(self):
        lines = ["httpx.ConnectTimeout: [WinError 10060] https://example.org?token=private"]
        meta = self.result(lines)
        self.assertIn("连接超时", meta["error"])
        self.assertNotIn("private", meta["error"])
        self.assertNotIn("分词器", meta["error"])
        self.assertEqual(meta["last_log_lines"], lines)

    def test_modelscope_failure_identifies_source(self):
        error = self.result(["RuntimeError: ModelScope tokenizer download failed for openai/clip"])["error"]
        self.assertIn("魔搭分词器", error)

    def test_reset_and_cache_context(self):
        meta = self.result(["Tokenizer cache miss, retry once", "ConnectionResetError(10054)"])
        self.assertIn("分词器", meta["error"])

    def test_unrelated_errors_and_user_stop(self):
        self.assertEqual(self.result(["ValueError: 10060 steps"])["error"], "Training process exited with code 1")
        self.assertNotIn("error", self.result(["httpx.ConnectTimeout"], TaskStatus.TERMINATED))
