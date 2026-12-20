set -e
cd /workspace
P=/root/venv/bin/python
T=/root/train/bin/python
R=reasoning/finetune/traces/round4
G=Qwen3-14B-lora-circle2-seed42
F="--scrub --euclid answer --overwrite --structure"
echo "== traces"
$P reasoning/traces.py generate $G --tasks $R/tasks.jsonl --out $R/v5 --retry --tries 2 --tries-gap 3 \
   --reasoning 5120 --answer 2048 $F
$P reasoning/traces.py filter --tasks $R/tasks.jsonl --raw $R/v5/raw.jsonl --out $R/v5/data $F
$P reasoning/traces.py combine --data $R/v5/data reasoning/finetune/traces/round3b --take 0 500 --out $R/data
rm -rf /workspace/models/$G
echo "== train"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$T reasoning/finetune_lora.py train Qwen/Qwen3-14B --tag round4 --data $R/data \
   --epochs 2 --lr 5e-5 --micro-batch 1 --accumulation 16 --max-tokens 7800
echo "== merge"
$T reasoning/finetune_lora.py merge Qwen/Qwen3-14B --tag round4
echo "== long round 4"
$P reasoning/long_eval.py --plan long4.json run Qwen3-14B-lora-round4-seed42 --seed 1
echo "ALL DONE R4B"
