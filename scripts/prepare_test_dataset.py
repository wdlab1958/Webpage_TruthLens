"""
prepare_test_dataset.py - Test dataset preparation for TruthLens benchmarking

Downloads and prepares standard deepfake detection benchmark datasets.

Usage:
    python scripts/prepare_test_dataset.py --output data/test --size small
    python scripts/prepare_test_dataset.py --validate-only --output data/test
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Dict, List

DATASETS = {
    "faceforensics": {
        "name": "FaceForensics++",
        "description": "Standard deepfake detection benchmark (4 manipulation methods)",
        "methods": ["Deepfakes", "Face2Face", "FaceSwap", "NeuralTextures"],
        "compressions": ["c0", "c23", "c40"],
        "sample_counts": {"small": 50, "medium": 200, "large": 1000},
        "url": "https://github.com/ondyari/FaceForensics",
    },
    "celeb_df": {
        "name": "Celeb-DF v2",
        "description": "Celebrity deepfake dataset with high visual quality",
        "sample_counts": {"small": 30, "medium": 100, "large": 500},
        "url": "https://github.com/yuezunli/celeb-deepfakeforensics",
    },
    "dfdc": {
        "name": "DFDC (Deepfake Detection Challenge)",
        "description": "Facebook's large-scale deepfake detection challenge dataset",
        "sample_counts": {"small": 40, "medium": 150, "large": 800},
        "url": "https://dfdc.ai/",
    },
}


def create_directory_structure(output_dir: Path, datasets: List[str]) -> Dict[str, Path]:
    paths = {}
    for dataset in datasets:
        for split in ["real", "fake"]:
            p = output_dir / dataset / split
            p.mkdir(parents=True, exist_ok=True)
            paths[f"{dataset}_{split}"] = p

    metadata_dir = output_dir / "metadata"
    metadata_dir.mkdir(parents=True, exist_ok=True)
    paths["metadata"] = metadata_dir
    return paths


def generate_manifest(output_dir: Path, datasets: List[str], size: str) -> dict:
    manifest = {
        "version": "1.0.0",
        "created_by": "TruthLens prepare_test_dataset.py",
        "size_preset": size,
        "datasets": {},
    }

    for dataset in datasets:
        ds_config = DATASETS[dataset]
        ds_dir = output_dir / dataset
        file_list = []

        for split_dir in ["real", "fake"]:
            split_path = ds_dir / split_dir
            if split_path.exists():
                for f in sorted(split_path.iterdir()):
                    if f.is_file():
                        file_hash = hashlib.sha256(f.read_bytes()).hexdigest()
                        file_list.append({
                            "path": str(f.relative_to(output_dir)),
                            "label": split_dir,
                            "sha256": file_hash,
                            "size_bytes": f.stat().st_size,
                        })

        manifest["datasets"][dataset] = {
            "name": ds_config["name"],
            "description": ds_config["description"],
            "target_count": ds_config["sample_counts"].get(size, 50),
            "actual_count": len(file_list),
            "files": file_list,
        }

    return manifest


def create_sample_test_data(output_dir: Path, size: str):
    print(f"Creating sample test data structure ({size})...")

    for dataset_key, config in DATASETS.items():
        count = config["sample_counts"].get(size, 50)

        for split in ["real", "fake"]:
            split_dir = output_dir / dataset_key / split
            split_dir.mkdir(parents=True, exist_ok=True)

            n = count // 2
            for i in range(n):
                placeholder = split_dir / f"{dataset_key}_{split}_{i:04d}.json"
                placeholder.write_text(json.dumps({
                    "type": "placeholder",
                    "dataset": config["name"],
                    "label": split,
                    "index": i,
                    "note": "Replace with actual media files from the dataset",
                }, indent=2))

        print(f"  {config['name']}: {count} placeholders created")


def validate_dataset(output_dir: Path) -> dict:
    results = {"valid": True, "errors": [], "stats": {}}

    for dataset_key in DATASETS:
        ds_dir = output_dir / dataset_key
        if not ds_dir.exists():
            results["errors"].append(f"Missing directory: {ds_dir}")
            results["valid"] = False
            continue

        real_count = len(list((ds_dir / "real").glob("*"))) if (ds_dir / "real").exists() else 0
        fake_count = len(list((ds_dir / "fake").glob("*"))) if (ds_dir / "fake").exists() else 0

        results["stats"][dataset_key] = {
            "real": real_count,
            "fake": fake_count,
            "total": real_count + fake_count,
        }

    return results


def main():
    parser = argparse.ArgumentParser(description="Prepare test datasets for TruthLens benchmarking")
    parser.add_argument("--output", type=str, default="data/test", help="Output directory")
    parser.add_argument("--size", choices=["small", "medium", "large"], default="small")
    parser.add_argument("--datasets", nargs="+", choices=list(DATASETS.keys()), default=list(DATASETS.keys()))
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()

    output_dir = Path(args.output)

    if args.validate_only:
        results = validate_dataset(output_dir)
        print(json.dumps(results, indent=2))
        return

    print(f"TruthLens Test Dataset Preparation")
    print(f"Output: {output_dir}")
    print(f"Size: {args.size}")
    print(f"Datasets: {', '.join(args.datasets)}")
    print("=" * 50)

    create_directory_structure(output_dir, args.datasets)
    create_sample_test_data(output_dir, args.size)

    manifest = generate_manifest(output_dir, args.datasets, args.size)
    manifest_path = output_dir / "metadata" / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    print(f"\nManifest saved: {manifest_path}")

    results = validate_dataset(output_dir)
    print(f"\nValidation: {'PASS' if results['valid'] else 'FAIL'}")
    for ds, stats in results["stats"].items():
        print(f"  {ds}: {stats['total']} files (real={stats['real']}, fake={stats['fake']})")

    print("\nReplace placeholder files with actual dataset media for real benchmarking.")
    print("Download links:")
    for ds in DATASETS.values():
        print(f"  {ds['name']}: {ds['url']}")


if __name__ == "__main__":
    main()
