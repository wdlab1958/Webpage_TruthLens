"""
eval_cross_dataset.py - Cross-dataset Evaluation

Evaluates deepfake detection performance across multiple datasets
to assess generalization capability.
"""

import asyncio
import argparse
from pathlib import Path
from typing import List, Dict, Any
import json
from datetime import datetime
import numpy as np
from loguru import logger
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score


class DatasetLoader:
    """Loads samples from different deepfake datasets"""

    def __init__(self, dataset_path: str, dataset_type: str):
        """
        Initialize Dataset Loader

        Args:
            dataset_path: Path to dataset
            dataset_type: Type of dataset (faceforensics, celebdf, dfdc, custom)
        """
        self.dataset_path = Path(dataset_path)
        self.dataset_type = dataset_type

        logger.info(f"Initialized {dataset_type} dataset loader: {dataset_path}")

    def load_samples(self, max_samples: int = None) -> List[Dict[str, Any]]:
        """
        Load dataset samples

        Args:
            max_samples: Maximum number of samples to load (None = all)

        Returns:
            List of samples with format: [{'path': str, 'label': int, 'metadata': dict}, ...]
        """
        samples = []

        if self.dataset_type == "faceforensics":
            samples = self._load_faceforensics()
        elif self.dataset_type == "celebdf":
            samples = self._load_celebdf()
        elif self.dataset_type == "dfdc":
            samples = self._load_dfdc()
        elif self.dataset_type == "custom":
            samples = self._load_custom()
        else:
            raise ValueError(f"Unknown dataset type: {self.dataset_type}")

        # Limit samples if requested
        if max_samples is not None:
            samples = samples[:max_samples]

        logger.info(f"Loaded {len(samples)} samples from {self.dataset_type}")
        return samples

    def _load_faceforensics(self) -> List[Dict[str, Any]]:
        """Load FaceForensics++ dataset"""
        samples = []

        # Real videos
        real_dir = self.dataset_path / "original_sequences" / "youtube" / "c23" / "videos"
        if real_dir.exists():
            for video_path in real_dir.glob("*.mp4"):
                samples.append({
                    'path': str(video_path),
                    'label': 0,  # Real
                    'metadata': {
                        'dataset': 'faceforensics',
                        'manipulation': 'none'
                    }
                })

        # Fake videos (multiple manipulation types)
        manipulation_types = ["Deepfakes", "Face2Face", "FaceSwap", "NeuralTextures"]

        for manip_type in manipulation_types:
            fake_dir = self.dataset_path / "manipulated_sequences" / manip_type / "c23" / "videos"
            if fake_dir.exists():
                for video_path in fake_dir.glob("*.mp4"):
                    samples.append({
                        'path': str(video_path),
                        'label': 1,  # Fake
                        'metadata': {
                            'dataset': 'faceforensics',
                            'manipulation': manip_type
                        }
                    })

        return samples

    def _load_celebdf(self) -> List[Dict[str, Any]]:
        """Load Celeb-DF dataset"""
        samples = []

        # Celeb-DF structure: Celeb-real/ and Celeb-synthesis/
        real_dir = self.dataset_path / "Celeb-real"
        fake_dir = self.dataset_path / "Celeb-synthesis"

        if real_dir.exists():
            for video_path in real_dir.glob("*.mp4"):
                samples.append({
                    'path': str(video_path),
                    'label': 0,
                    'metadata': {
                        'dataset': 'celebdf',
                        'manipulation': 'none'
                    }
                })

        if fake_dir.exists():
            for video_path in fake_dir.glob("*.mp4"):
                samples.append({
                    'path': str(video_path),
                    'label': 1,
                    'metadata': {
                        'dataset': 'celebdf',
                        'manipulation': 'synthesis'
                    }
                })

        return samples

    def _load_dfdc(self) -> List[Dict[str, Any]]:
        """Load DFDC (Deepfake Detection Challenge) dataset"""
        samples = []

        # DFDC structure: metadata.json with labels
        metadata_file = self.dataset_path / "metadata.json"

        if metadata_file.exists():
            with open(metadata_file, 'r') as f:
                metadata = json.load(f)

            for filename, info in metadata.items():
                video_path = self.dataset_path / filename

                if video_path.exists():
                    label = 1 if info.get('label') == 'FAKE' else 0

                    samples.append({
                        'path': str(video_path),
                        'label': label,
                        'metadata': {
                            'dataset': 'dfdc',
                            'manipulation': info.get('manipulation', 'unknown') if label == 1 else 'none'
                        }
                    })

        return samples

    def _load_custom(self) -> List[Dict[str, Any]]:
        """Load custom dataset"""
        samples = []

        # Assume custom dataset has 'real/' and 'fake/' subdirectories
        real_dir = self.dataset_path / "real"
        fake_dir = self.dataset_path / "fake"

        if real_dir.exists():
            for video_path in real_dir.glob("*.mp4"):
                samples.append({
                    'path': str(video_path),
                    'label': 0,
                    'metadata': {'dataset': 'custom', 'manipulation': 'none'}
                })

        if fake_dir.exists():
            for video_path in fake_dir.glob("*.mp4"):
                samples.append({
                    'path': str(video_path),
                    'label': 1,
                    'metadata': {'dataset': 'custom', 'manipulation': 'unknown'}
                })

        return samples


async def evaluate_on_dataset(
    detector,
    samples: List[Dict[str, Any]],
    dataset_name: str
) -> Dict[str, Any]:
    """
    Evaluate detector on a dataset

    Args:
        detector: DeepFake detector instance
        samples: List of dataset samples
        dataset_name: Name of the dataset

    Returns:
        Evaluation metrics
    """
    logger.info(f"Evaluating on {dataset_name}: {len(samples)} samples")

    true_labels = []
    predicted_labels = []
    predicted_probabilities = []
    results = []

    for i, sample in enumerate(samples):
        try:
            # Run detection
            result = await detector.detect(
                media_path=sample['path'],
                media_type='video'
            )

            # Get prediction
            verdict = result.get('verdict', 'UNCERTAIN')
            fake_prob = result.get('fusion_scores', {}).get('final', 0.5)

            # Convert verdict to binary label
            if verdict == 'FAKE':
                pred_label = 1
            elif verdict == 'REAL':
                pred_label = 0
            else:
                pred_label = 1 if fake_prob > 0.5 else 0

            true_labels.append(sample['label'])
            predicted_labels.append(pred_label)
            predicted_probabilities.append(fake_prob)

            results.append({
                'sample': sample,
                'prediction': {
                    'verdict': verdict,
                    'fake_probability': fake_prob,
                    'predicted_label': pred_label
                },
                'correct': (pred_label == sample['label'])
            })

            # Log progress
            if (i + 1) % 10 == 0:
                logger.info(f"Progress: {i + 1}/{len(samples)}")

        except Exception as e:
            logger.error(f"Failed to process {sample['path']}: {e}")
            # Use default prediction for failed cases
            true_labels.append(sample['label'])
            predicted_labels.append(0)  # Default to real
            predicted_probabilities.append(0.5)

    # Calculate metrics
    accuracy = accuracy_score(true_labels, predicted_labels)
    precision = precision_score(true_labels, predicted_labels, zero_division=0)
    recall = recall_score(true_labels, predicted_labels, zero_division=0)
    f1 = f1_score(true_labels, predicted_labels, zero_division=0)

    # ROC-AUC if we have both classes
    if len(set(true_labels)) > 1:
        try:
            roc_auc = roc_auc_score(true_labels, predicted_probabilities)
        except:
            roc_auc = 0.0
    else:
        roc_auc = 0.0

    metrics = {
        'dataset': dataset_name,
        'num_samples': len(samples),
        'accuracy': float(accuracy),
        'precision': float(precision),
        'recall': float(recall),
        'f1_score': float(f1),
        'roc_auc': float(roc_auc),
        'results': results
    }

    logger.info(
        f"{dataset_name} Results: "
        f"Acc={accuracy:.2%}, Precision={precision:.3f}, Recall={recall:.3f}, "
        f"F1={f1:.3f}, ROC-AUC={roc_auc:.3f}"
    )

    return metrics


async def cross_dataset_evaluation(
    detector,
    datasets: Dict[str, str],
    max_samples_per_dataset: int = None,
    output_file: str = None
):
    """
    Perform cross-dataset evaluation

    Args:
        detector: DeepFake detector instance
        datasets: Dictionary mapping dataset names to paths
        max_samples_per_dataset: Max samples per dataset
        output_file: Path to save results JSON
    """
    logger.info("Starting cross-dataset evaluation")

    all_metrics = {}

    for dataset_name, dataset_info in datasets.items():
        # Load dataset
        loader = DatasetLoader(
            dataset_path=dataset_info['path'],
            dataset_type=dataset_info['type']
        )

        samples = loader.load_samples(max_samples=max_samples_per_dataset)

        if not samples:
            logger.warning(f"No samples found for {dataset_name}, skipping")
            continue

        # Evaluate
        metrics = await evaluate_on_dataset(detector, samples, dataset_name)
        all_metrics[dataset_name] = metrics

    # Calculate average metrics across datasets
    avg_accuracy = np.mean([m['accuracy'] for m in all_metrics.values()])
    avg_f1 = np.mean([m['f1_score'] for m in all_metrics.values()])
    avg_roc_auc = np.mean([m['roc_auc'] for m in all_metrics.values()])

    summary = {
        'evaluation_date': datetime.now().isoformat(),
        'num_datasets': len(all_metrics),
        'average_metrics': {
            'accuracy': float(avg_accuracy),
            'f1_score': float(avg_f1),
            'roc_auc': float(avg_roc_auc)
        },
        'per_dataset_metrics': {
            name: {
                'accuracy': m['accuracy'],
                'precision': m['precision'],
                'recall': m['recall'],
                'f1_score': m['f1_score'],
                'roc_auc': m['roc_auc'],
                'num_samples': m['num_samples']
            }
            for name, m in all_metrics.items()
        }
    }

    logger.info(
        f"\nCross-Dataset Summary:\n"
        f"  Datasets: {len(all_metrics)}\n"
        f"  Avg Accuracy: {avg_accuracy:.2%}\n"
        f"  Avg F1: {avg_f1:.3f}\n"
        f"  Avg ROC-AUC: {avg_roc_auc:.3f}"
    )

    # Save results
    if output_file:
        with open(output_file, 'w') as f:
            json.dump(summary, f, indent=2)
        logger.info(f"Results saved to {output_file}")

    return summary


async def main():
    """Main evaluation script"""
    parser = argparse.ArgumentParser(description="Cross-dataset evaluation")

    parser.add_argument(
        '--datasets',
        type=str,
        required=True,
        help='JSON file with dataset configurations'
    )

    parser.add_argument(
        '--max-samples',
        type=int,
        default=None,
        help='Maximum samples per dataset'
    )

    parser.add_argument(
        '--output',
        type=str,
        default='evaluation_results.json',
        help='Output file for results'
    )

    args = parser.parse_args()

    # Load dataset configurations
    with open(args.datasets, 'r') as f:
        datasets = json.load(f)

    # Initialize detector
    from main import TruthLensDeepfakeDetector
    detector = TruthLensDeepfakeDetector()

    # Run evaluation
    await cross_dataset_evaluation(
        detector=detector,
        datasets=datasets,
        max_samples_per_dataset=args.max_samples,
        output_file=args.output
    )


if __name__ == "__main__":
    asyncio.run(main())
