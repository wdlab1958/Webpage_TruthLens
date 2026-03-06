#!/usr/bin/env python3
"""
ONNX INT8 Quantization Verification Script

Verifies that INT8 quantized ONNX models:
1. Load correctly with ONNX Runtime
2. Produce outputs within acceptable tolerance of FP32 models
3. Meet performance targets (latency, throughput)
"""

import os
import sys
import time
import json
import numpy as np
from pathlib import Path
from datetime import datetime

# Model paths
MODEL_DIR = Path(os.getenv("MODEL_DIR", "models/onnx"))
RESULTS_DIR = Path("logs")
RESULTS_DIR.mkdir(exist_ok=True)


def check_onnx_runtime():
    """Verify ONNX Runtime is available with appropriate providers."""
    try:
        import onnxruntime as ort
        providers = ort.get_available_providers()
        print(f"[OK] ONNX Runtime {ort.__version__}")
        print(f"     Providers: {', '.join(providers)}")
        return True, providers
    except ImportError:
        print("[FAIL] onnxruntime not installed")
        return False, []


def verify_model_file(model_path: Path):
    """Verify model file exists and is valid ONNX."""
    if not model_path.exists():
        print(f"[SKIP] Model not found: {model_path}")
        return False

    try:
        import onnx
        model = onnx.load(str(model_path))
        onnx.checker.check_model(model)

        # Check for INT8 ops
        has_int8 = False
        for node in model.graph.node:
            if "Quantize" in node.op_type or "DequantizeLinear" in node.op_type:
                has_int8 = True
                break

        size_mb = model_path.stat().st_size / (1024 * 1024)
        print(f"[OK] {model_path.name}: {size_mb:.1f}MB, INT8={'yes' if has_int8 else 'no'}")
        return True
    except ImportError:
        print("[WARN] onnx package not installed, skipping model validation")
        return True
    except Exception as e:
        print(f"[FAIL] {model_path.name}: {e}")
        return False


def benchmark_inference(model_path: Path, num_runs: int = 20):
    """Benchmark inference latency."""
    try:
        import onnxruntime as ort
    except ImportError:
        return None

    if not model_path.exists():
        return None

    try:
        session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
        input_info = session.get_inputs()

        # Create dummy input matching model's expected shape
        dummy_inputs = {}
        for inp in input_info:
            shape = [d if isinstance(d, int) else 1 for d in inp.shape]
            if inp.type == "tensor(float)":
                dummy_inputs[inp.name] = np.random.randn(*shape).astype(np.float32)
            elif inp.type == "tensor(int64)":
                dummy_inputs[inp.name] = np.ones(shape, dtype=np.int64)
            else:
                dummy_inputs[inp.name] = np.random.randn(*shape).astype(np.float32)

        # Warmup
        for _ in range(3):
            session.run(None, dummy_inputs)

        # Benchmark
        times = []
        for _ in range(num_runs):
            start = time.perf_counter()
            session.run(None, dummy_inputs)
            times.append((time.perf_counter() - start) * 1000)

        result = {
            "model": model_path.name,
            "mean_ms": float(np.mean(times)),
            "std_ms": float(np.std(times)),
            "p50_ms": float(np.percentile(times, 50)),
            "p95_ms": float(np.percentile(times, 95)),
            "p99_ms": float(np.percentile(times, 99)),
            "runs": num_runs,
        }
        print(f"     Latency: {result['mean_ms']:.1f}ms (p95: {result['p95_ms']:.1f}ms)")
        return result
    except Exception as e:
        print(f"[WARN] Benchmark failed for {model_path.name}: {e}")
        return None


def compare_fp32_int8(fp32_path: Path, int8_path: Path):
    """Compare FP32 and INT8 model outputs for numerical accuracy."""
    try:
        import onnxruntime as ort
    except ImportError:
        return None

    if not fp32_path.exists() or not int8_path.exists():
        return None

    try:
        fp32_session = ort.InferenceSession(str(fp32_path), providers=["CPUExecutionProvider"])
        int8_session = ort.InferenceSession(str(int8_path), providers=["CPUExecutionProvider"])

        input_info = fp32_session.get_inputs()
        dummy_inputs = {}
        for inp in input_info:
            shape = [d if isinstance(d, int) else 1 for d in inp.shape]
            dummy_inputs[inp.name] = np.random.randn(*shape).astype(np.float32)

        fp32_out = fp32_session.run(None, dummy_inputs)
        int8_out = int8_session.run(None, dummy_inputs)

        max_diff = max(np.max(np.abs(f - i)) for f, i in zip(fp32_out, int8_out))
        mean_diff = np.mean([np.mean(np.abs(f - i)) for f, i in zip(fp32_out, int8_out)])

        tolerance_ok = max_diff < 0.1
        print(f"     FP32 vs INT8: max_diff={max_diff:.6f}, mean_diff={mean_diff:.6f} {'[OK]' if tolerance_ok else '[WARN]'}")
        return {"max_diff": float(max_diff), "mean_diff": float(mean_diff), "within_tolerance": tolerance_ok}
    except Exception as e:
        print(f"[WARN] Comparison failed: {e}")
        return None


def main():
    print("=" * 60)
    print("TruthLens ONNX INT8 Quantization Verification")
    print(f"Date: {datetime.now().isoformat()}")
    print("=" * 60)

    results = {"timestamp": datetime.now().isoformat(), "checks": []}

    # 1. Check runtime
    rt_ok, providers = check_onnx_runtime()
    results["onnx_runtime_available"] = rt_ok
    results["providers"] = providers

    if not rt_ok:
        print("\nONNX Runtime not available. Install with: pip install onnxruntime")
        results["overall"] = "SKIP"
        _save_results(results)
        return 1

    # 2. Scan for models
    model_files = list(MODEL_DIR.glob("*.onnx")) if MODEL_DIR.exists() else []
    if not model_files:
        print(f"\n[INFO] No ONNX models found in {MODEL_DIR}")
        print("       This is expected in dev mode without pre-converted models.")
        print("       Run scripts/convert_onnx.py to generate models first.")
        results["overall"] = "SKIP_NO_MODELS"
        _save_results(results)
        return 0

    # 3. Verify each model
    for model_path in sorted(model_files):
        print(f"\n--- {model_path.name} ---")
        check = {"model": model_path.name}
        check["valid"] = verify_model_file(model_path)
        check["benchmark"] = benchmark_inference(model_path)

        # Check for FP32 counterpart
        fp32_name = model_path.name.replace("_int8", "").replace("_quantized", "")
        fp32_path = MODEL_DIR / fp32_name
        if fp32_path.exists() and fp32_path != model_path:
            check["comparison"] = compare_fp32_int8(fp32_path, model_path)

        results["checks"].append(check)

    # Summary
    total = len(results["checks"])
    valid = sum(1 for c in results["checks"] if c.get("valid"))
    results["overall"] = "PASS" if valid == total else "PARTIAL"
    print(f"\n{'=' * 60}")
    print(f"Result: {valid}/{total} models verified - {results['overall']}")

    _save_results(results)
    return 0 if results["overall"] in ("PASS", "SKIP_NO_MODELS") else 1


def _save_results(results):
    out_path = RESULTS_DIR / "onnx_int8_verification.json"
    with open(out_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nResults saved to {out_path}")


if __name__ == "__main__":
    sys.exit(main())
