"""Offline tests with a fake vLLM: python3 -m unittest discover -s reasoning"""
import argparse
import contextlib
import io
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import run_gpu as gpu  # noqa: E402
import run_reasoning as rr  # noqa: E402

END, EOS, ALT = 99, 50, 51


class Tokenizer:
    def convert_tokens_to_ids(self, _):
        return END

    def apply_chat_template(self, *_, **kw):
        assert kw["enable_thinking"] and kw["add_generation_prompt"] and kw["return_dict"] is False
        return [7, 8]

    def encode(self, *_, **__):
        return [98, END]

    def decode(self, tokens):
        return " ".join({END: "</think>", 98: "FORCED"}.get(t, str(t)) for t in tokens)


class LLM:
    """Sample 0 finishes its reasoning, 1 runs out of tokens, 2 stops without </think>."""
    calls = []

    def __init__(self, **kw):
        LLM.options = kw

    def get_tokenizer(self):
        return Tokenizer()

    def generate(self, prompts, params, use_tqdm):
        LLM.calls.append((prompts, params))
        if END in params[0].stop_token_ids:
            plan = [([1, 2, END], "stop", END), ([1] * params[1].max_tokens, "length", None), ([3, ALT], "stop", ALT)]
        else:
            plan = [([4, EOS], "stop", EOS), ([5] * params[1].max_tokens, "length", None), ([6, EOS], "stop", None)]
        stats = types.SimpleNamespace(queued_ts=10.0, last_token_ts=12.0)
        return [types.SimpleNamespace(metrics=stats, outputs=[types.SimpleNamespace(
            token_ids=t, finish_reason=f, stop_reason=s)]) for t, f, s in plan]


class Tests(unittest.TestCase):
    def test_convert(self):
        def c(tokens, finish, stop, thinking=True):
            return gpu.convert(tokens, finish, stop, [EOS, ALT], END, thinking)
        self.assertEqual(c([1, END], "stop", END), ([1, END], "length"))
        self.assertEqual(c([1, EOS], "stop", None), ([1], "stop"))
        self.assertEqual(c([1, 2], "length", None), ([1, 2], "length"))
        for bad in (([1, 2], "stop", None), ([1], "abort", None), ([], "stop", None)):
            with self.assertRaises(RuntimeError):
                c(*bad)
        with self.assertRaises(RuntimeError):
            c([1, END], "stop", END, thinking=False)

    def test_runner(self):
        fake = types.SimpleNamespace(LLM=LLM, SamplingParams=lambda **k: types.SimpleNamespace(**k))
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(sys.modules, vllm=fake), \
                mock.patch.object(gpu, "MODELS", Path(tmp)):
            folder = Path(tmp) / "X"
            folder.mkdir()
            (folder / "complete.json").write_text('{"revision": "r"}')
            (folder / "generation_config.json").write_text(json.dumps({"eos_token_id": [EOS, ALT]}))
            proto = rr.protocol()[0]
            rows = gpu.Runner("Qwen/X", proto).ask("q", 3, 5, 4, 123)
        self.assertEqual([r["text"] for r in rows], ["1 2 </think> 4", "1 1 1 1 1 FORCED </think> 5 5 5 5", "3 FORCED </think> 6"])
        self.assertEqual([r["reasoning_finished"] for r in rows], [True, False, False])
        self.assertEqual([r["answer_truncated"] for r in rows], [False, True, False])
        self.assertEqual([(r["reasoning_tokens"], r["answer_tokens"]) for r in rows], [(3, 1), (5, 4), (1, 1)])
        self.assertEqual([(r["reasoning_seconds"], r["answer_seconds"]) for r in rows], [(2.0, 2.0)] * 3)
        first, second = (params for _, params in LLM.calls)
        self.assertEqual(len({p.seed for p in first + second}), 6)
        self.assertEqual([p.max_tokens for p in second], [4, 4, 4])
        self.assertEqual({(p.temperature, p.top_p, p.top_k, p.watermarking) for p in first + second}, {(0.6, 0.95, 20, False)})

    def test_context_fits_the_protocol(self):
        for v in rr.protocol()[0]["variants"].values():
            # More than one token per two characters is not plausible for English text.
            self.assertLess(len(v["question"]) / 2 + 100 + v["max_reasoning_tokens"] + v["max_answer_tokens"], gpu.CONTEXT)

    def test_refuses_to_mix_machines(self):
        class Fake:
            revision = "r"

            def __init__(self, *_):
                pass

            def ask(self, question, n, *_):
                return [{"reasoning_seconds": 1.0, "answer_seconds": 1.0, "text": "x"}] * n
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            args = argparse.Namespace(model="Qwen/X", seed=1, batch=50, results=Path(tmp))
            gpu.run(args, Fake, lambda: {"gpu": "A40"})
            self.assertEqual(len(rr.read_rows(Path(tmp) / "X-seed1/premises.jsonl")), 50)
            gpu.run(args, Fake, lambda: {"gpu": "A40"})
            with self.assertRaises(SystemExit):
                gpu.run(args, Fake, lambda: {"gpu": "L40S"})


if __name__ == "__main__":
    unittest.main()
