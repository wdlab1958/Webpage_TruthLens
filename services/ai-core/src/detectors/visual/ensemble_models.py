"""
ensemble_models.py - Model Ensemble for Improved Accuracy

Combines predictions from multiple deepfake detection models.
"""

import asyncio
from typing import List, Dict, Any, Optional
import numpy as np
import cv2
from loguru import logger

try:
    import torch
    import torch.nn as nn
    from torchvision import models, transforms
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    logger.warning("PyTorch not available - ensemble models will be limited")

try:
    import timm
    TIMM_AVAILABLE = True
except ImportError:
    TIMM_AVAILABLE = False
    logger.warning("timm not available - Xception/EfficientNet models will be disabled")


class BaseEnsembleModel:
    """Base class for ensemble models"""

    def __init__(self, model_name: str):
        """
        Initialize base ensemble model

        Args:
            model_name: Name of the model
        """
        self.model_name = model_name
        self.model = None

    async def predict(self, frames: List[np.ndarray]) -> float:
        """
        Predict fake probability

        Args:
            frames: List of video frames

        Returns:
            Fake probability (0-1)
        """
        raise NotImplementedError("Subclasses must implement predict()")


class BiologicalEnsembleModel(BaseEnsembleModel):
    """Biological signal-based model (existing)"""

    def __init__(self):
        super().__init__("biological")
        try:
            from biological_signal_detector import BiologicalSignalDetector
        except ImportError:
            from src.biological_signal_detector import BiologicalSignalDetector
        self.detector = BiologicalSignalDetector()

    async def predict(self, frames: List[np.ndarray]) -> float:
        """Predict using biological signals"""
        try:
            # Analyze eye blinks
            blink_result = self.detector.analyze_eye_blinks(frames, fps=30.0)

            # Calculate fake probability based on blink analysis
            # No blinks or abnormal patterns indicate potential deepfake
            fake_indicators = 0.0
            total_weight = 0.0

            # Check blink rate
            if blink_result.get('blink_count', 0) == 0:
                fake_indicators += 1.0  # No blinks is highly suspicious
                total_weight += 1.0
            elif not blink_result.get('is_rate_normal', True):
                fake_indicators += 0.7
                total_weight += 1.0
            else:
                total_weight += 1.0

            # Check interval normality
            if not blink_result.get('is_interval_normal', True):
                fake_indicators += 0.5
            total_weight += 1.0

            # Check duration normality
            if not blink_result.get('is_duration_normal', True):
                fake_indicators += 0.3
            total_weight += 1.0

            # Check for anomalies
            anomalies = blink_result.get('anomalies', [])
            for anomaly in anomalies:
                severity = anomaly.get('severity', 'LOW')
                if severity == 'CRITICAL':
                    fake_indicators += 1.0
                elif severity == 'HIGH':
                    fake_indicators += 0.7
                elif severity == 'MEDIUM':
                    fake_indicators += 0.4
                total_weight += 1.0

            # Calculate final probability
            if total_weight > 0:
                fake_prob = min(fake_indicators / total_weight, 1.0)
            else:
                fake_prob = 0.5

            return fake_prob

        except Exception as e:
            logger.error(f"Biological model prediction failed: {e}")
            return 0.5


class XceptionEnsembleModel(BaseEnsembleModel):
    """Xception-based model (FaceForensics++ baseline)"""

    def __init__(self, weights_path: Optional[str] = None):
        super().__init__("xception")
        self.device = None
        self.transform = None

        if not TORCH_AVAILABLE:
            logger.warning("PyTorch not available - Xception model disabled")
            return

        if not TIMM_AVAILABLE:
            logger.warning("timm not available - Xception model disabled")
            return

        try:
            # Check CUDA availability and compatibility with actual kernel execution
            self.device = torch.device("cpu")  # Default to CPU
            if torch.cuda.is_available():
                try:
                    # Test if CUDA actually works by running a small operation
                    test_tensor = torch.zeros(1, device="cuda")
                    _ = test_tensor + 1  # Force kernel execution
                    torch.cuda.synchronize()  # Wait for completion
                    del test_tensor
                    self.device = torch.device("cuda")
                except Exception as e:
                    logger.warning(f"CUDA available but not compatible ({e}), using CPU")
                    self.device = torch.device("cpu")

            # Load pretrained Xception from timm
            self.model = timm.create_model('xception', pretrained=True, num_classes=2)

            if weights_path:
                state_dict = torch.load(weights_path, map_location=self.device)
                self.model.load_state_dict(state_dict)
                logger.info(f"Loaded Xception weights from {weights_path}")

            self.model = self.model.to(self.device)
            self.model.eval()

            # Xception input: 299x299, normalized to [0.5, 0.5, 0.5]
            self.transform = transforms.Compose([
                transforms.ToPILImage(),
                transforms.Resize((299, 299)),
                transforms.ToTensor(),
                transforms.Normalize(mean=[0.5, 0.5, 0.5], std=[0.5, 0.5, 0.5])
            ])

            logger.info(f"Xception model loaded on {self.device}")

        except Exception as e:
            logger.error(f"Failed to load Xception model: {e}")
            self.model = None

    async def predict(self, frames: List[np.ndarray]) -> float:
        """Predict using Xception model"""
        if not TORCH_AVAILABLE or not TIMM_AVAILABLE or self.model is None:
            logger.warning("Xception model not available")
            return 0.5

        try:
            # Sample 8 frames evenly
            num_samples = min(8, len(frames))
            indices = np.linspace(0, len(frames) - 1, num_samples, dtype=int)
            sampled_frames = [frames[i] for i in indices]

            probabilities = []

            with torch.no_grad():
                for frame in sampled_frames:
                    # Convert BGR to RGB if needed
                    if len(frame.shape) == 3 and frame.shape[2] == 3:
                        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    else:
                        frame_rgb = frame

                    # Transform and add batch dimension
                    input_tensor = self.transform(frame_rgb).unsqueeze(0).to(self.device)

                    # Forward pass
                    output = self.model(input_tensor)
                    prob = torch.softmax(output, dim=1)
                    fake_prob = prob[0, 1].item()  # Index 1 = fake class
                    probabilities.append(fake_prob)

            # Return average probability
            avg_prob = float(np.mean(probabilities))
            logger.debug(f"Xception prediction: {avg_prob:.4f} (from {len(probabilities)} frames)")
            return avg_prob

        except Exception as e:
            logger.error(f"Xception prediction failed: {e}")
            return 0.5


class EfficientNetEnsembleModel(BaseEnsembleModel):
    """EfficientNet-based model"""

    # Input sizes for different EfficientNet variants
    EFFICIENTNET_SIZES = {
        'b0': 224, 'b1': 240, 'b2': 260, 'b3': 300,
        'b4': 380, 'b5': 456, 'b6': 528, 'b7': 600
    }

    def __init__(self, variant: str = "b4", weights_path: Optional[str] = None):
        super().__init__(f"efficientnet_{variant}")
        self.variant = variant
        self.device = None
        self.transform = None

        if not TORCH_AVAILABLE:
            logger.warning("PyTorch not available - EfficientNet model disabled")
            return

        if not TIMM_AVAILABLE:
            logger.warning("timm not available - EfficientNet model disabled")
            return

        try:
            # Check CUDA availability and compatibility with actual kernel execution
            self.device = torch.device("cpu")  # Default to CPU
            if torch.cuda.is_available():
                try:
                    # Test if CUDA actually works by running a small operation
                    test_tensor = torch.zeros(1, device="cuda")
                    _ = test_tensor + 1  # Force kernel execution
                    torch.cuda.synchronize()  # Wait for completion
                    del test_tensor
                    self.device = torch.device("cuda")
                except Exception as e:
                    logger.warning(f"CUDA available but not compatible ({e}), using CPU")
                    self.device = torch.device("cpu")

            # Load pretrained EfficientNet from timm
            model_name = f'efficientnet_{variant}'
            self.model = timm.create_model(model_name, pretrained=True, num_classes=2)

            if weights_path:
                state_dict = torch.load(weights_path, map_location=self.device)
                self.model.load_state_dict(state_dict)
                logger.info(f"Loaded EfficientNet weights from {weights_path}")

            self.model = self.model.to(self.device)
            self.model.eval()

            # Get input size for the variant
            input_size = self.EFFICIENTNET_SIZES.get(variant, 380)

            # EfficientNet uses ImageNet normalization
            self.transform = transforms.Compose([
                transforms.ToPILImage(),
                transforms.Resize((input_size, input_size)),
                transforms.ToTensor(),
                transforms.Normalize(
                    mean=[0.485, 0.456, 0.406],
                    std=[0.229, 0.224, 0.225]
                )
            ])

            logger.info(f"EfficientNet-{variant.upper()} model loaded on {self.device} (input: {input_size}x{input_size})")

        except Exception as e:
            logger.error(f"Failed to load EfficientNet model: {e}")
            self.model = None

    async def predict(self, frames: List[np.ndarray]) -> float:
        """Predict using EfficientNet model"""
        if not TORCH_AVAILABLE or not TIMM_AVAILABLE or self.model is None:
            logger.warning("EfficientNet model not available")
            return 0.5

        try:
            # Sample 8 frames evenly
            num_samples = min(8, len(frames))
            indices = np.linspace(0, len(frames) - 1, num_samples, dtype=int)
            sampled_frames = [frames[i] for i in indices]

            probabilities = []

            with torch.no_grad():
                for frame in sampled_frames:
                    # Convert BGR to RGB if needed
                    if len(frame.shape) == 3 and frame.shape[2] == 3:
                        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    else:
                        frame_rgb = frame

                    # Transform and add batch dimension
                    input_tensor = self.transform(frame_rgb).unsqueeze(0).to(self.device)

                    # Forward pass
                    output = self.model(input_tensor)
                    prob = torch.softmax(output, dim=1)
                    fake_prob = prob[0, 1].item()  # Index 1 = fake class
                    probabilities.append(fake_prob)

            # Return average probability
            avg_prob = float(np.mean(probabilities))
            logger.debug(f"EfficientNet-{self.variant} prediction: {avg_prob:.4f} (from {len(probabilities)} frames)")
            return avg_prob

        except Exception as e:
            logger.error(f"EfficientNet prediction failed: {e}")
            return 0.5


class EnsembleDetector:
    """앙상블 탐지기 - 여러 모델의 예측을 결합"""

    def __init__(
        self,
        models: Optional[List[BaseEnsembleModel]] = None,
        weights: Optional[List[float]] = None,
        voting_strategy: str = "weighted"
    ):
        """
        Initialize Ensemble Detector

        Args:
            models: List of ensemble models
            weights: Weights for each model (must sum to 1.0)
            voting_strategy: Voting strategy ('weighted', 'majority', 'max', 'min')
        """
        if models is None:
            # Default models - try to load all available models
            self.models = []

            # Always try to add BiologicalEnsembleModel
            try:
                self.models.append(BiologicalEnsembleModel())
            except Exception as e:
                logger.warning(f"Failed to load BiologicalEnsembleModel: {e}")

            # Try to add Xception model
            if TIMM_AVAILABLE and TORCH_AVAILABLE:
                try:
                    xception_model = XceptionEnsembleModel()
                    if xception_model.model is not None:
                        self.models.append(xception_model)
                        logger.info("Xception model added to ensemble")
                except Exception as e:
                    logger.warning(f"Failed to load XceptionEnsembleModel: {e}")

                # Try to add EfficientNet model
                try:
                    efficientnet_model = EfficientNetEnsembleModel()
                    if efficientnet_model.model is not None:
                        self.models.append(efficientnet_model)
                        logger.info("EfficientNet model added to ensemble")
                except Exception as e:
                    logger.warning(f"Failed to load EfficientNetEnsembleModel: {e}")

            if not self.models:
                logger.error("No ensemble models could be loaded!")
                # Add a fallback biological model even if it failed
                self.models = [BiologicalEnsembleModel()]
        else:
            self.models = models

        # Default weights (equal weighting)
        if weights is None:
            self.weights = [1.0 / len(self.models)] * len(self.models)
        else:
            # Normalize weights
            total = sum(weights)
            self.weights = [w / total for w in weights]

        self.voting_strategy = voting_strategy

        logger.info(
            f"Ensemble Detector initialized with {len(self.models)} models "
            f"(strategy: {voting_strategy})"
        )

    async def predict_ensemble(self, frames: List[np.ndarray]) -> Dict[str, Any]:
        """
        Run ensemble prediction

        Args:
            frames: List of video frames

        Returns:
            Ensemble prediction result
        """
        # Run all models in parallel
        tasks = [
            model.predict(frames)
            for model in self.models
        ]

        predictions = await asyncio.gather(*tasks, return_exceptions=True)

        # Filter out exceptions and convert to floats
        valid_predictions = []
        valid_weights = []
        valid_model_names = []

        for i, pred in enumerate(predictions):
            if isinstance(pred, (int, float)) and not isinstance(pred, Exception):
                valid_predictions.append(float(pred))
                valid_weights.append(self.weights[i])
                valid_model_names.append(self.models[i].model_name)
            else:
                logger.warning(f"Model {self.models[i].model_name} failed: {pred}")

        if not valid_predictions:
            logger.error("All ensemble models failed")
            return {
                'fake_probability': 0.5,
                'confidence': 0.0,
                'individual_predictions': {},
                'voting_strategy': self.voting_strategy,
                'status': 'all_failed'
            }

        # Renormalize weights for valid predictions
        total_weight = sum(valid_weights)
        valid_weights = [w / total_weight for w in valid_weights]

        # Calculate ensemble score based on strategy
        if self.voting_strategy == "weighted":
            ensemble_score = np.average(valid_predictions, weights=valid_weights)

        elif self.voting_strategy == "majority":
            # Majority voting (threshold at 0.5)
            votes = [1 if p > 0.5 else 0 for p in valid_predictions]
            ensemble_score = 1.0 if sum(votes) > len(votes) / 2 else 0.0

        elif self.voting_strategy == "max":
            # Most suspicious prediction
            ensemble_score = max(valid_predictions)

        elif self.voting_strategy == "min":
            # Most conservative prediction
            ensemble_score = min(valid_predictions)

        else:
            # Default to weighted average
            ensemble_score = np.average(valid_predictions, weights=valid_weights)

        # Calculate confidence (inverse of standard deviation)
        if len(valid_predictions) > 1:
            std_dev = np.std(valid_predictions)
            confidence = 1.0 - min(std_dev, 1.0)
        else:
            confidence = 0.5  # Low confidence with single model

        # Build individual predictions dict
        individual_predictions = {
            name: pred
            for name, pred in zip(valid_model_names, valid_predictions)
        }

        return {
            'fake_probability': float(ensemble_score),
            'confidence': float(confidence),
            'individual_predictions': individual_predictions,
            'voting_strategy': self.voting_strategy,
            'num_models': len(valid_predictions),
            'status': 'success'
        }

    def add_model(self, model: BaseEnsembleModel, weight: float = 1.0):
        """
        Add a new model to the ensemble

        Args:
            model: Model to add
            weight: Weight for this model
        """
        self.models.append(model)
        self.weights.append(weight)

        # Renormalize weights
        total = sum(self.weights)
        self.weights = [w / total for w in self.weights]

        logger.info(f"Added model {model.model_name} to ensemble")

    def set_weights(self, weights: List[float]):
        """
        Update model weights

        Args:
            weights: New weights (will be normalized)
        """
        if len(weights) != len(self.models):
            raise ValueError(f"Number of weights ({len(weights)}) must match number of models ({len(self.models)})")

        total = sum(weights)
        self.weights = [w / total for w in weights]

        logger.info(f"Updated ensemble weights: {self.weights}")


class DynamicEnsemble:
    """동적 앙상블 - 샘플 특성에 따라 가중치 조정"""

    def __init__(self, base_ensemble: EnsembleDetector):
        """
        Initialize Dynamic Ensemble

        Args:
            base_ensemble: Base ensemble detector
        """
        self.base_ensemble = base_ensemble

        # Historical performance tracking
        self.model_performance_history = {
            model.model_name: []
            for model in base_ensemble.models
        }

    async def predict_adaptive(
        self,
        frames: List[np.ndarray],
        true_label: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Predict with adaptive weighting based on historical performance

        Args:
            frames: List of video frames
            true_label: Optional true label (for online learning)

        Returns:
            Ensemble prediction result
        """
        # Get base ensemble prediction
        result = await self.base_ensemble.predict_ensemble(frames)

        # If true label is provided, update performance history
        if true_label is not None:
            self._update_performance(
                result['individual_predictions'],
                true_label
            )

            # Recompute weights based on performance
            new_weights = self._compute_adaptive_weights()
            self.base_ensemble.set_weights(new_weights)

        result['adaptive'] = True
        return result

    def _update_performance(
        self,
        predictions: Dict[str, float],
        true_label: int
    ):
        """Update performance history for each model"""
        for model_name, pred in predictions.items():
            # Binary accuracy
            pred_label = 1 if pred > 0.5 else 0
            accuracy = 1.0 if pred_label == true_label else 0.0

            self.model_performance_history[model_name].append(accuracy)

            # Keep only recent history (last 100 samples)
            if len(self.model_performance_history[model_name]) > 100:
                self.model_performance_history[model_name].pop(0)

    def _compute_adaptive_weights(self) -> List[float]:
        """Compute adaptive weights based on recent performance"""
        weights = []

        for model in self.base_ensemble.models:
            history = self.model_performance_history.get(model.model_name, [])

            if history:
                # Weight = recent accuracy
                recent_accuracy = np.mean(history[-20:])  # Last 20 samples
                weights.append(max(recent_accuracy, 0.1))  # Minimum weight of 0.1
            else:
                weights.append(1.0)  # Default weight

        return weights
