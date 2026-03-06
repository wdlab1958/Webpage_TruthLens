"""
few_shot_learner.py - Few-shot Learning for Novel Deepfake Types

Enables quick adaptation to new deepfake techniques with minimal samples
using Prototypical Networks and meta-learning approaches.
"""

from typing import List, Tuple, Dict, Any, Optional
import numpy as np
from loguru import logger

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    logger.warning("PyTorch not available - few-shot learning disabled")


class PrototypicalNetwork(nn.Module):
    """Prototypical Network for few-shot classification"""

    def __init__(self, embedding_dim: int = 512):
        """
        Initialize Prototypical Network

        Args:
            embedding_dim: Dimension of embedding space
        """
        super().__init__()

        if not TORCH_AVAILABLE:
            raise RuntimeError("PyTorch is required for PrototypicalNetwork")

        # Simple CNN encoder
        self.encoder = nn.Sequential(
            nn.Conv2d(3, 64, 3, padding=1),
            nn.BatchNorm2d(64),
            nn.ReLU(),
            nn.MaxPool2d(2),

            nn.Conv2d(64, 128, 3, padding=1),
            nn.BatchNorm2d(128),
            nn.ReLU(),
            nn.MaxPool2d(2),

            nn.Conv2d(128, 256, 3, padding=1),
            nn.BatchNorm2d(256),
            nn.ReLU(),
            nn.MaxPool2d(2),

            nn.Conv2d(256, embedding_dim, 3, padding=1),
            nn.BatchNorm2d(embedding_dim),
            nn.ReLU(),
            nn.AdaptiveAvgPool2d(1)
        )

    def forward(self, x):
        """
        Forward pass

        Args:
            x: Input images (B, C, H, W)

        Returns:
            Embeddings (B, embedding_dim)
        """
        embeddings = self.encoder(x)
        embeddings = embeddings.view(embeddings.size(0), -1)
        return embeddings


class FewShotLearner:
    """Few-shot 학습기 (Prototypical Networks 기반)"""

    def __init__(
        self,
        base_model: Optional[nn.Module] = None,
        embedding_dim: int = 512,
        device: str = "cpu"
    ):
        """
        Initialize Few-shot Learner

        Args:
            base_model: Base feature extraction model (None = use built-in)
            embedding_dim: Dimension of embedding space
            device: Device for computation ('cpu' or 'cuda')
        """
        if not TORCH_AVAILABLE:
            raise RuntimeError("PyTorch is required for FewShotLearner")

        self.device = device

        # Feature extractor
        if base_model is None:
            self.base_model = PrototypicalNetwork(embedding_dim)
        else:
            self.base_model = base_model

        self.base_model.to(device)
        self.base_model.eval()

        # Prototypes (class centers in embedding space)
        self.prototypes: Dict[str, np.ndarray] = {}

        # Sample storage for re-computation
        self.support_samples: Dict[str, List[np.ndarray]] = {}

        logger.info(f"Few-shot Learner initialized (device: {device})")

    def extract_features(self, image: np.ndarray) -> np.ndarray:
        """
        Extract feature embedding from image

        Args:
            image: Input image (H, W, C) in range [0, 255]

        Returns:
            Feature embedding (embedding_dim,)
        """
        # Preprocess image
        image_tensor = self._preprocess_image(image)

        # Extract features
        with torch.no_grad():
            embedding = self.base_model(image_tensor)
            embedding = embedding.cpu().numpy().flatten()

        return embedding

    def learn_from_samples(
        self,
        samples: List[Tuple[np.ndarray, str]],
        update_prototypes: bool = True
    ):
        """
        Learn from N-way K-shot samples

        Args:
            samples: List of (image, label) tuples
            update_prototypes: Whether to update or replace prototypes
        """
        # Group samples by class
        class_samples = {}
        for image, label in samples:
            if label not in class_samples:
                class_samples[label] = []
            class_samples[label].append(image)

        # Extract embeddings and compute prototypes for each class
        for label, images in class_samples.items():
            embeddings = []

            for img in images:
                embedding = self.extract_features(img)
                embeddings.append(embedding)

            # Compute prototype (class center)
            prototype = np.mean(embeddings, axis=0)

            # Update or replace
            if update_prototypes and label in self.prototypes:
                # Moving average with existing prototype
                old_prototype = self.prototypes[label]
                alpha = 0.7  # Weight for new prototype
                self.prototypes[label] = alpha * prototype + (1 - alpha) * old_prototype
            else:
                self.prototypes[label] = prototype

            # Store samples for potential re-computation
            if label not in self.support_samples:
                self.support_samples[label] = []
            self.support_samples[label].extend(images)

            # Limit stored samples to prevent memory issues
            if len(self.support_samples[label]) > 50:
                self.support_samples[label] = self.support_samples[label][-50:]

        logger.info(
            f"Learned from {len(samples)} samples across {len(class_samples)} classes. "
            f"Total classes: {len(self.prototypes)}"
        )

    def predict(
        self,
        image: np.ndarray,
        return_distances: bool = False
    ) -> str:
        """
        Predict class for a new image using nearest prototype

        Args:
            image: Input image
            return_distances: Whether to return distances to all prototypes

        Returns:
            Predicted class label (or dict if return_distances=True)
        """
        if not self.prototypes:
            raise RuntimeError("No prototypes learned yet. Call learn_from_samples() first.")

        # Extract embedding
        embedding = self.extract_features(image)

        # Calculate distances to all prototypes
        distances = {}
        for label, prototype in self.prototypes.items():
            # Euclidean distance
            dist = np.linalg.norm(embedding - prototype)
            distances[label] = float(dist)

        # Find nearest prototype
        predicted_label = min(distances, key=distances.get)

        if return_distances:
            return {
                'predicted_label': predicted_label,
                'distances': distances,
                'confidence': self._calculate_confidence(distances)
            }
        else:
            return predicted_label

    def predict_fake_probability(self, image: np.ndarray) -> float:
        """
        Predict fake probability assuming binary classification

        Args:
            image: Input image

        Returns:
            Fake probability (0-1)
        """
        if 'fake' not in self.prototypes or 'real' not in self.prototypes:
            logger.warning("Binary prototypes (fake/real) not found, returning 0.5")
            return 0.5

        result = self.predict(image, return_distances=True)
        distances = result['distances']

        # Convert distances to probabilities using softmax
        fake_dist = distances.get('fake', 1.0)
        real_dist = distances.get('real', 1.0)

        # Smaller distance = higher probability (invert distances)
        fake_score = 1.0 / (fake_dist + 1e-6)
        real_score = 1.0 / (real_dist + 1e-6)

        # Normalize
        total = fake_score + real_score
        fake_probability = fake_score / total

        return fake_probability

    def _calculate_confidence(self, distances: Dict[str, float]) -> float:
        """
        Calculate prediction confidence based on distance separation

        Args:
            distances: Distances to all prototypes

        Returns:
            Confidence score (0-1)
        """
        sorted_distances = sorted(distances.values())

        if len(sorted_distances) < 2:
            return 0.5  # Low confidence with single class

        # Confidence = (distance to 2nd closest - distance to closest) / distance to 2nd closest
        closest = sorted_distances[0]
        second_closest = sorted_distances[1]

        if second_closest > 0:
            confidence = (second_closest - closest) / second_closest
        else:
            confidence = 0.0

        return float(np.clip(confidence, 0.0, 1.0))

    def _preprocess_image(self, image: np.ndarray) -> torch.Tensor:
        """
        Preprocess image for model input

        Args:
            image: Input image (H, W, C) in range [0, 255]

        Returns:
            Preprocessed tensor (1, C, H, W)
        """
        import cv2

        # Resize to 224x224
        image = cv2.resize(image, (224, 224))

        # Convert to RGB if needed
        if len(image.shape) == 2:
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2RGB)
        elif image.shape[2] == 4:
            image = cv2.cvtColor(image, cv2.COLOR_BGRA2RGB)
        elif image.shape[2] == 3:
            image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

        # Normalize to [0, 1]
        image = image.astype(np.float32) / 255.0

        # Transpose to (C, H, W)
        image = np.transpose(image, (2, 0, 1))

        # Convert to tensor and add batch dimension
        tensor = torch.from_numpy(image).unsqueeze(0)
        tensor = tensor.to(self.device)

        return tensor

    def save_prototypes(self, filepath: str):
        """
        Save learned prototypes to file

        Args:
            filepath: Path to save prototypes
        """
        data = {
            'prototypes': self.prototypes,
            'support_samples_count': {
                label: len(samples)
                for label, samples in self.support_samples.items()
            }
        }

        np.save(filepath, data)
        logger.info(f"Prototypes saved to {filepath}")

    def load_prototypes(self, filepath: str):
        """
        Load prototypes from file

        Args:
            filepath: Path to load prototypes from
        """
        data = np.load(filepath, allow_pickle=True).item()
        self.prototypes = data['prototypes']

        logger.info(
            f"Loaded {len(self.prototypes)} prototypes from {filepath}: "
            f"{list(self.prototypes.keys())}"
        )


class MAMLAdapter:
    """
    Model-Agnostic Meta-Learning (MAML) adapter for rapid fine-tuning.

    Enables fast adaptation to new deepfake types with just 1-5 gradient
    steps on a small support set (Finn et al., 2017).
    """

    def __init__(
        self,
        model: nn.Module,
        inner_lr: float = 0.01,
        inner_steps: int = 5,
        device: str = "cpu",
    ):
        if not TORCH_AVAILABLE:
            raise RuntimeError("PyTorch is required for MAMLAdapter")

        self.model = model
        self.inner_lr = inner_lr
        self.inner_steps = inner_steps
        self.device = device
        logger.info(f"MAML adapter initialized (lr={inner_lr}, steps={inner_steps})")

    def adapt(
        self,
        support_images: List[np.ndarray],
        support_labels: List[int],
    ) -> nn.Module:
        """
        Fast-adapt model to a new task using support set.

        Args:
            support_images: List of support set images
            support_labels: List of corresponding labels (0=real, 1=fake)

        Returns:
            Adapted model copy
        """
        import copy

        adapted_model = copy.deepcopy(self.model)
        adapted_model.train()

        optimizer = torch.optim.SGD(adapted_model.parameters(), lr=self.inner_lr)
        criterion = nn.CrossEntropyLoss()

        # Prepare support tensors
        support_x = torch.stack([
            self._preprocess(img) for img in support_images
        ]).to(self.device)
        support_y = torch.tensor(support_labels, dtype=torch.long).to(self.device)

        # Inner loop: few gradient steps
        for step in range(self.inner_steps):
            optimizer.zero_grad()
            embeddings = adapted_model(support_x)
            # Simple linear classifier on embeddings
            logits = self._compute_logits(embeddings, support_x, support_y)
            loss = criterion(logits, support_y)
            loss.backward()
            optimizer.step()

        adapted_model.eval()
        return adapted_model

    def _compute_logits(self, embeddings, support_x, support_y):
        """Compute class logits via prototype comparison."""
        classes = torch.unique(support_y)
        prototypes = []
        for c in classes:
            mask = support_y == c
            prototypes.append(embeddings[mask].mean(dim=0))
        prototypes = torch.stack(prototypes)

        # Negative squared distance as logits
        dists = torch.cdist(embeddings, prototypes.unsqueeze(0)).squeeze(0)
        return -dists

    def _preprocess(self, image: np.ndarray) -> torch.Tensor:
        import cv2
        image = cv2.resize(image, (224, 224))
        if len(image.shape) == 2:
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2RGB)
        elif image.shape[2] == 3:
            image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        image = image.astype(np.float32) / 255.0
        return torch.from_numpy(np.transpose(image, (2, 0, 1)))


class ZeroShotCLIPDetector:
    """
    Zero-shot deepfake detection using CLIP (Contrastive Language-Image Pre-training).

    Uses natural language descriptions to classify images without any training samples.
    """

    # Prompt templates for zero-shot classification
    PROMPTS = {
        'real': [
            "a real photograph of a person",
            "an authentic unedited photo",
            "a genuine photograph taken by a camera",
            "a natural unmanipulated image of a face",
        ],
        'fake': [
            "a deepfake image of a person",
            "an AI-generated face",
            "a digitally manipulated photograph",
            "a synthetic face created by artificial intelligence",
            "a GAN-generated image",
        ],
    }

    def __init__(self, model_name: str = "ViT-B/32", device: str = "cpu"):
        self.device = device
        self.clip_available = False
        self._model = None
        self._preprocess = None
        self._tokenize = None

        try:
            import clip
            self._model, self._preprocess = clip.load(model_name, device=device)
            self._tokenize = clip.tokenize
            self.clip_available = True
            logger.info(f"CLIP loaded: {model_name}")
        except ImportError:
            logger.warning("CLIP not available - zero-shot detection disabled")

    def predict(self, image: np.ndarray) -> Dict[str, Any]:
        """
        Zero-shot prediction using CLIP.

        Args:
            image: Input image (H, W, C) BGR format

        Returns:
            Prediction result with real/fake probabilities
        """
        if not self.clip_available:
            return {'verdict': 'UNCERTAIN', 'confidence': 0.0, 'clip_available': False}

        try:
            from PIL import Image as PILImage
            import cv2

            # Convert BGR to RGB PIL
            rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            pil_image = PILImage.fromarray(rgb)

            image_input = self._preprocess(pil_image).unsqueeze(0).to(self.device)

            # Encode text prompts
            real_texts = self._tokenize(self.PROMPTS['real']).to(self.device)
            fake_texts = self._tokenize(self.PROMPTS['fake']).to(self.device)

            with torch.no_grad():
                image_features = self._model.encode_image(image_input)
                real_features = self._model.encode_text(real_texts)
                fake_features = self._model.encode_text(fake_texts)

                # Normalize
                image_features = image_features / image_features.norm(dim=-1, keepdim=True)
                real_features = real_features / real_features.norm(dim=-1, keepdim=True)
                fake_features = fake_features / fake_features.norm(dim=-1, keepdim=True)

                # Cosine similarity
                real_sim = (image_features @ real_features.T).mean().item()
                fake_sim = (image_features @ fake_features.T).mean().item()

            # Softmax over similarities
            total = np.exp(real_sim * 100) + np.exp(fake_sim * 100)
            real_prob = np.exp(real_sim * 100) / total
            fake_prob = np.exp(fake_sim * 100) / total

            verdict = 'REAL' if real_prob > fake_prob else 'FAKE'
            confidence = max(real_prob, fake_prob)

            return {
                'verdict': verdict,
                'confidence': float(confidence),
                'real_probability': float(real_prob),
                'fake_probability': float(fake_prob),
                'real_similarity': float(real_sim),
                'fake_similarity': float(fake_sim),
            }

        except Exception as e:
            logger.error(f"CLIP zero-shot prediction failed: {e}")
            return {'verdict': 'UNCERTAIN', 'confidence': 0.0, 'error': str(e)}


class OnlineMetaLearner:
    """온라인 메타 학습기 - 지속적으로 새로운 샘플로 학습"""

    def __init__(self, few_shot_learner: FewShotLearner):
        """
        Initialize Online Meta Learner

        Args:
            few_shot_learner: Base few-shot learner
        """
        self.learner = few_shot_learner

        # Buffer for new samples
        self.sample_buffer: List[Tuple[np.ndarray, str]] = []
        self.buffer_size = 100

        logger.info("Online Meta Learner initialized")

    def add_sample(
        self,
        image: np.ndarray,
        label: str,
        auto_update_threshold: int = 5
    ):
        """
        Add a new sample to the buffer

        Args:
            image: Input image
            label: True label
            auto_update_threshold: Update prototypes after this many samples
        """
        self.sample_buffer.append((image, label))

        # Limit buffer size
        if len(self.sample_buffer) > self.buffer_size:
            self.sample_buffer.pop(0)

        # Auto-update if threshold reached
        if len(self.sample_buffer) >= auto_update_threshold:
            self.update_prototypes()

    def update_prototypes(self):
        """Update prototypes using buffered samples"""
        if not self.sample_buffer:
            logger.warning("No samples in buffer to update prototypes")
            return

        # Learn from buffer samples (with update mode)
        self.learner.learn_from_samples(
            self.sample_buffer,
            update_prototypes=True
        )

        logger.info(f"Updated prototypes using {len(self.sample_buffer)} samples")

        # Clear buffer after update
        self.sample_buffer = []

    def evaluate_and_adapt(
        self,
        test_samples: List[Tuple[np.ndarray, str]]
    ) -> Dict[str, Any]:
        """
        Evaluate on test samples and adapt

        Args:
            test_samples: List of (image, label) test samples

        Returns:
            Evaluation metrics
        """
        correct = 0
        total = len(test_samples)

        for image, true_label in test_samples:
            predicted_label = self.learner.predict(image)

            if predicted_label == true_label:
                correct += 1
            else:
                # Add misclassified sample to buffer for learning
                self.add_sample(image, true_label, auto_update_threshold=10)

        accuracy = correct / total if total > 0 else 0.0

        return {
            'accuracy': accuracy,
            'correct': correct,
            'total': total,
            'buffer_size': len(self.sample_buffer)
        }
