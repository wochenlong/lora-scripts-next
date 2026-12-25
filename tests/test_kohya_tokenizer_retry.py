import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vendor" / "sd-scripts"))
from library.strategy_base import _fetch_tokenizer
from library.train_util import line_to_prompt_dict


class KohyaDownloadTests(unittest.TestCase):
    def test_timeout_uses_local_files(self):
        cls = Mock()
        request = httpx.Request("GET", "https://example.org/model?token=secret")
        cls.from_pretrained.side_effect = [httpx.ConnectTimeout("timeout", request=request), "cached"]
        with self.assertLogs("library.strategy_base", level="WARNING") as logs:
            self.assertEqual(_fetch_tokenizer(cls, "example/model", "clip"), "cached")
        self.assertIn("example.org", str(logs.output))
        self.assertNotIn("secret", str(logs.output))
        self.assertEqual(cls.from_pretrained.call_args_list, [
            call("example/model", subfolder="clip"),
            call("example/model", subfolder="clip", local_files_only=True),
        ])

    def test_reset_retries_once(self):
        cls = Mock()
        cls.from_pretrained.side_effect = [ConnectionResetError(10054), OSError("missing"), "remote"]
        self.assertEqual(_fetch_tokenizer(cls, "example/model", None), "remote")
        self.assertEqual(cls.from_pretrained.call_count, 3)

    def test_no_unbounded_retry(self):
        cls = Mock()
        cls.from_pretrained.side_effect = httpx.ConnectTimeout("timeout")
        with self.assertRaises(httpx.ConnectTimeout):
            _fetch_tokenizer(cls, "example/model", None)
        self.assertEqual(cls.from_pretrained.call_count, 3)

    def test_invalid_model_is_not_retried(self):
        cls = Mock()
        cls.from_pretrained.side_effect = ValueError("invalid id")
        with self.assertRaises(ValueError):
            _fetch_tokenizer(cls, "bad", None)
        cls.from_pretrained.assert_called_once()

    def test_sdxl_prompt_parser(self):
        args = line_to_prompt_dict("portrait --n lowres --w 1024 --h 1024 --s 24 --ss heun")
        self.assertEqual((args["width"], args["height"], args["sample_sampler"]), (1024, 1024, "heun"))

    def test_ms_clip_cache_miss_downloads_only_tokenizer_files(self):
        from mikazuki.tokenizer_cache import CLIP_L_TOKENIZER_HF_ID, CLIP_TOKENIZER_FILES
        source = Mock()
        download = source.snapshot_download
        download.side_effect = [ValueError("cache miss"), "snapshot"]
        with patch.dict("os.environ", {"MIKAZUKI_MS_CLIP": "1", "HF_HUB_OFFLINE": "0", "TRANSFORMERS_OFFLINE": "0"}), \
                patch.dict(sys.modules, {"modelscope.hub.snapshot_download": source}):
            cls = Mock()
            _fetch_tokenizer(cls, CLIP_L_TOKENIZER_HF_ID, None)
            self.assertEqual(download.call_args_list, [
                call("AI-ModelScope/clip-vit-large-patch14", allow_patterns=list(CLIP_TOKENIZER_FILES), local_files_only=local)
                for local in (True, False)
            ])
            cls.from_pretrained.assert_called_once_with("snapshot", local_files_only=True)

    def test_unavailable_modelscope_reuses_local_hf_without_online_fallback(self):
        from mikazuki.tokenizer_cache import CLIP_L_TOKENIZER_HF_ID
        with patch.dict("os.environ", {"MIKAZUKI_MS_CLIP": "1"}), \
                patch("mikazuki.tokenizer_cache.modelscope_clip_path", side_effect=TimeoutError()):
            cls = Mock()
            cls.from_pretrained.return_value = "cached"
            self.assertEqual(_fetch_tokenizer(cls, CLIP_L_TOKENIZER_HF_ID, None), "cached")
            cls.from_pretrained.assert_called_once_with(CLIP_L_TOKENIZER_HF_ID, local_files_only=True)
            cls.from_pretrained.side_effect = OSError("cache miss")
            with self.assertRaisesRegex(RuntimeError, "ModelScope tokenizer download failed"):
                _fetch_tokenizer(cls, CLIP_L_TOKENIZER_HF_ID, None)

    def test_ms_offline_cache_miss_does_not_download(self):
        from mikazuki.tokenizer_cache import modelscope_clip_path, SDXL_TOKENIZER2_HF_ID
        source = Mock()
        download = source.snapshot_download
        download.side_effect = FileNotFoundError()
        with patch.dict("os.environ", {"HF_HUB_OFFLINE": "1"}), \
                patch.dict(sys.modules, {"modelscope.hub.snapshot_download": source}):
            self.assertIsNone(modelscope_clip_path(SDXL_TOKENIZER2_HF_ID))
            self.assertTrue(download.call_args.kwargs["local_files_only"])
            download.assert_called_once()

    def test_ddim_preserves_sdxl_latents(self):
        from contextlib import nullcontext
        from types import SimpleNamespace
        import torch
        from library import train_util

        class StopBeforeDenoising(Exception):
            pass

        class Probe(train_util.SdxlStableDiffusionLongPromptWeightingPipeline):
            def __init__(self):
                pass

            def __call__(self, **kwargs):
                raise StopBeforeDenoising

        pipe = Probe()
        args = SimpleNamespace(sample_sampler="ddim", v_parameterization=False)
        with self.assertRaises(StopBeforeDenoising):
            train_util.sample_image_inference(SimpleNamespace(autocast=nullcontext), args, pipe, "",
                                              {"prompt": "portrait"}, None, 0, None)
        scheduler = pipe.scheduler
        scheduler.set_timesteps(24)
        t = scheduler.timesteps[-1]
        clean = torch.tensor([[[[-2., -1., 0., 1., 2.]]]])
        noisy = clean * scheduler.alphas_cumprod[t].sqrt()
        prediction = scheduler.step(torch.zeros_like(clean), t, noisy).pred_original_sample
        torch.testing.assert_close(prediction, clean)
        self.assertTrue(train_util.get_my_scheduler(sample_sampler="ddim", v_parameterization=False).config.clip_sample)
