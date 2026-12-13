"""
detectors/panels/prepare_eval_data.py — 탐지 패널 실측용 공개 평가 데이터 준비 (2026-12-13)

  PYTHONPATH=src python -m detectors.panels.prepare_eval_data data/eval/panels [--n 150]

원천(모두 공개, 라이선스는 out/SOURCES.json 에 기록 — 데이터 자체는 저장소에 넣지 않는다, data/ 는 .gitignore):
  * DeepFakeFace (OpenRL/DeepFakeFace, OpenRAIL) — wiki(실제 얼굴, IMDB-WIKI) / insight(얼굴 교체) /
    inpainting(얼굴 인페인팅) / text2img(SD 전체 생성). 원격 zip 에서 필요한 파일만 HTTP Range 로 읽는다.
  * DiffusionDB (poloclub/diffusiondb, CC0) — Stable Diffusion 생성 이미지 part-000001.
  * Wikimedia Commons Quality images — 실제 사진(2020년 이전 촬영, 생성형 이전), 파일별 라이선스 기록.
  * garystafford/deepfake-audio-detection (CC BY 4.0) — 실제 음성 / 6개 TTS 합성 음성.

공정성: 모든 이미지는 같은 전처리(짧은 변 512 로 리사이즈 → 중앙 512 크롭 → JPEG q=90)를 거친다.
원본 포맷(PNG vs JPEG)이나 해상도 차이로 탐지기가 '쉽게' 맞히는 것을 막기 위함.
분할: 파일 이름 해시로 tune(임계값 결정) / heldout(보고용) 50:50 — heldout 수치만 인용한다.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import random
import time
import zipfile
from typing import Dict, List

import requests
from PIL import Image

HF = "https://huggingface.co/datasets"
UA = {"User-Agent": "truthlens-eval/1.0"}


class HttpRangeFile(io.RawIOBase):
    """Seekable read-only file over HTTP Range requests (enough for zipfile)."""

    def __init__(self, url: str):
        self.s = requests.Session()
        self.s.headers.update(UA)
        r = self.s.head(url, allow_redirects=True, timeout=60)
        r.raise_for_status()
        self.url = r.url
        self.size = int(r.headers["Content-Length"])
        self.pos = 0

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        if n == 0 or self.pos >= self.size:
            return b""
        end = min(self.pos + n, self.size) - 1
        for attempt in range(5):
            try:
                r = self.s.get(self.url, headers={"Range": f"bytes={self.pos}-{end}"}, timeout=120)
                r.raise_for_status()
                break
            except Exception:
                if attempt == 4:
                    raise
                time.sleep(2 * (attempt + 1))
        data = r.content
        self.pos += len(data)
        return data

    def readinto(self, b):
        d = self.read(len(b))
        b[:len(d)] = d
        return len(d)


def split_of(name: str) -> str:
    return "tune" if int(hashlib.sha1(name.encode()).hexdigest(), 16) % 2 == 0 else "heldout"


def norm_image(raw: bytes, out_path: str, side: int = 512) -> bool:
    try:
        im = Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception:
        return False
    w, h = im.size
    if min(w, h) < 128:
        return False
    s = side / min(w, h)
    im = im.resize((max(side, round(w * s)), max(side, round(h * s))), Image.BICUBIC)
    w, h = im.size
    l, t = (w - side) // 2, (h - side) // 2
    im.crop((l, t, l + side, t + side)).save(out_path, "JPEG", quality=90)
    return True


def from_remote_zip(url: str, n: int, out_dir: str, prefix: str, seed: int, exts=(".jpg", ".jpeg", ".png", ".webp")) -> List[str]:
    zf = zipfile.ZipFile(HttpRangeFile(url))
    names = sorted(i.filename for i in zf.infolist() if i.filename.lower().endswith(exts) and not i.is_dir())
    random.Random(seed).shuffle(names)
    os.makedirs(out_dir, exist_ok=True)
    got = []
    for nm in names:
        if len(got) >= n:
            break
        out = os.path.join(out_dir, f"{prefix}_{hashlib.sha1(nm.encode()).hexdigest()[:12]}.jpg")
        if os.path.exists(out) or norm_image(zf.read(nm), out):
            got.append(out)
    return got


def commons_photos(n: int, out_dir: str) -> List[Dict]:
    api = "https://commons.wikimedia.org/w/api.php"
    s = requests.Session()
    s.headers.update(UA)
    os.makedirs(out_dir, exist_ok=True)
    rows, cont = [], {}
    while len(rows) < n:
        p = {"action": "query", "format": "json", "generator": "categorymembers",
             "gcmtitle": "Category:Quality_images", "gcmtype": "file", "gcmlimit": "50",
             "prop": "imageinfo", "iiprop": "url|mime|extmetadata", "iiurlwidth": "1024", **cont}
        d = s.get(api, params=p, timeout=60).json()
        for pg in (d.get("query", {}).get("pages") or {}).values():
            ii = (pg.get("imageinfo") or [{}])[0]
            md = ii.get("extmetadata") or {}
            dt = (md.get("DateTimeOriginal") or {}).get("value", "")
            yr = next((int(dt[i:i + 4]) for i in range(len(dt) - 3) if dt[i:i + 4].isdigit()), None)
            if ii.get("mime") != "image/jpeg" or yr is None or yr >= 2020:
                continue
            out = os.path.join(out_dir, f"commons_{pg['pageid']}.jpg")
            if not os.path.exists(out):
                try:
                    r = s.get(ii["thumburl"], timeout=60)
                    r.raise_for_status()
                except Exception:
                    continue
                if not norm_image(r.content, out):
                    continue
                time.sleep(0.2)
            rows.append({"file": os.path.basename(out), "title": pg["title"], "page": ii.get("descriptionurl"),
                         "license": (md.get("LicenseShortName") or {}).get("value"), "year": yr})
            if len(rows) >= n:
                break
        if "continue" not in d:
            break
        cont = d["continue"]
    return rows


def audio_files(n_per_class: int, out_dir: str, seed: int) -> List[str]:
    repo = "garystafford/deepfake-audio-detection"
    got = []
    for cls in ("real", "fake"):
        items = requests.get(f"https://huggingface.co/api/datasets/{repo}/tree/main/{cls}", headers=UA, timeout=60).json()
        names = sorted(i["path"] for i in items if i["path"].endswith(".flac"))
        rnd = random.Random(seed)
        if cls == "fake":  # stratify across TTS engines (prefix)
            by: Dict[str, List[str]] = {}
            for nm in names:
                by.setdefault(os.path.basename(nm).split("_")[0], []).append(nm)
            pick = []
            for k in sorted(by):
                rnd.shuffle(by[k])
            while len(pick) < n_per_class and any(by.values()):
                for k in sorted(by):
                    if by[k] and len(pick) < n_per_class:
                        pick.append(by[k].pop())
        else:
            rnd.shuffle(names)
            pick = names[:n_per_class]
        d = os.path.join(out_dir, cls)
        os.makedirs(d, exist_ok=True)
        for nm in pick:
            out = os.path.join(d, os.path.basename(nm))
            if not os.path.exists(out):
                r = requests.get(f"{HF}/{repo}/resolve/main/{nm}", headers=UA, timeout=120)
                r.raise_for_status()
                with open(out, "wb") as f:
                    f.write(r.content)
            got.append(out)
    return got


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--n", type=int, default=150, help="이미지 범주당 개수")
    ap.add_argument("--n-audio", type=int, default=150, help="오디오 클래스당 개수")
    ap.add_argument("--only", default="", help="쉼표 구분: dff,ddb,commons,audio")
    a = ap.parse_args(argv)
    only = set(filter(None, a.only.split(",")))
    want = lambda k: not only or k in only  # noqa: E731
    os.makedirs(a.out, exist_ok=True)
    src_path = os.path.join(a.out, "SOURCES.json")
    sources = json.load(open(src_path)) if os.path.exists(src_path) else {}

    if want("dff"):
        for part in ("wiki", "insight", "inpainting", "text2img"):
            files = from_remote_zip(f"{HF}/OpenRL/DeepFakeFace/resolve/main/{part}.zip", a.n,
                                    os.path.join(a.out, "dff", part), part, seed=13)
            print(f"DeepFakeFace/{part}: {len(files)}", flush=True)
        sources["dff"] = {"dataset": "OpenRL/DeepFakeFace", "license": "OpenRAIL",
                          "parts": {"wiki": "real (IMDB-WIKI)", "insight": "face swap (InsightFace)",
                                    "inpainting": "face inpainting (SD inpainting)", "text2img": "fully synthetic (SD text2img)"}}
    if want("ddb"):
        files = from_remote_zip(f"{HF}/poloclub/diffusiondb/resolve/main/images/part-000001.zip", 2 * a.n,
                                os.path.join(a.out, "ddb"), "ddb", seed=13)
        print(f"DiffusionDB: {len(files)}", flush=True)
        sources["ddb"] = {"dataset": "poloclub/diffusiondb images/part-000001", "license": "CC0-1.0",
                          "generator": "Stable Diffusion 1.x"}
    if want("commons"):
        rows = commons_photos(2 * a.n, os.path.join(a.out, "commons"))
        print(f"Commons photos: {len(rows)}", flush=True)
        sources["commons"] = {"source": "Wikimedia Commons Category:Quality_images (JPEG, taken before 2020)",
                              "files": rows}
    if want("audio"):
        files = audio_files(a.n_audio, os.path.join(a.out, "audio"), seed=13)
        print(f"audio: {len(files)}", flush=True)
        sources["audio"] = {"dataset": "garystafford/deepfake-audio-detection (v4)", "license": "CC-BY-4.0",
                            "note": "garystafford/wav2vec2-deepfake-voice-detector 의 학습 데이터 — 해당 모델 수치는 in-distribution"}
    sources["preprocess"] = "images: short side 512 → center crop 512 → JPEG q90; split = sha1(filename) % 2"
    json.dump(sources, open(src_path, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
