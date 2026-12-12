"""Inference process. Requests and replies are individual JSON lines."""

import contextlib
import json
import os
import sys
import time

import numpy as np
from PIL import Image

from ..paths import MODELS, VAR


def load_model(key):
    os.environ["YOLO_CONFIG_DIR"] = str(VAR / "ultralytics")
    os.environ["YOLO_AUTOINSTALL"] = "false"
    os.environ["YOLO_OFFLINE"] = "true"
    if key == "rust":
        from .corrosion.rust_model import RustSegmenter

        return RustSegmenter()
    if key == "oil":
        from .oil.surface_model import SurfaceOilModel

        return SurfaceOilModel(hybrid=True)
    if key == "crack":
        from ultralytics import YOLO

        model = YOLO(MODELS / "crack/crack_yolov8n.pt")
        model.to(os.environ.get("PUMP_DEVICE", "cpu"))
        return model
    raise ValueError(f"Unknown detector {key}")


def predict(key, model, image, mode):
    if key == "crack":
        prediction = model.predict(image[:, :, ::-1].copy(), imgsz=640, conf=.25,
                                   retina_masks=True, verbose=False,
                                   device=os.environ.get("PUMP_DEVICE", "cpu"))[0]
        if prediction.masks is None:
            return np.zeros(image.shape[:2], dtype=bool), None
        mask = prediction.masks.data.amax(0).cpu().numpy() > .5
        return mask, float(prediction.boxes.conf.max().item())
    score = model.predict(image, mode) if key == "rust" else model.predict(
        image, imgsz=640 if mode == "preview" else 960
    )["dense_score"]
    mask = score >= .5
    return mask, float(score[mask].mean()) if mask.any() else None


def main(key):
    with contextlib.redirect_stdout(sys.stderr):
        model = load_model(key)
    print(json.dumps({"ready": key}), flush=True)
    for line in sys.stdin:
        try:
            request = json.loads(line)
            started = time.perf_counter()
            with contextlib.redirect_stdout(sys.stderr):
                with Image.open(request["image"]) as image:
                    rgb = np.asarray(image.convert("RGB"))
                mask, confidence = predict(key, model, rgb, request.get("mode", "fast256"))
                Image.fromarray(mask.astype("uint8") * 255).save(request["mask"])
            reply = {
                "key": key, "confidence": round(100 * confidence, 1) if confidence is not None else None,
                "seconds": round(time.perf_counter() - started, 3), "percent": round(float(mask.mean() * 100), 3),
            }
        except Exception as error:
            reply = {"error": str(error)}
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
