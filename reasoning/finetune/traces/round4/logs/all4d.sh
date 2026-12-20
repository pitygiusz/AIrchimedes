set -e
cd /workspace
P=/root/venv/bin/python
T=/root/train/bin/python
R=reasoning/finetune/traces/round4
echo "== train (chunked loss)"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$T reasoning/finetune_lora.py train Qwen/Qwen3-14B --tag round4 --data $R/data \
   --epochs 2 --lr 5e-5 --micro-batch 1 --accumulation 16 --max-tokens 7800
echo "== merge"
$T reasoning/finetune_lora.py merge Qwen/Qwen3-14B --tag round4
echo "== long round 4"
$P reasoning/long_eval.py --plan long4.json run Qwen3-14B-lora-round4-seed42 --seed 1
echo "ALL DONE R4D"
