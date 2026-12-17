"""Streaming CPU shards and atomic publication of restartable checkpoints."""
import json
import os
import random
import shutil
import uuid
from pathlib import Path

import numpy as np
import torch
from safetensors.torch import load_file, save_file


def atomic_json(path, value):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    os.replace(temporary, path)


def shards(items, directory, prefix, limit=200_000_000):
    """Keep only one CPU shard in memory; no pickle and no full CPU copy."""
    mapping, part, size, number = {}, {}, 0, 0
    def flush():
        nonlocal part, size, number
        if not part:
            return
        number += 1
        name = f"{prefix}-{number:05d}.safetensors"
        save_file(part, str(directory / name))
        mapping.update({key: name for key in part})
        part, size = {}, 0
    for key, tensor in items:
        needed = tensor.numel() * tensor.element_size()
        if part and size + needed > limit:
            flush()
        part[key] = tensor.detach().to("cpu").contiguous().clone()
        size += needed
    flush()
    return mapping


def save_checkpoint(root, model, tokenizer, optimizer, progress):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    name = f"step-{progress['step']:08d}"
    destination = root / name
    if destination.exists():
        raise FileExistsError(destination)
    staging = root / (".pending-" + uuid.uuid4().hex)
    staging.mkdir()
    try:
        model.config.save_pretrained(staging)
        tokenizer.save_pretrained(staging)
        weights = shards(model.state_dict().items(), staging, "model")
        total_size = sum(value.numel()*value.element_size() for value in model.state_dict().values())
        atomic_json(staging / "model.safetensors.index.json", {"metadata": {"total_size": total_size}, "weight_map": weights})
        state = optimizer.state_dict()
        cpu_keys = []
        def optimizer_tensors():
            for index, fields in state["state"].items():
                for field, value in fields.items():
                    if not isinstance(value, torch.Tensor):
                        raise TypeError("Only tensor AdamW state is supported")
                    key = f"{index}.{field}"
                    if value.device.type == "cpu":
                        cpu_keys.append(key)
                    yield key, value
        optimizer_map = shards(optimizer_tensors(), staging, "optimizer")
        rng = {"cpu": torch.get_rng_state()}
        device_type = next(model.parameters()).device.type
        if device_type == "mps":
            rng["mps"] = torch.mps.get_rng_state().cpu()
        if device_type == "cuda":
            rng.update({f"cuda{i}": value.cpu() for i, value in enumerate(torch.cuda.get_rng_state_all())})
        save_file(rng, str(staging / "rng.safetensors"))
        numpy_state = np.random.get_state()
        atomic_json(staging / "restart.json", {
            "progress": progress, "optimizer_map": optimizer_map,
            "optimizer_groups": state["param_groups"], "optimizer_cpu_keys": cpu_keys,
            "parameter_names": [name for name, _ in model.named_parameters()],
            "device_type": device_type, "torch_version": torch.__version__,
            "python_rng": random.getstate(),
            "numpy_rng": [numpy_state[0], numpy_state[1].tolist(), *numpy_state[2:]],
        })
        # A complete marker is written last. Only then can latest.json point here.
        atomic_json(staging / "complete.json", {"step": progress["step"]})
        os.replace(staging, destination)
        old = json.loads((root / "latest.json").read_text())["checkpoint"] if (root / "latest.json").exists() else None
        atomic_json(root / "latest.json", {"checkpoint": name})
        if old and old != name and old.startswith("step-") and Path(old).name == old:
            shutil.rmtree(root / old)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return destination


def latest_checkpoint(root):
    root = Path(root)
    name = json.loads((root / "latest.json").read_text())["checkpoint"]
    if not name.startswith("step-") or Path(name).name != name:
        raise ValueError("Invalid checkpoint pointer")
    path = root / name
    if not (path / "complete.json").is_file():
        raise ValueError("Incomplete checkpoint")
    return path


def restore_checkpoint(path, model, optimizer):
    path = Path(path)
    record = json.loads((path / "restart.json").read_text())
    if record["device_type"] != next(model.parameters()).device.type or record["torch_version"] != torch.__version__:
        raise ValueError("Resume requires the same device type and PyTorch version")
    parameters = list(model.parameters())
    if record["parameter_names"] != [name for name, _ in model.named_parameters()]:
        raise ValueError("Model parameter order changed")
    weights = json.loads((path / "model.safetensors.index.json").read_text())["weight_map"]
    target = model.state_dict()
    if set(weights) != set(target):
        raise ValueError("Checkpoint model state is incomplete")
    with torch.no_grad():
        for filename in sorted(set(weights.values())):
            for key, value in load_file(str(path / filename)).items():
                target[key].copy_(value.to(target[key].device))
    for group, saved in zip(optimizer.param_groups, record["optimizer_groups"]):
        group.update({key: tuple(value) if key == "betas" else value
                      for key, value in saved.items() if key != "params"})
    cpu_keys = set(record["optimizer_cpu_keys"])
    for filename in sorted(set(record["optimizer_map"].values())):
        for key, value in load_file(str(path / filename)).items():
            index, field = key.split(".", 1)
            parameter = parameters[int(index)]
            optimizer.state[parameter][field] = value if key in cpu_keys else value.to(parameter.device)
    def tuples(value):
        return tuple(tuples(item) for item in value) if isinstance(value, list) else value
    random.setstate(tuples(record["python_rng"]))
    ns = record["numpy_rng"]
    np.random.set_state((ns[0], np.array(ns[1], dtype=np.uint32), *ns[2:]))
    rng = load_file(str(path / "rng.safetensors"))
    torch.set_rng_state(rng["cpu"])
    if "mps" in rng:
        torch.mps.set_rng_state(rng["mps"])
    cuda = [rng[f"cuda{i}"] for i in range(torch.cuda.device_count()) if f"cuda{i}" in rng]
    if cuda:
        torch.cuda.set_rng_state_all(cuda)
    return record["progress"]
