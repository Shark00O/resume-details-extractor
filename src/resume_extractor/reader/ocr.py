"""Offline OCR with the bundled PP-OCRv6 models. Runs only inside the restricted reader process."""
from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np

MODEL_DIR = Path(__file__).resolve().parent.parent / "ocr_models"
DET, REC, CLS = "PP-OCRv6_det_small.onnx", "PP-OCRv6_rec_small.onnx", "ch_ppocr_mobile_v2.0_cls_mobile.onnx"
MAX_LINES = 1200


class Ocr:
    def __init__(self, threads: int = 4):
        import onnxruntime as ort
        ort.disable_telemetry_events()
        ort.set_default_logger_severity(4)
        so = ort.SessionOptions()
        so.intra_op_num_threads, so.inter_op_num_threads = threads, 1
        so.log_severity_level = 4
        so.enable_cpu_mem_arena = so.enable_mem_pattern = False  # hoarded memory: 2.2 GB for some pages instead of 1 GB

        def load(name: str):
            # Loaded from bytes so the sandbox needs only read access to one folder.
            return ort.InferenceSession((MODEL_DIR / name).read_bytes(), so, providers=["CPUExecutionProvider"])

        self.det, self.rec, self.cls = load(DET), load(REC), load(CLS)
        chars = self.rec.get_modelmeta().custom_metadata_map["character"].splitlines()
        self.chars = [""] + chars + [" "]

    # -- text detection -------------------------------------------------------------------------
    def _boxes(self, img: np.ndarray) -> list[np.ndarray]:
        h, w = img.shape[:2]
        scale = min(1.0, 1600 / max(h, w)) if max(h, w) > 1600 else 1.0
        if min(h, w) * scale < 736:
            scale = min(736 / min(h, w), 2.0)
        nh, nw = max(32, round(h * scale / 32) * 32), max(32, round(w * scale / 32) * 32)
        x = cv2.resize(img, (nw, nh)).astype(np.float32) / 255.0
        x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
        prob = self.det.run(None, {self.det.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0][0, 0]
        mask = (prob > 0.3).astype(np.uint8)
        found, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        out = []
        for c in found[:MAX_LINES]:
            if len(c) < 4:
                continue
            (cx, cy), (bw, bh), ang = cv2.minAreaRect(c)
            if min(bw, bh) < 3:
                continue
            x0, y0, cw, ch = cv2.boundingRect(c)
            m = np.zeros((ch, cw), np.uint8)
            cv2.drawContours(m, [c - np.array([[x0, y0]])], -1, 1, -1)
            if cv2.mean(prob[y0:y0 + ch, x0:x0 + cw], m)[0] < 0.5:
                continue
            grow = bw * bh * 1.6 / (2 * (bw + bh)) * 2  # the network marks a shrunken core of each line
            pts = cv2.boxPoints(((cx, cy), (bw + grow, bh + grow), ang))
            out.append(pts / np.array([nw / w, nh / h], np.float32))
        return out

    # -- text recognition -----------------------------------------------------------------------
    def _read(self, crops: list[np.ndarray]) -> list[tuple[str, float, list[tuple[int, int, float, float]]]]:
        """Text, confidence and words as (start, end, left, right) with left/right as a share of the crop width."""
        res: list = [None] * len(crops)
        order = sorted(range(len(crops)), key=lambda i: crops[i].shape[1] / crops[i].shape[0])
        for b in range(0, len(order), 8):
            ids = order[b:b + 8]
            wmax = max(320, *(math.ceil(48 * crops[i].shape[1] / crops[i].shape[0]) for i in ids))
            wmax = min(wmax, 3200)
            batch = np.zeros((len(ids), 3, 48, wmax), np.float32)
            used = []
            for k, i in enumerate(ids):
                c = crops[i]
                rw = max(1, min(wmax, math.ceil(48 * c.shape[1] / c.shape[0])))
                r = cv2.resize(c, (rw, 48)).astype(np.float32).transpose(2, 0, 1) / 127.5 - 1
                batch[k, :, :, :rw] = r
                used.append(rw / wmax)
            probs = self.rec.run(None, {self.rec.get_inputs()[0].name: batch})[0]
            for k, i in enumerate(ids):
                res[i] = self._decode(probs[k], used[k])
        return res

    def _decode(self, p: np.ndarray, used: float):
        idx, conf = p.argmax(1), p.max(1)
        steps = len(idx) * used
        text, scores, pos, last = "", [], [], 0
        for t, k in enumerate(idx):
            if k and k != last and k < len(self.chars):
                text += self.chars[k]
                scores.append(float(conf[t]))
                pos.append(min(1.0, (t + 0.5) / steps))
            last = k
        words, s = [], None
        for n in range(len(text) + 1):
            if n < len(text) and text[n] != " ":
                s = n if s is None else s
            elif s is not None:
                half = 0.5 / max(1, len(text))
                words.append((s, n, max(0.0, pos[s] - half), min(1.0, pos[n - 1] + half)))
                s = None
        return text, (sum(scores) / len(scores) if scores else 0.0), words

    # -- whole page -----------------------------------------------------------------------------
    def page(self, img: np.ndarray):
        """Return (straightened image, words). A word is (text, x0, y0, x1, y1, confidence) in pixels."""
        for _ in range(2):  # at most one quarter-turn correction
            boxes = self._boxes(img)
            if not boxes:
                return img, []
            tall = sum(1 for b in boxes if self._size(b)[1] > 1.6 * self._size(b)[0])
            if tall > 0.6 * len(boxes) and len(boxes) >= 4:
                img = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
                continue
            break
        angles = [self._angle(b) for b in boxes if self._size(b)[0] > 4 * self._size(b)[1]]
        ang = float(np.median(angles)) if angles else 0.0
        if 0.15 < abs(ang) < 15:
            h, w = img.shape[:2]
            m = cv2.getRotationMatrix2D((w / 2, h / 2), ang, 1.0)
            img = cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            boxes = [cv2.transform(b[None], m)[0] for b in boxes]
        if self._upside_down(img, boxes):
            h, w = img.shape[:2]
            img = cv2.rotate(img, cv2.ROTATE_180)
            boxes = [np.array([w, h], np.float32) - b for b in boxes]
        crops, rects = [], []
        for b in boxes:
            x0, y0 = np.floor(b.min(0)).astype(int)
            x1, y1 = np.ceil(b.max(0)).astype(int)
            x0, y0, x1, y1 = max(0, x0), max(0, y0), min(img.shape[1], x1), min(img.shape[0], y1)
            if x1 - x0 < 4 or y1 - y0 < 6:
                continue
            crops.append(img[y0:y1, x0:x1])
            rects.append((x0, y0, x1, y1))
        out = []
        for (x0, y0, x1, y1), (text, conf, words) in zip(rects, self._read(crops) if crops else []):
            if conf < 0.5:
                continue
            pad = (y1 - y0) * 0.12
            for s, e, a, z in words:
                out.append((text[s:e], x0 + a * (x1 - x0), y0 + pad, x0 + z * (x1 - x0), y1 - pad, conf))
        return img, out

    def _upside_down(self, img: np.ndarray, boxes: list[np.ndarray]) -> bool:
        big = sorted(boxes, key=lambda b: -self._size(b)[0])[:9]
        votes = 0
        for b in big:
            x0, y0 = np.maximum(b.min(0), 0).astype(int)
            x1, y1 = b.max(0).astype(int)
            c = img[y0:y1, x0:x1]
            if c.size == 0:
                continue
            rw = min(192, max(1, math.ceil(48 * c.shape[1] / c.shape[0])))
            x = np.zeros((1, 3, 48, 192), np.float32)
            x[0, :, :, :rw] = cv2.resize(c, (rw, 48)).astype(np.float32).transpose(2, 0, 1) / 127.5 - 1
            p = self.cls.run(None, {self.cls.get_inputs()[0].name: x})[0][0]
            votes += int(p[1] > 0.9)
        return votes > len(big) / 2

    @staticmethod
    def _size(b: np.ndarray) -> tuple[float, float]:
        return float(np.ptp(b[:, 0])), float(np.ptp(b[:, 1]))

    @staticmethod
    def _angle(b: np.ndarray) -> float:
        p = b[np.argsort(b[:, 0])]
        left, right = p[:2].mean(0), p[2:].mean(0)
        return math.degrees(math.atan2(right[1] - left[1], right[0] - left[0]))
