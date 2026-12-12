"""Long-lived detectors and the asynchronous image-analysis queue."""

from concurrent.futures import ThreadPoolExecutor
import json
import logging
import subprocess
import sys
import threading
import time
import uuid

import numpy as np
from PIL import Image

from ..paths import OUTPUT, ROOT, VAR
from ..store import now

LOG = logging.getLogger(__name__)
COLORS = {"rust": (255, 112, 47), "oil": (49, 211, 225), "crack": (242, 74, 170)}


class Worker:
    def __init__(self, key):
        self.key = key
        self.ready = False
        self.error = None
        self.process = None
        self.lock = threading.Lock()

    def start(self):
        try:
            with (VAR / f"{self.key}-worker.log").open("ab") as log:
                self.process = subprocess.Popen(
                    [sys.executable, "-u", "-m", "pumpinspect.vision.worker", self.key],
                    cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
                    text=True, encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            reply = self.process.stdout.readline()
            if not reply or json.loads(reply).get("ready") != self.key:
                raise RuntimeError(f"См. var/{self.key}-worker.log")
            self.ready = True
        except Exception as error:
            self.error = str(error)
            LOG.exception("Detector %s failed to start", self.key)

    def infer(self, frame, mask, mode):
        with self.lock:
            if not self.ready:
                raise RuntimeError(self.error or "Модель загружается")
            packet = {"image": str(frame), "mask": str(mask), "mode": mode}
            try:
                self.process.stdin.write(json.dumps(packet) + "\n")
                self.process.stdin.flush()
                line = self.process.stdout.readline()
            except OSError:
                line = ""
            if not line:
                self.ready = False
                self.error = f"Процесс завершился. См. var/{self.key}-worker.log"
                raise RuntimeError(self.error)
            report = json.loads(line)
            if report.get("error"):
                raise RuntimeError(report["error"])
            return report

    def close(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()


class Vision:
    def __init__(self, enabled, store):
        self.enabled = enabled
        self.store = store
        self.jobs = {}
        self.gate = threading.Lock()
        self.workers = {key: Worker(key) for key in COLORS} if enabled else {}

    def start(self):
        for worker in self.workers.values():
            threading.Thread(target=worker.start, daemon=True).start()

    def ready(self):
        return self.enabled and all(worker.ready for worker in self.workers.values())

    def health(self):
        return {key: {"ready": worker.ready, "error": worker.error} for key, worker in self.workers.items()}

    def submit(self, image, tag, mode, captured, cracks):
        if not self.gate.acquire(blocking=False):
            return None
        id_ = uuid.uuid4().hex[:16]
        try:
            folder = OUTPUT / id_
            folder.mkdir()
            image.thumbnail((1280, 1280))
            image.save(folder / "frame.jpg", quality=92)
            job = {
                "id": id_, "tag": tag, "status": "queued", "received_at": now(),
                "capture_at": captured, "width": image.width, "height": image.height, "models": [],
            }
            self.jobs[id_] = job
            keys = tuple(COLORS) if cracks else ("rust", "oil")
            threading.Thread(target=self.analyze, args=(job, folder, keys, mode), daemon=True).start()
        except Exception:
            self.gate.release()
            raise
        return id_

    def analyze(self, job, folder, keys, mode):
        started = time.perf_counter()
        job["status"] = "running"
        image = folder / "frame.jpg"
        try:
            with ThreadPoolExecutor(len(keys)) as executor:
                predictions = {
                    key: executor.submit(self.workers[key].infer, image, folder / f"{key}.png", mode)
                    for key in keys
                }
                reports = []
                for key, future in predictions.items():
                    try:
                        reports.append(future.result())
                    except Exception as error:
                        reports.append({"key": key, "error": str(error)})
            if all("error" in report for report in reports):
                raise RuntimeError("Обработка кадра завершилась ошибкой моделей.")
            prefix = f"/results/{job['id']}"
            with Image.open(image) as frame:
                rgb = np.asarray(frame.convert("RGB"))
            blended = rgb.copy()
            for report in reports:
                if "error" in report:
                    continue
                key = report["key"]
                with Image.open(folder / f"{key}.png") as file:
                    mask = np.array(file.convert("L")) > 0
                if mask.shape != rgb.shape[:2]:
                    report["error"] = "Размер маски не совпадает с кадром"
                    continue
                single = rgb.copy()
                single[mask] = np.round(rgb[mask] * .55 + np.array(COLORS[key]) * .45).astype("uint8")
                blended[mask] = single[mask]
                filename = f"{key}-overlay.jpg"
                Image.fromarray(single).save(folder / filename, quality=92)
                report["image"] = f"{prefix}/{filename}"
            Image.fromarray(blended).save(folder / "overlay.jpg", quality=92)
            completed = dict(job, status="done", models=reports, seconds=round(time.perf_counter() - started, 2),
                             finished_at=now(), overlay=f"{prefix}/overlay.jpg", original=f"{prefix}/frame.jpg")
            self.store.save_analysis(completed)
            job.update(completed)
        except Exception as error:
            LOG.exception("Analysis %s failed", job["id"])
            job.update(status="error", error=str(error))
        finally:
            self.gate.release()

    def close(self):
        for worker in self.workers.values():
            worker.close()
