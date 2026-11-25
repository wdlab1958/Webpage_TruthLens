"""truthlens-eval CLI entry: python -m evalharness <command> ..."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="truthlens-eval", description="TruthLens evaluation harness (Phase 2)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="evaluate a manifest")
    r.add_argument("--manifest", required=True)
    r.add_argument("--out", default=None, help="JSON report path (a .md report is written next to it)")
    r.add_argument("--md", default=None, help="Markdown report path (default: <out>.md)")
    r.add_argument("--api", default=None, help="use a running ai-core instead of in-process")
    r.add_argument("--token", default="", help="JWT for --api")
    r.add_argument("--force", action="store_true", help="bypass result cache")
    r.add_argument("--limit", type=int, default=None)

    g = sub.add_parser("gate", help="regression gate: candidate vs baseline")
    g.add_argument("--baseline", required=True)
    g.add_argument("--candidate", required=True)
    g.add_argument("--max-auc-drop", type=float, default=None)

    m = sub.add_parser("manifest", help="build a JSONL manifest from a directory")
    m.add_argument("root")
    m.add_argument("--out", required=True)
    m.add_argument("--source", default="")
    m.add_argument("--fake-regex", default=r"(fake|manipulated|synth|generated|spoof|deepfake)")
    m.add_argument("--real-regex", default=r"(real|original|authentic|bonafide|genuine)")

    d = sub.add_parser("determinism", help="same input N times → variance must be 0")
    d.add_argument("--file", required=True)
    d.add_argument("--runs", type=int, default=20)
    d.add_argument("--api", default=None)
    d.add_argument("--token", default="")
    d.add_argument("--out", default=None)
    d.add_argument("--force-all", action="store_true", help="bypass the result cache on every run (raw pipeline determinism)")

    a = ap.parse_args(argv)

    if a.cmd == "run":
        from evalharness.runner import evaluate
        rep = evaluate(a.manifest, a.out, a.api, a.token, a.force, a.limit, md_out=a.md)
        print(json.dumps({k: rep[k] for k in ("product_version", "pipeline_version", "dataset_sha256", "n_samples",
                                              "n_errors", "overall", "by_modality")},
                         ensure_ascii=False, indent=1))
        return 0 if rep["n_errors"] == 0 else 2
    if a.cmd == "gate":
        from evalharness.runner import gate
        res = gate(json.loads(Path(a.baseline).read_text()), json.loads(Path(a.candidate).read_text()),
                   {"auc": a.max_auc_drop} if a.max_auc_drop is not None else None)
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0 if res["passed"] else 1
    if a.cmd == "manifest":
        from evalharness.datasets import build_manifest_from_dir, write_manifest
        n = write_manifest(build_manifest_from_dir(a.root, a.fake_regex, a.real_regex, a.source), a.out)
        print(f"wrote {n} samples → {a.out}")
        return 0 if n else 1
    if a.cmd == "determinism":
        from evalharness.runner import determinism
        res = determinism(a.file, a.runs, a.api, a.token, force_all=a.force_all)
        if a.out:
            Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0 if res["determinism_index_pass"] else 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
