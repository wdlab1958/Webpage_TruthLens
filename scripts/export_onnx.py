"""
export_onnx.py - Export Models to ONNX Format

Exports PyTorch models to ONNX for edge deployment.
"""

import argparse
from pathlib import Path
import numpy as np
from loguru import logger

try:
    import torch
    import torch.onnx
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    logger.error("PyTorch not available - cannot export to ONNX")

try:
    import onnx
    import onnxruntime as ort
    ONNX_AVAILABLE = True
except ImportError:
    ONNX_AVAILABLE = False
    logger.warning("ONNX/ONNXRuntime not available - export verification disabled")


def export_biological_model_to_onnx(
    model_path: str,
    output_path: str,
    input_size: tuple = (1, 3, 224, 224)
):
    """
    Export biological signal detection model to ONNX

    Args:
        model_path: Path to PyTorch model weights
        output_path: Path to save ONNX model
        input_size: Input tensor size (B, C, H, W)
    """
    if not TORCH_AVAILABLE:
        raise RuntimeError("PyTorch is required for ONNX export")

    logger.info(f"Exporting biological model to ONNX: {output_path}")

    # TODO: Load actual biological model architecture
    # For now, create a placeholder model
    class PlaceholderBiologicalModel(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.conv1 = torch.nn.Conv2d(3, 64, 3, padding=1)
            self.pool = torch.nn.AdaptiveAvgPool2d(1)
            self.fc = torch.nn.Linear(64, 1)
            self.sigmoid = torch.nn.Sigmoid()

        def forward(self, x):
            x = torch.relu(self.conv1(x))
            x = self.pool(x)
            x = x.view(x.size(0), -1)
            x = self.fc(x)
            x = self.sigmoid(x)
            return x

    model = PlaceholderBiologicalModel()

    # Load weights if available
    if Path(model_path).exists():
        model.load_state_dict(torch.load(model_path, map_location='cpu'))
        logger.info(f"Loaded model weights from {model_path}")
    else:
        logger.warning(f"Model weights not found at {model_path}, using random initialization")

    model.eval()

    # Create dummy input
    dummy_input = torch.randn(*input_size)

    # Export to ONNX
    torch.onnx.export(
        model,
        dummy_input,
        output_path,
        export_params=True,
        opset_version=12,
        do_constant_folding=True,
        input_names=['input'],
        output_names=['output'],
        dynamic_axes={
            'input': {0: 'batch_size'},
            'output': {0: 'batch_size'}
        }
    )

    logger.info(f"Model exported to {output_path}")

    # Verify export
    if ONNX_AVAILABLE:
        verify_onnx_model(output_path)


def quantize_onnx_model(
    model_path: str,
    output_path: str,
    quantization_mode: str = "int8"
):
    """
    Quantize ONNX model for faster inference

    Args:
        model_path: Path to ONNX model
        output_path: Path to save quantized model
        quantization_mode: Quantization mode ('int8', 'uint8')
    """
    if not ONNX_AVAILABLE:
        raise RuntimeError("ONNX Runtime is required for quantization")

    from onnxruntime.quantization import quantize_dynamic, QuantType

    logger.info(f"Quantizing ONNX model: {model_path} -> {output_path}")

    # Map quantization mode to QuantType
    quant_type_map = {
        "int8": QuantType.QInt8,
        "uint8": QuantType.QUInt8
    }

    quant_type = quant_type_map.get(quantization_mode, QuantType.QInt8)

    # Quantize
    quantize_dynamic(
        model_path,
        output_path,
        weight_type=quant_type
    )

    logger.info(f"Quantized model saved to {output_path}")

    # Compare file sizes
    original_size = Path(model_path).stat().st_size / (1024 * 1024)  # MB
    quantized_size = Path(output_path).stat().st_size / (1024 * 1024)  # MB

    logger.info(
        f"Size reduction: {original_size:.2f} MB -> {quantized_size:.2f} MB "
        f"({(1 - quantized_size/original_size)*100:.1f}% reduction)"
    )


def verify_onnx_model(model_path: str):
    """
    Verify ONNX model validity

    Args:
        model_path: Path to ONNX model
    """
    if not ONNX_AVAILABLE:
        logger.warning("ONNX not available - skipping verification")
        return

    logger.info(f"Verifying ONNX model: {model_path}")

    # Load and check ONNX model
    onnx_model = onnx.load(model_path)
    onnx.checker.check_model(onnx_model)

    logger.info("ONNX model is valid")

    # Test inference
    session = ort.InferenceSession(model_path, providers=['CPUExecutionProvider'])

    # Get input shape
    input_name = session.get_inputs()[0].name
    input_shape = session.get_inputs()[0].shape

    # Replace dynamic dimensions with concrete values
    concrete_shape = [1 if isinstance(dim, str) else dim for dim in input_shape]

    # Create random input
    dummy_input = np.random.randn(*concrete_shape).astype(np.float32)

    # Run inference
    outputs = session.run(None, {input_name: dummy_input})

    logger.info(f"Inference test successful. Output shape: {outputs[0].shape}")


def benchmark_onnx_model(
    model_path: str,
    input_size: tuple = (1, 3, 224, 224),
    num_runs: int = 100
):
    """
    Benchmark ONNX model inference speed

    Args:
        model_path: Path to ONNX model
        input_size: Input tensor size
        num_runs: Number of inference runs

    Returns:
        Benchmark results
    """
    if not ONNX_AVAILABLE:
        raise RuntimeError("ONNX Runtime is required for benchmarking")

    import time

    logger.info(f"Benchmarking ONNX model: {model_path}")

    # Load model
    session = ort.InferenceSession(model_path, providers=['CPUExecutionProvider'])

    # Get input name
    input_name = session.get_inputs()[0].name

    # Create dummy input
    dummy_input = np.random.randn(*input_size).astype(np.float32)

    # Warmup
    for _ in range(10):
        session.run(None, {input_name: dummy_input})

    # Benchmark
    start_time = time.time()

    for _ in range(num_runs):
        session.run(None, {input_name: dummy_input})

    end_time = time.time()

    total_time = (end_time - start_time) * 1000  # ms
    avg_time = total_time / num_runs
    fps = num_runs / (total_time / 1000)

    logger.info(
        f"Benchmark results: "
        f"Avg time: {avg_time:.2f} ms/frame, "
        f"FPS: {fps:.1f}"
    )

    return {
        'avg_time_ms': avg_time,
        'fps': fps,
        'total_time_ms': total_time,
        'num_runs': num_runs
    }


def main():
    """Main export script"""
    parser = argparse.ArgumentParser(description="Export models to ONNX")

    parser.add_argument(
        '--model',
        type=str,
        default='models/pytorch/biological.pth',
        help='Path to PyTorch model weights'
    )

    parser.add_argument(
        '--output',
        type=str,
        default='models/onnx/biological.onnx',
        help='Path to save ONNX model'
    )

    parser.add_argument(
        '--quantize',
        action='store_true',
        help='Quantize model to INT8'
    )

    parser.add_argument(
        '--verify',
        action='store_true',
        help='Verify exported model'
    )

    parser.add_argument(
        '--benchmark',
        action='store_true',
        help='Benchmark inference speed'
    )

    args = parser.parse_args()

    # Create output directory
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)

    # Export to ONNX
    export_biological_model_to_onnx(args.model, args.output)

    # Quantize if requested
    if args.quantize:
        quantized_path = args.output.replace('.onnx', '_quantized.onnx')
        quantize_onnx_model(args.output, quantized_path)

    # Verify if requested
    if args.verify:
        verify_onnx_model(args.output)

    # Benchmark if requested
    if args.benchmark:
        benchmark_onnx_model(args.output)

    logger.info("Export complete!")


if __name__ == "__main__":
    main()
