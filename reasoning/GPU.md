# Test na karcie NVIDIA (Runpod)

`run_gpu.py` zadaje te same pytania co `run_reasoning.py`, z tymi samymi limitami, ustawieniami
losowania i sposobem domykania rozumowania. Zmienia się tylko silnik: vLLM zamiast MLX.
Wyniki trafiają do `results-gpu/`, osobno od wyników z Maca. Nie należy ich łączyć w jedną próbę.

Różnice względem Maca: osobne ziarno dla każdej próby, domyślnie 50 prób naraz (czas pojedynczej
próby zależy od tej liczby) i zatrzymanie także na tokenie `<|endoftext|>`, zgodnie z ustawieniami modelu.

## Maszyna

A40 48 GB, Secure Cloud, szablon `runpod-torch-v280`, dysk `/workspace` 100 GB, CUDA hosta co najmniej 13.0.
Na maszynę trafiają tylko trzy pliki. Korpus, dowód referencyjny i oceny zostają na Macu.

```bash
# Mac (HOST i PORT podaje Runpod)
ssh -p PORT root@HOST mkdir -p /workspace/reasoning
scp -P PORT reasoning/{run_reasoning.py,run_gpu.py,protocol.json} root@HOST:/workspace/reasoning/

# maszyna
pip install uv && uv venv --python 3.12 /workspace/venv
uv pip install --python /workspace/venv/bin/python vllm==0.35.0
cd /workspace && P=/workspace/venv/bin/python
$P reasoning/run_gpu.py download Qwen/Qwen3-0.6B
$P reasoning/run_gpu.py check Qwen/Qwen3-0.6B      # najpierw to: sprawdza działanie i szybkość
nohup $P reasoning/run_gpu.py run Qwen/Qwen3-0.6B > run.log 2>&1 &

# Mac: skopiuj wyniki przed zatrzymaniem lub usunięciem maszyny
scp -r -P PORT root@HOST:/workspace/reasoning/results-gpu reasoning/
python3 reasoning/run_reasoning.py sheet --results reasoning/results-gpu --runs Qwen3-0.6B-seed1 --grading grading-Qwen3-0.6B
python3 reasoning/run_reasoning.py summary --results reasoning/results-gpu --runs Qwen3-0.6B-seed1 --grading grading-Qwen3-0.6B
```

Przerwany test wznawia ta sama komenda `run`, ale tylko na tym samym typie karty i tej samej wersji vLLM.
Wszystkie porównywane modele powinny przejść test na tym samym typie karty.
