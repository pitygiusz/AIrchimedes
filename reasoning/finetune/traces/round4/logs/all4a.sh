set -e
cd /workspace
uv venv -q --clear --python 3.12 /root/venv
uv pip install -q --python /root/venv/bin/python vllm==0.35.0
uv venv -q --clear --python 3.12 /root/train
uv pip install -q --python /root/train/bin/python torch "transformers==4.57.6" "peft==0.17.1" accelerate
P=/root/venv/bin/python
T=/root/train/bin/python
R=reasoning/finetune/traces/round4
G=Qwen3-14B-lora-circle2-seed42
F="--scrub --euclid answer --overwrite --structure"
$T -c "import torch, transformers, peft; print('train env', torch.__version__, transformers.__version__, peft.__version__, torch.cuda.is_available())"
echo "== download"
$P reasoning/ladder.py download Qwen/Qwen3-14B
echo "== merge 3b"
$T reasoning/finetune_lora.py merge Qwen/Qwen3-14B --tag circle2
echo "== pilot"
$P reasoning/traces.py generate $G --tasks $R/pilot-tasks.jsonl --out $R/pilot --retry --tries 1 --tries-gap 1 \
   --reasoning 4096 --answer 2048 $F
$P reasoning/traces.py filter --tasks $R/pilot-tasks.jsonl --raw $R/pilot/raw.jsonl --out $R/pilot/data $F
echo "PILOT DONE"
echo "== control: base on L1-L4"
$P reasoning/long_eval.py --plan long4.json run Qwen/Qwen3-14B --seed 1
echo "ALL DONE R4A"
