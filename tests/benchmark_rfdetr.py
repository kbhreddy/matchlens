"""Optional offline benchmark on a prepared preview. Never imported by the API."""

import argparse
import json
import os
import sys
from fractions import Fraction
from hashlib import file_digest
from pathlib import Path
from statistics import median
from time import perf_counter

MEDIUM = "749ff6071828aaffac63e204c4f4135ed3d6cdae4d702e086c360edc3b5768c8"


def offline(event, _args):
    if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
        raise PermissionError("Local inference only")


def medium(weights):
    with weights.open("rb") as f:
        if file_digest(f, "sha256").hexdigest() != MEDIUM:
            raise ValueError("Expected the official RF-DETR Medium COCO weights")
    import cv2 as cv
    import torch
    from rfdetr import RFDETRMedium

    torch.set_num_threads(4)
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    model = RFDETRMedium(pretrain_weights=str(weights.resolve()), device=device)
    predictor = model.inference(compile_backend="torchscript", batch_size=1, dtype="float32")

    @torch.inference_mode()
    def detect(image, *, reserve):
        height, width = image.shape[:2]
        pred = predictor.predict(
            cv.cvtColor(image, cv.COLOR_BGR2RGB), threshold=0.09999, include_source_image=False
        )
        if isinstance(pred, list):
            (pred,) = pred
        people, balls = [], []
        for box, label, score in zip(
            pred.xyxy, pred.data["class_name"], pred.confidence, strict=True
        ):
            if label == "person" and score >= 0.1:
                target = reserve if score < 0.28 else people
            elif label == "sports ball" and score >= 0.18:
                target = balls
            else:
                continue
            x, y, right, bottom = map(round, map(float, box))
            x, y = max(0, x), max(0, y)
            w, h = min(width, right) - x, min(height, bottom) - y
            if w > 0 and h > 0:
                target.append((x, y, w, h, round(float(score), 5 if target is reserve else 3)))
        for group in (people, reserve, balls):
            group.sort(key=lambda row: -row[-1])
        if device == "mps":
            torch.mps.synchronize()
        return people, balls

    return detect, f"RF-DETR Medium ({device})"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path)
    parser.add_argument("--weights", type=Path, help="Local Medium weights. Omit for YOLOX.")
    parser.add_argument("--save", type=Path, help="New private file for raw detections")
    parser.add_argument(
        "--split", action="store_true", help="Medium people with the YOLOX ball, as in the worker"
    )
    args = parser.parse_args()
    sys.addaudithook(offline)
    os.environ.update(
        HF_HUB_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        DO_NOT_TRACK="1",
        NO_ALBUMENTATIONS_UPDATE="1",
        PYTORCH_ENABLE_MPS_FALLBACK="1",
    )
    import cv2 as cv

    cv.setNumThreads(4)
    if args.split:
        from api.detection import YoloX
        from api.player_detector import WEIGHTS, RFDetrPeople, SplitDetector

        model = RFDetrPeople(args.weights or WEIGHTS)
        detect = SplitDetector(model, YoloX()).detect
        name = f"RF-DETR Medium people ({model.device}) + YOLOX ball"
    elif args.weights:
        detect, name = medium(args.weights)
    else:
        from api.detection import YoloX

        detect, name = YoloX().detect, "YOLOX (CPU)"
    ledger = json.loads((args.job / "frames.json").read_text())
    tick = Fraction(ledger["time_base"]) * 1000
    video = cv.VideoCapture(str(args.job / "preview.mp4"), cv.CAP_FFMPEG)
    rows = []
    try:
        for pts in ledger["pts"]:
            ms = int((pts - ledger["pts"][0]) * tick + Fraction(1, 2))
            ok, image = video.read()
            if not ok or abs(video.get(cv.CAP_PROP_POS_MSEC) - ms) > 0.51:
                raise ValueError("Preview timeline mismatch")
            weak = []
            start = perf_counter()
            boxes, balls = detect(image, reserve=weak)
            elapsed = (perf_counter() - start) * 1000
            rows.append(dict(ms=ms, boxes=boxes, weak=weak, balls=balls, latency=elapsed))
        if not rows or video.read()[0]:
            raise ValueError("Incomplete timeline")
    finally:
        video.release()
    if args.save:
        with args.save.open("x") as f:
            json.dump(rows, f, allow_nan=False)
    print(
        json.dumps(
            dict(
                detector=name,
                frames=len(rows),
                median_ms=median(row["latency"] for row in rows),
                people=sum(len(row["boxes"]) for row in rows),
                raw_ball_proposal_frames=sum(bool(row["balls"]) for row in rows),
            )
        )
    )


if __name__ == "__main__":
    main()
