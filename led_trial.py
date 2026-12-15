"""Single-class stress test on procedural panel images. No field images."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
import yaml
from src.inspection_bot_vision.inspection_bot_vision.detectors import detect_red_leds

SIZE = 160


def scene(seed):
    """One independently generated panel per seed. The lamp mask gives its box."""
    rng = np.random.default_rng(seed)
    frame = np.full((SIZE, SIZE, 3), rng.integers(40, 100), np.uint8)
    gap = int(rng.integers(25, 39))
    for y in range(2, SIZE, gap):
        cv2.rectangle(frame, (4, y), (155, y+gap-4), (28, 28, 28), -1)
        for x in range(8, 90, 9):
            cv2.rectangle(frame, (x, y+4), (x+4, y+gap-10), (60, 60, 60), -1)
        cv2.circle(frame, (142, y+10), 4, (40, 205, 20), -1)
    if rng.random() < .5:
        x, y = rng.integers(8, 125, 2)
        cv2.rectangle(frame, (x, y), (x+23, y+6), (20, 25, 220), -1)
    truth = []
    if seed % 4:
        x, y = rng.integers(15, SIZE-15, 2)
        r = int(rng.integers(4, 12))
        mask = np.zeros(frame.shape[:2], np.uint8)
        cv2.circle(mask, (x, y), r, 255, -1)
        frame[mask > 0] = (22, 22, int(rng.integers(120, 256)))
        cv2.circle(frame, (x-1, y-1), r//3, (175, 185, 255), -1)
        truth.append(cv2.boundingRect(mask))
    frame = cv2.GaussianBlur(frame, (5, 5), rng.uniform(.4, 1.8))
    frame = np.clip(frame*rng.uniform(.6, 1.15)+rng.normal(0, 4, frame.shape), 0, 255)
    return frame.astype(np.uint8), truth


def prepare(root):
    hashes = set()
    manifest = []
    for split, first, count in (("train", 0, 192), ("val", 1000, 40), ("test", 2000, 80)):
        for kind in ("images", "labels"):
            (root/kind/split).mkdir(parents=True, exist_ok=False)
        for seed in range(first, first+count):
            frame, boxes = scene(seed)
            digest = hashlib.sha256(frame.tobytes()).hexdigest()
            if digest in hashes:
                raise ValueError("Repeated image")
            hashes.add(digest)
            manifest.append([split, seed, digest])
            assert cv2.imwrite(str(root/"images"/split/f"{seed}.png"), frame)
            labels = [f"0 {(x+w/2)/SIZE} {(y+h/2)/SIZE} {w/SIZE} {h/SIZE}" for x,y,w,h in boxes]
            (root/"labels"/split/f"{seed}.txt").write_text("\n".join(labels))
    (root/"data.yaml").write_text(yaml.safe_dump(dict(path=str(root.resolve()), names=["red_led"],
                                 train="images/train", val="images/val", test="images/test")))
    with (root/"manifest.csv").open("w", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(manifest)


def iou(a, b):
    x, y, w, h = a
    u, v, s, t = b
    area = max(0, min(x+w, u+s)-max(x,u))*max(0, min(y+h,v+t)-max(y,v))
    return area/(w*h+s*t-area)


def metrics(rows, threshold=.5, cutoff=.5):
    positives = sum(len(r["truth"]) for r in rows)
    preds = sorted([(score, i, box) for i, row in enumerate(rows)
                    for score, box in row["pred"] if score >= cutoff], reverse=True)
    matched = set()
    curve = []
    for rank, (_, i, box) in enumerate(preds, 1):
        truth = rows[i]["truth"]
        if truth and iou(box, truth[0]) >= threshold:
            matched.add(i)
        curve.append((len(matched)/max(positives, 1), len(matched)/rank))
    tp = len(matched)
    fp, fn = len(preds)-tp, positives-tp
    ap = np.mean([max([p for r,p in curve if r >= target], default=0.)
                  for target in np.linspace(0, 1, 101)])
    return dict(tp=tp, fp=fp, fn=fn, precision=tp/max(tp+fp, 1), recall=tp/max(positives, 1),
                f1=2*tp/max(2*tp+fp+fn, 1), ap=float(ap))


def evaluate(model, out):
    out.mkdir(exist_ok=True, parents=True)
    records = []
    for seed in range(2000, 2080):
        image, truth = scene(seed)
        start = perf_counter()
        if model is None:
            pred = [(d.confidence, list(d.bbox)) for d in detect_red_leds(image)]
        else:
            result = model.predict(image, imgsz=SIZE, device="cpu", conf=.001, verbose=False)[0]
            pred = [(float(b.conf[0]), [x,y,r-x,t-y]) for b in result.boxes
                    for x,y,r,t in b.xyxy.tolist()]
        records.append(dict(seed=seed, truth=truth, pred=pred, ms=1000*(perf_counter()-start)))
        if seed < 2004 or (seed < 2016 and metrics(records[-1:])["fp"]):
            for color, boxes in [((0,255,0),truth), ((255,180,0),[b for s,b in pred if s>=.5])]:
                for x,y,w,h in boxes:
                    cv2.rectangle(image, (int(x),int(y)), (int(x+w),int(y+h)), color, 1)
            cv2.imwrite(str(out/f"synthetic-{seed}.png"),image)
    score = metrics(records)
    score.pop("ap")
    aps = [metrics(records, threshold=t/100, cutoff=0)["ap"] for t in range(50,96,5)]
    score.update(ap50=aps[0], map50_95=float(np.mean(aps)),
                 median_ms=float(np.median([r["ms"] for r in records[1:]])))
    for name, data in [("predictions",records),("metrics",score)]:
        (out/(name+".json")).write_text(json.dumps(data,indent=2))
    print(out,score)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", action="store_true")
    args = parser.parse_args()
    root = Path("led-input")
    prepare(root)
    evaluate(None, Path("led-results/opencv"))
    if args.train:
        from ultralytics import YOLO
        net = YOLO("yolov8n.yaml")
        net.train(data=str(root/"data.yaml"), epochs=25, imgsz=SIZE, batch=16, device="cpu",
                  workers=0, seed=19, pretrained=False, project="led-fit", name="trial",
                  plots=False, amp=False, mosaic=0., hsv_h=0., hsv_s=0., hsv_v=0.)
        evaluate(YOLO(str(net.trainer.best)), Path("led-results/yolo"))
