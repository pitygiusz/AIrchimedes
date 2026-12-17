#!/usr/bin/env python3
"""The same baseline test as run_reasoning.py, generated with vLLM on an NVIDIA GPU.

  download  fetch pinned model files to $AIRCHIMEDES_MODELS (default /workspace/models)
  check     short test that vLLM behaves as this script assumes; prints the speed
  run       ask the protocol questions; resumes an interrupted run

Questions, limits, sampling settings and the forced ending come from protocol.json.
Grade with `run_reasoning.py sheet|summary --results reasoning/results-gpu`.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_reasoning as rr  # noqa: E402

MODELS = Path(os.environ.get("AIRCHIMEDES_MODELS", "/workspace/models"))
RESULTS = rr.HERE / "results-gpu"
# The revision already tested on the Mac. Other models are pinned at first download.
PINS = {"Qwen/Qwen3-0.6B": "c1899de289a04d12100db370d81485cdf75e47ca"}
CONTEXT = 12288     # longest question + 8192 reasoning + forced ending + 2048 answer


def local_model(name):
    return MODELS / name.split("/")[-1]


rr.local_model = local_model    # run_reasoning.py insists on the KINGSTON disk


def download(args):
    target = local_model(args.model)
    if args.model in PINS and not (target / "pinned.json").exists():
        target.mkdir(parents=True, exist_ok=True)
        rr.write_json(target / "pinned.json", {"repo": args.model, "revision": PINS[args.model]})
    rr.download(args)


def convert(tokens, finish, stop, eos, end_think, thinking):
    """vLLM output in the form two_phase expects: (tokens, reason).

    vLLM keeps the stop token in the list. The reasoning phase stops at </think>; calling that
    "length" makes two_phase continue with the answer phase and its own limit.
    """
    tokens = list(tokens)
    if finish == "length":
        return tokens, "length"
    if finish != "stop" or not tokens:
        raise RuntimeError(f"Unexpected end of generation: {finish}, {len(tokens)} tokens")
    last = tokens[-1]
    if thinking and last == end_think:
        return tokens, "length"
    if last in eos and (stop is None or stop == last):
        return tokens[:-1], "stop"
    raise RuntimeError(f"Stopped on an unexpected token: {last}, {stop}")


class Runner:
    def __init__(self, name, proto):
        from vllm import LLM, SamplingParams
        path = local_model(name)
        if not (path / "complete.json").exists():
            sys.exit(f"Model not downloaded: run `download {name}` first.")
        self.revision = json.loads((path / "complete.json").read_text())["revision"]
        self.sampling, self.forced_end, self.params = proto["sampling"], proto["forced_end"], SamplingParams
        self.llm = LLM(model=str(path), dtype="bfloat16", max_model_len=CONTEXT, gpu_memory_utilization=0.9,
                       generation_config="vllm", disable_log_stats=False)
        self.tokenizer = self.llm.get_tokenizer()
        self.end_think = self.tokenizer.convert_tokens_to_ids("</think>")
        eos = json.loads((path / "generation_config.json").read_text())["eos_token_id"]
        self.eos = sorted({eos} if isinstance(eos, int) else set(eos))

    def generate(self, prompts, limits):
        thinking, self.phase = self.phase == 0, self.phase + 1
        params = [self.params(
            temperature=self.sampling["temperature"], top_p=self.sampling["top_p"], top_k=self.sampling["top_k"],
            max_tokens=limit, seed=rr.chunk_seed(self.seed, f"phase{self.phase}", k), watermarking=False,
            stop_token_ids=self.eos + ([self.end_think] if thinking else []),
        ) for k, limit in enumerate(limits)]
        start = time.time()
        outputs = self.llm.generate([{"prompt_token_ids": p} for p in prompts], params, use_tqdm=False)
        wall = time.time() - start
        result = []
        for out in outputs:
            o, m = out.outputs[0], out.metrics
            seconds = m.last_token_ts - m.queued_ts if m and m.last_token_ts > m.queued_ts > 0 else wall
            tokens, reason = convert(o.token_ids, o.finish_reason, o.stop_reason, self.eos, self.end_think, thinking)
            result.append((tokens, seconds if self.end_think in tokens else None, reason, seconds))
        return result

    def ask(self, question, n, max_reasoning, max_answer, seed):
        """n samples as dicts, in the format of run_reasoning.py. Times depend on batch size."""
        ids = self.tokenizer.apply_chat_template(
            [{"role": "user", "content": question}], add_generation_prompt=True, tokenize=True, return_dict=False,
            enable_thinking=self.sampling["enable_thinking"])
        force = self.tokenizer.encode(self.forced_end, add_special_tokens=False)
        if len(ids) + max_reasoning + len(force) + max_answer > CONTEXT:
            sys.exit("The question and its limits do not fit in CONTEXT.")
        self.seed, self.phase = seed, 0
        return rr.two_phase(self.generate, list(ids), n, max_reasoning, max_answer, self.end_think, force,
                            self.tokenizer.decode)


def environment():
    import torch
    import vllm
    return {"backend": "vllm", "vllm": vllm.__version__, "torch": torch.__version__,
            "gpu": torch.cuda.get_device_name(0), "dtype": "bfloat16", "context": CONTEXT}


def check(args):
    proto, _ = rr.protocol()
    runner = Runner(args.model, proto)
    for reasoning, answer, n in ((32, 64, 4), (4096, 512, args.batch)):
        start = time.time()
        rows = runner.ask(rr.NEUTRAL, n, reasoning, answer, 0)
        wall = time.time() - start
        for r in rows:
            assert r["text"].count("</think>") >= 1, r
            assert r["reasoning_finished"] != (proto["forced_end"].strip() in r["text"]), r
            assert r["reasoning_tokens"] <= reasoning and r["answer_tokens"] <= answer, r
            assert "<|im_end|>" not in r["text"], r
        assert len({r["text"] for r in rows}) > 1, "All samples are identical: seeds do not work."
        total = sum(r["reasoning_tokens"] + r["answer_tokens"] for r in rows)
        print(f"{n} samples, limits {reasoning}+{answer}: {total} tokens in {wall:.0f} s = {total / wall:.0f} tokens/s; "
              f"{sum(r['reasoning_finished'] for r in rows)} finished reasoning")
    worst = sum(v["samples"] * (v["max_reasoning_tokens"] + v["max_answer_tokens"]) for v in proto["variants"].values())
    print(f"Full run: at most about {worst / (total / wall) / 60:.0f} min at this speed.")
    print(json.dumps(environment()))
    print(rows[0]["text"][-600:])


def run(args, make_runner=Runner, describe=environment):
    out = args.results / f"{args.model.split('/')[-1]}-seed{args.seed}"
    path, env = out / "environment.json", describe()
    if path.exists() and json.loads(path.read_text()) != env:
        sys.exit(f"{out} was started on a different GPU or vLLM version. Use another --seed.")
    out.mkdir(parents=True, exist_ok=True)
    rr.write_json(path, env)
    start = time.time()
    rr.run(args, make_runner)
    print(f"Wall time of this call, with model loading: {(time.time() - start) / 60:.1f} min")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(required=True)
    for name, fn in (("download", download), ("check", check), ("run", run)):
        q = sub.add_parser(name)
        q.add_argument("model", help="e.g. Qwen/Qwen3-0.6B")
        q.set_defaults(fn=fn)
        if name != "download":
            q.add_argument("--batch", type=int, default=50)
        if name == "run":
            q.add_argument("--seed", type=int, default=1)
            q.add_argument("--results", type=Path, default=RESULTS)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
