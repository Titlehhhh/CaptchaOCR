#!/usr/bin/env python3
"""Export a published PP-OCRv6 checkpoint to fp16 ONNX for the browser demo.

    python tools/export_demo_onnx.py --repo-id Titlehhhh/captchaocr-ppocrv6-medium
    python tools/export_demo_onnx.py --repo-id Titlehhhh/captchaocr-ppocrv6-small --upload

The ONNX takes pixel_values float32 [batch, 3, 48, 320] and returns logits float32
[batch, 40, 18762]. The script checks the ONNX output against the transformers model
before writing or uploading anything. Use the Python environment with torch, onnx,
onnxruntime and transformers (`.venv-gpu`).
"""
import argparse
import io
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_REPO = "Titlehhhh/captchaocr-ppocrv6-medium"
DEFAULT_OUT = REPO / "build" / "model_fp16.onnx"


def default_token():
    token = os.environ.get("HF_TOKEN")
    if token:
        return token.strip()
    stored = REPO / ".hf-cache" / "token"
    if stored.is_file():
        return stored.read_text(encoding="utf-8").strip()
    return None


def export_onnx(repo_id, out_path, token):
    import torch
    from transformers import PPOCRV6SmallRecForTextRecognition
    from onnxruntime.transformers.float16 import convert_float_to_float16
    import onnx

    class Logits(torch.nn.Module):
        def __init__(self, model):
            super().__init__()
            self.model = model

        def forward(self, pixel_values):
            # forward() applies softmax in the head; the demo expects raw logits.
            hidden = self.model.model(pixel_values).last_hidden_state
            encoded = self.model.head.encoder(hidden).last_hidden_state
            return self.model.head.head(encoded)

    model = PPOCRV6SmallRecForTextRecognition.from_pretrained(repo_id, token=token)
    model.eval()
    wrapper = Logits(model).eval()

    dummy = torch.randn(2, 3, 48, 320, generator=torch.Generator().manual_seed(0))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    torch.onnx.export(
        wrapper, (dummy,), str(out_path),
        input_names=["pixel_values"], output_names=["logits"],
        dynamic_axes={"pixel_values": {0: "batch"}, "logits": {0: "batch"}},
        opset_version=18, do_constant_folding=True, dynamo=False,
    )
    fp32 = onnx.load(str(out_path))
    fp16 = convert_float_to_float16(fp32, keep_io_types=True)
    onnx.save(fp16, str(out_path))
    return model, wrapper, dummy


def verify(wrapper, dummy, out_path):
    import numpy as np
    import onnxruntime as ort
    import torch

    with torch.no_grad():
        ref = wrapper(dummy).numpy()
    session = ort.InferenceSession(str(out_path), providers=["CPUExecutionProvider"])
    inputs = session.get_inputs()
    outputs = session.get_outputs()
    if inputs[0].name != "pixel_values" or outputs[0].name != "logits":
        raise SystemExit("unexpected ONNX io: %s -> %s"
                         % (inputs[0].name, outputs[0].name))
    got = session.run(["logits"], {"pixel_values": dummy.numpy()})[0]
    single = session.run(["logits"], {"pixel_values": dummy[:1].numpy()})[0]
    print("input  %s %s %s" % (inputs[0].name, inputs[0].shape, inputs[0].type))
    print("output %s %s %s" % (outputs[0].name, outputs[0].shape, outputs[0].type))
    print("shapes torch %s, onnx batch2 %s, onnx batch1 %s"
          % (ref.shape, got.shape, single.shape))
    if got.shape != ref.shape or single.shape != ref[:1].shape:
        raise SystemExit("ONNX output shape does not match transformers")
    if got.shape[1:] != (40, 18762):
        raise SystemExit("unexpected logits shape %s" % (got.shape,))
    agree = float((got.argmax(-1) == ref.argmax(-1)).mean())
    single_agree = float((single.argmax(-1) == ref[:1].argmax(-1)).mean())
    diff = np.abs(got - ref)
    flat_a = got.astype(np.float64).ravel()
    flat_b = ref.astype(np.float64).ravel()
    cos = float(np.dot(flat_a, flat_b)
                / (np.linalg.norm(flat_a) * np.linalg.norm(flat_b)))
    print("argmax agreement %.4f (batch 2), %.4f (batch 1)" % (agree, single_agree))
    print("logit abs diff mean %.5f max %.5f, cosine %.6f"
          % (float(diff.mean()), float(diff.max()), cos))
    if agree < 0.95 or single_agree < 0.99 or cos < 0.9999 or float(diff.mean()) > 0.05:
        raise SystemExit("ONNX output differs from transformers")


def upload(repo_id, onnx_repo, out_path, token):
    from huggingface_hub import HfApi
    from transformers import PPOCRV6SmallRecImageProcessor

    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    from tools.hf_model_cards import CARDS

    api = HfApi(token=token)
    api.create_repo(repo_id=onnx_repo, repo_type="model", private=False, exist_ok=True)
    api.upload_file(path_or_fileobj=str(out_path), path_in_repo="model_fp16.onnx",
                    repo_id=onnx_repo, repo_type="model",
                    commit_message="export fp16 ONNX weights")
    proc = PPOCRV6SmallRecImageProcessor.from_pretrained(repo_id, token=token)
    chars = "\n".join(proc.character_list) + "\n"
    api.upload_file(path_or_fileobj=io.BytesIO(chars.encode("utf-8")),
                    path_in_repo="character_list.txt",
                    repo_id=onnx_repo, repo_type="model",
                    commit_message="export character list")
    if onnx_repo in CARDS:
        api.upload_file(path_or_fileobj=io.BytesIO(CARDS[onnx_repo].encode("utf-8")),
                        path_in_repo="README.md", repo_id=onnx_repo, repo_type="model",
                        commit_message="sync model card from the repository")
    info = api.model_info(onnx_repo)
    print("uploaded %s %s" % (onnx_repo, info.sha))
    return info.sha


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo-id", default=DEFAULT_REPO,
                        help="Hugging Face safetensors model (default: %s)" % DEFAULT_REPO)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT,
                        help="output ONNX file (default: build/model_fp16.onnx)")
    parser.add_argument("--token", default=None, help="Hugging Face token")
    parser.add_argument("--upload", action="store_true",
                        help="upload model_fp16.onnx and character_list.txt to the _onnx repo")
    parser.add_argument("--onnx-repo", default=None,
                        help="destination model repo (default: <repo-id>_onnx)")
    args = parser.parse_args(argv)
    token = args.token if args.token is not None else default_token()
    out_path = args.out.resolve()

    model, wrapper, dummy = export_onnx(args.repo_id, out_path, token)
    print("wrote %s (%d bytes)" % (out_path, out_path.stat().st_size))
    verify(wrapper, dummy, out_path)

    if args.upload:
        onnx_repo = args.onnx_repo or (args.repo_id + "_onnx")
        upload(args.repo_id, onnx_repo, out_path, token)
    return 0


if __name__ == "__main__":
    sys.exit(main())
