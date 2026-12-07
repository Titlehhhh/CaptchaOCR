import json
from pathlib import Path

from .constants import MODEL_CARD_TEMPLATES

BASE_MODEL_FALLBACK = "PaddlePaddle/PP-OCRv6_medium_rec_safetensors"
BASE_LICENCE_FALLBACK = "Apache-2.0"
MODEL_CLASS_FALLBACK = "PPOCRV6SmallRecForTextRecognition"
BACKBONE_FALLBACK = "PP-LCNetV4"
MISSING = "не указано"

NO_RESULTS_BLOCK = (
    "**No measured results in this repository.** The exact match and the CER of this "
    "fine-tune are not part of the model card: they belong to the training run and are "
    "written into the card only when the run passes them at publication time "
    "(`--results <file.json>`)."
)


def grouped_int(value) -> str:
    if not isinstance(value, int):
        return str(value)
    return f"{value:,}".replace(",", " ")


def plain_int(value) -> str:
    if value is None:
        return MISSING
    if isinstance(value, float):
        return str(round(value))
    return str(value)


def ppocrv6_card_values(args, info: dict, dataset_totals: dict | None) -> dict[str, str]:
    dataset_repo = args.dataset_repo or "Titlehhhh/captchaocr-dataset"
    base_model = info.get("base_model") or BASE_MODEL_FALLBACK
    totals = dataset_totals or {}
    params = info.get("params")
    return {
        "REPO_ID": args.repo_id,
        "DATASET_REPO": dataset_repo,
        "DATASET_URL": f"https://huggingface.co/datasets/{dataset_repo}",
        "BASE_MODEL": base_model,
        "BASE_MODEL_URL": f"https://huggingface.co/{base_model}",
        "BASE_LICENCE": BASE_LICENCE_FALLBACK,
        "MODEL_CLASS": info.get("transformers_class") or MODEL_CLASS_FALLBACK,
        "BACKBONE": BACKBONE_FALLBACK,
        "N_PARAMS": grouped_int(params) if isinstance(params, int) else MISSING,
        "HIDDEN_SIZE": plain_int(info.get("hidden_size")),
        "HEAD_CLASSES": plain_int(info.get("head_classes")),
        "EPOCH": plain_int(info.get("epoch")),
        "STEP": plain_int(info.get("step")),
        "N_TYPES": str(totals.get("types", MISSING)),
        "N_SAMPLES": str(totals.get("samples", MISSING)),
        "N_PNG_FILES": str(totals.get("png_files", MISSING)),
        "N_PLUGINS": str(totals.get("plugins", MISSING)),
        "N_ROI_TYPES": str(totals.get("types_with_roi", MISSING)),
    }


def detect_model_template(args, info: dict) -> tuple[str, str]:
    choice = getattr(args, "template", "auto") or "auto"
    if choice != "auto":
        if choice not in MODEL_CARD_TEMPLATES:
            raise SystemExit(f"Неизвестный шаблон --template {choice!r}. "
                             f"Допустимо: auto, {', '.join(sorted(MODEL_CARD_TEMPLATES))}.")
        return choice, f"выбран флагом --template {choice}"

    model_type = str(info.get("model_type") or "").strip().lower()
    if model_type:
        flat = model_type.replace("_", "")
        if "ppocrv6" in flat:
            return "ppocrv6", f"model_type={model_type}"
        if model_type == "captha":
            return "crnn", f"model_type={model_type}"

    keys = list(info.get("state_keys") or [])
    joined = " ".join(keys)
    if "backbone." in joined or any(k.startswith("head.") for k in keys):
        return "ppocrv6", "ключи весов похожи на PP-OCRv6 (model.backbone.* / head.*)"
    if any(k.startswith("rnn.") or k == "fc.weight" for k in keys):
        return "crnn", "ключи весов похожи на наш CRNN (rnn.* / fc.weight)"

    raise SystemExit(
        "Не удалось определить тип модели — шаблон карточки не выбран.\n"
        "  Укажите шаблон явно: --template ppocrv6 или --template crnn.\n"
        "  (Это защита от перезаписи карточки PP-OCRv6 шаблоном CRNN.)")


def _round(value) -> str:
    if isinstance(value, float):
        return f"{round(value, 4)}"
    return str(value)


def extract_results(path: Path | None) -> tuple[str, str]:
    if path is None:
        return NO_RESULTS_BLOCK, ""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        return NO_RESULTS_BLOCK, (f"Не удалось прочитать файл результатов {path}: "
                                  f"{type(exc).__name__}: {exc}")

    overall = data.get("overall") if isinstance(data, dict) else None
    per_type = data.get("per_type") if isinstance(data, dict) else None
    if not isinstance(overall, dict):
        overall = data if isinstance(data, dict) else {}

    def _pick(*names):
        for name in names:
            if name in overall and overall[name] is not None:
                return overall[name]
        return None

    exact = _pick("exact", "exact_match", "accuracy", "acc")
    cer = _pick("cer", "mean_cer", "CER")
    n = _pick("n", "n_samples", "count", "total")

    if exact is None and cer is None:
        return NO_RESULTS_BLOCK, (f"В файле результатов {path} не найдено полей exact/cer — "
                                  f"метрики не указаны.")

    lines = ["| metric | value |", "|---|---|"]
    if n is not None:
        lines.append(f"| samples | {n} |")
    if exact is not None:
        lines.append(f"| exact match | {_round(exact)} |")
    if cer is not None:
        lines.append(f"| CER | {_round(cer)} |")
    if isinstance(per_type, dict) and per_type:
        lines.append(f"| types in the report | {len(per_type)} |")
    block = "\n".join(lines) + f"\n\nSource: `{path.name}` (the file passed with `--results`)."
    return block, ""
