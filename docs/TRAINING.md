# Training and publishing

Training needs a GPU environment. `requirements.txt` installs the CUDA build of PyTorch into
`.venv-gpu` on Windows; use the Python of that environment for the commands below. Check
`--help` for the current flags before a run.

## Training code

Two training paths are available:

```powershell
# own CRNN+CTC on local renders; flags --epochs, --batch-size, --trees, --quick
.venv-gpu\Scripts\python.exe train\train.py

# PP-OCRv6 fine-tune
.venv-gpu\Scripts\python.exe train\finetune_ppocr.py --help
```

Both read the local renders `dataset/out` and `dataset/out_ru`, described in
[Dataset](DATASET.md#local-renders).

## Published recipe

The published `universal_v1` weights came from PP-OCRv6 medium with `--expand-charset`, 5 epochs,
batch 32 and learning rate 8e-6. The run started from an intermediate checkpoint that is not in
the repository.

Defaults of [`../train/finetune_ppocr.py`](../train/finetune_ppocr.py) are not that recipe. Pass
the flags explicitly for any run meant to follow it.

## Verified candidate recipe

This is a verified run for the `limbo-photo-3digit` candidate. It continues from a local
`universal_v1` checkpoint and uses a gentler schedule.

```powershell
.venv-gpu\Scripts\python.exe train\finetune_ppocr.py ^
  --out train\runs\ppocrv6\limbo_photo\run1 ^
  --init-from train\runs\ppocrv6\universal_v1\best.pt ^
  --epochs 2 --batch-size 32 --lr 5e-6 --head-lr 1e-5 --workers 0 ^
  --limit-per-type 1500 --holdout-per-type 200 --eval-every 1 --save-every 400 ^
  --freeze-stages 3 --augment-strong ^
  --exclude-types "ru-numberword" "ru-numberword-caption" "LimboFilter/map" ^
  --max-minutes 60
```

The `--init-from` path is a local checkpoint under `train/runs/`, which is not in git.

## Evaluate a checkpoint

`--eval-only` together with `--init-from` evaluates a checkpoint without training. It writes
`result.json` into `--out`.

```powershell
.venv-gpu\Scripts\python.exe train\finetune_ppocr.py --eval-only ^
  --init-from <checkpoint> --out train\runs\ppocrv6\eval
```

## Publishing

Parquet publication goes through [`../tools/export_parquet.py`](../tools/export_parquet.py).
`--dry-run` prints the export plan, `--upload` exports and uploads shards plus the dataset card,
`--verify` checks that only parquet shards remain in the remote `data/` tree. Shards are written
to `build/parquet/data/` by default.

```powershell
python tools/export_parquet.py --dry-run
python tools/export_parquet.py --upload
python tools/export_parquet.py --verify
```

Model export to a Hugging Face folder is
[`../train/export_ppocr_hf.py`](../train/export_ppocr_hf.py). `--ckpt` is the fine-tuned
checkpoint, `--out` the output folder, `--soup-alpha` the weight interpolation with the
pretrained base.

```powershell
python train/export_ppocr_hf.py --ckpt <checkpoint> --out <folder>
```

The old publisher `tools/publish_hf.py` and its `tools/publish_hf/` package are gone. Dataset
publishing is `tools/export_parquet.py`; its Hub auth and formatting helpers live in
`tools/parquet_export/`. See [Development](DEVELOPMENT.md#generated-files) for what each tool
writes.

## Limits

- `universal_v1` cannot be reproduced end to end from this tree. The intermediate checkpoint
  used to initialise it is missing.
- Four `limbo-photo-3digit` types were rendered by a Python generator that is not in the
  repository, so those renders cannot be rebuilt here. See
  [Local renders](DATASET.md#local-renders).
- Script defaults differ from the published recipe.
- Numbers in [Recogniser](MODEL.md#numbers) come from evaluation runs whose scripts are in git
  history. No new evaluation was run for the current site.
- Counts of generator types are historical unless they come from the inventory. See
  [Inventory](DATASET.md#inventory).
