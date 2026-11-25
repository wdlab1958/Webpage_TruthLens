"""
eval/datasets.py — Phase 2-1 벤치마크 정규화 매니페스트

모든 데이터셋은 JSONL 매니페스트 1개로 정규화된다 (한 줄 = 한 샘플):
  {"path": "...", "label": 1|0, "modality": "video|image|audio", "source": "FF++", "generator": "...", "lang": "ko"}

label: 1 = fake/manipulated, 0 = real/authentic.
외부 벤치마크(FF++, Celeb-DF v2, DF40, Deepfake-Eval-2024, ASVspoof5 …)는 라이선스상 저장소에 포함되지 않는다.
각 벤치마크를 로컬에 내려받은 뒤 `truthlens-eval manifest <dir> --label-rule ...` 로 매니페스트를 만든다.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Optional

MEDIA_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".jpg", ".jpeg", ".png", ".webp", ".wav", ".mp3", ".flac", ".ogg"}

KNOWN_DATASETS: Dict[str, Dict[str, str]] = {
    "ffpp": {"name": "FaceForensics++", "modality": "video"},
    "celebdf_v2": {"name": "Celeb-DF v2", "modality": "video"},
    "df40": {"name": "DF40", "modality": "video"},
    "deepfake_eval_2024": {"name": "Deepfake-Eval-2024", "modality": "mixed"},
    "talkingheadbench": {"name": "TalkingHeadBench", "modality": "video"},
    "genvidbench": {"name": "GenVidBench", "modality": "video"},
    "genimage": {"name": "GenImage", "modality": "image"},
    "aigibench": {"name": "AIGIBench", "modality": "image"},
    "asvspoof2019_la": {"name": "ASVspoof 2019 LA", "modality": "audio"},
    "asvspoof2021_df": {"name": "ASVspoof 2021 DF", "modality": "audio"},
    "asvspoof5": {"name": "ASVspoof 5", "modality": "audio"},
    "in_the_wild_audio": {"name": "In-the-Wild (audio)", "modality": "audio"},
    "ko_domain": {"name": "한국어 도메인셋 (방송·SNS·보이스피싱, 국산 TTS)", "modality": "mixed"},
}


@dataclass
class Sample:
    path: str
    label: int
    modality: str = "auto"
    source: str = ""
    generator: str = ""
    lang: str = ""
    id: str = ""

    def as_dict(self) -> Dict:
        return asdict(self)


def modality_from_ext(path: str) -> str:
    ext = Path(path).suffix.lower()
    if ext in (".mp4", ".mov", ".avi", ".mkv", ".webm"):
        return "video"
    if ext in (".jpg", ".jpeg", ".png", ".webp"):
        return "image"
    if ext in (".wav", ".mp3", ".flac", ".ogg"):
        return "audio"
    return "auto"


_LABEL_WORDS = {
    "1": 1, "fake": 1, "manipulated": 1, "synthetic": 1, "spoof": 1, "deepfake": 1, "generated": 1,
    "0": 0, "real": 0, "authentic": 0, "bonafide": 0, "genuine": 0, "original": 0,
}


def parse_label(raw) -> int:
    """1 = fake/manipulated, 0 = real/authentic. Accepts 0/1 or the usual words; anything else is an error
    (a silently mis-read label would corrupt every metric)."""
    key = str(raw).strip().lower()
    if key not in _LABEL_WORDS:
        raise ValueError(f"unknown label {raw!r} (use 1/fake or 0/real)")
    return _LABEL_WORDS[key]


def _resolve(path: str, base: Path) -> str:
    p = Path(path).expanduser()
    return str(p if p.is_absolute() else (base / p))


def _sample_from_row(d: Dict, i: int, base: Path) -> Sample:
    if not d.get("path"):
        raise ValueError(f"manifest row {i}: missing 'path'")
    modality = (d.get("modality") or "").strip().lower() or modality_from_ext(d["path"])
    if modality not in ("video", "image", "audio", "auto"):
        raise ValueError(f"manifest row {i}: unknown modality {modality!r}")
    return Sample(path=_resolve(str(d["path"]).strip(), base), label=parse_label(d.get("label")), modality=modality,
                  source=d.get("source", "") or "", generator=d.get("generator", "") or "",
                  lang=d.get("lang", "") or "", id=str(d.get("id") or d["path"]))


def read_manifest(path: str) -> List[Sample]:
    """Read a labelled manifest.

    * `.csv`  — header row required: `path,label,modality` (+ optional id,source,generator,lang)
    * otherwise JSONL — one object per line with the same keys
    Relative media paths are resolved against the manifest's directory. Blank lines and `#` comments
    are skipped."""
    base = Path(path).resolve().parent
    out: List[Sample] = []
    if str(path).lower().endswith(".csv"):
        import csv
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            rows = [r for r in csv.reader(f) if r and not r[0].lstrip().startswith("#")]
        if not rows:
            return out
        header = [h.strip().lower() for h in rows[0]]
        for need in ("path", "label"):
            if need not in header:
                raise ValueError(f"CSV manifest needs a header with at least path,label (got {header})")
        for i, r in enumerate(rows[1:], start=1):
            out.append(_sample_from_row({k: (r[j].strip() if j < len(r) else "") for j, k in enumerate(header)}, i, base))
        return out
    with open(path, "r", encoding="utf-8") as f:
        for i, line in enumerate(f):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            out.append(_sample_from_row(json.loads(line), i, base))
    return out


def write_manifest(samples: Iterable[Sample], path: str) -> int:
    n = 0
    with open(path, "w", encoding="utf-8") as f:
        for s in samples:
            f.write(json.dumps(s.as_dict(), ensure_ascii=False) + "\n")
            n += 1
    return n


def build_manifest_from_dir(root: str, fake_regex: str = r"(fake|manipulated|synth|generated|spoof|deepfake)",
                            real_regex: str = r"(real|original|authentic|bonafide|genuine)",
                            source: str = "") -> List[Sample]:
    """Label by directory/file name rule (first match wins; fake rule takes precedence)."""
    fr, rr = re.compile(fake_regex, re.IGNORECASE), re.compile(real_regex, re.IGNORECASE)
    samples: List[Sample] = []
    for p in sorted(Path(root).rglob("*")):
        if not p.is_file() or p.suffix.lower() not in MEDIA_EXTS:
            continue
        rel = str(p.relative_to(root))
        if fr.search(rel):
            label = 1
        elif rr.search(rel):
            label = 0
        else:
            continue
        samples.append(Sample(path=str(p), label=label, modality=modality_from_ext(rel), source=source, id=rel))
    return samples
