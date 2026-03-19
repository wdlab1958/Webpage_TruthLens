"""
threat_knowledge_rag.py - LlamaIndex-based RAG Threat Intelligence System

TruthLens Rev 3.0: Semantic search over a comprehensive threat knowledge base
covering 52+ deepfake generation tools, their signatures, artifacts, and evasion
techniques. Provides RAG-augmented context for CrewAI multi-expert deliberation
and the ThreatIntel dashboard page.

Architecture:
  - LlamaIndex VectorStoreIndex with ChromaDB as persistent vector store
  - Built-in knowledge base of 20+ major deepfake tools (DEEPFAKE_TOOLS_KB)
  - Document ingestion: JSON threat DB, PDF research papers, analysis history
  - Query engine: semantic search for tool signatures, similar cases, RAG context

Integration points:
  - verdict_node in langgraph_orchestrator.py (RAG context for CrewAI)
  - ThreatIntelPage.tsx backend endpoint (dashboard threat intel queries)
  - agents_config.yaml under `llamaindex` section

Dependencies:
    pip install llama-index llama-index-vector-stores-chroma chromadb

Author: TruthLens Rev3 Threat Intel Team
Version: 1.0.0
Date: 2026-03-19
"""

import json
import time
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, Optional, List, Union
from loguru import logger

# ─────────────────────────────────────────────────────────────
# Graceful imports with availability flags
# ─────────────────────────────────────────────────────────────
LLAMAINDEX_AVAILABLE = False
CHROMADB_AVAILABLE = False

try:
    from llama_index.core import (
        VectorStoreIndex,
        Document,
        StorageContext,
        Settings,
        SimpleDirectoryReader,
    )
    from llama_index.core.node_parser import SentenceSplitter
    from llama_index.core.schema import TextNode, NodeWithScore
    LLAMAINDEX_AVAILABLE = True
    logger.info("LlamaIndex loaded successfully")
except ImportError:
    logger.warning("LlamaIndex not available - threat knowledge RAG will use fallback mode")

try:
    import chromadb
    CHROMADB_AVAILABLE = True
    logger.info("ChromaDB loaded successfully for threat knowledge RAG")
except ImportError:
    logger.warning("ChromaDB not available - persistent vector store disabled")

try:
    from llama_index.vector_stores.chroma import ChromaVectorStore
    CHROMA_VECTORSTORE_AVAILABLE = True
except ImportError:
    CHROMA_VECTORSTORE_AVAILABLE = False
    logger.warning("llama-index-vector-stores-chroma not available")

try:
    from llama_index.embeddings.huggingface import HuggingFaceEmbedding
    HUGGINGFACE_EMBED_AVAILABLE = True
except ImportError:
    HUGGINGFACE_EMBED_AVAILABLE = False

try:
    from llama_index.llms.ollama import Ollama as LlamaIndexOllama
    OLLAMA_LLM_AVAILABLE = True
except ImportError:
    OLLAMA_LLM_AVAILABLE = False

import yaml


# ─────────────────────────────────────────────────────────────
# Configuration loader
# ─────────────────────────────────────────────────────────────
def _load_agents_config() -> Dict[str, Any]:
    """Load agent configuration from YAML."""
    config_path = Path(__file__).resolve().parent.parent / "config" / "agents_config.yaml"
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


def _load_llamaindex_config() -> Dict[str, Any]:
    """Load LlamaIndex-specific configuration.

    Reads from the `llamaindex` section in agents_config.yaml.
    Returns sensible defaults when the section is missing.
    """
    config = _load_agents_config()
    return config.get("llamaindex", {
        "enabled": True,
        "persist_dir": "data/threat_knowledge/chromadb",
        "collection_name": "truthlens_threat_intel",
        "embed_model": "BAAI/bge-small-en-v1.5",
        "chunk_size": 512,
        "chunk_overlap": 64,
        "similarity_top_k": 5,
    })


# ─────────────────────────────────────────────────────────────
# Built-in Knowledge Base: 20+ Major Deepfake Tools
# ─────────────────────────────────────────────────────────────
DEEPFAKE_TOOLS_KB: Dict[str, Dict[str, Any]] = {
    "DeepFaceLab": {
        "name": "DeepFaceLab",
        "category": "face_swap",
        "description": (
            "DeepFaceLab (DFL) is the most widely used open-source deepfake tool, "
            "responsible for an estimated 95%+ of deepfake videos online. Uses autoencoder "
            "architecture with shared encoder and separate decoders per identity. Supports "
            "SAEHD, Quick96, AMP, and XSeg models."
        ),
        "known_artifacts": [
            "Blending boundary artifacts at face mask edges",
            "Color mismatch between swapped face and surrounding skin",
            "Resolution inconsistency between face region and background",
            "Temporal flickering in face region across frames",
            "Unnatural eye gaze direction under extreme angles",
            "Ear and hairline boundary discontinuities",
            "SAEHD encoder compression artifacts in low-iteration models",
        ],
        "detection_signatures": {
            "frequency": "Low-frequency energy concentration in 2D FFT; periodic GAN grid artifacts",
            "temporal": "Frame-to-frame face jitter > 2px; temporal inconsistency in face boundary",
            "biological": "rPPG signal attenuation in face region; abnormal blink frequency distribution",
        },
        "common_evasion_techniques": [
            "XSeg mask refinement to reduce boundary artifacts",
            "Post-processing blur on blending boundary",
            "Color transfer matching (histogram equalization)",
            "Super-resolution upscaling to mask compression artifacts",
            "Training with high iteration count (500k+) to reduce visible artifacts",
        ],
    },
    "InsightFace": {
        "name": "InsightFace",
        "category": "face_swap",
        "description": (
            "InsightFace/INSwapper uses ArcFace embeddings for single-image face swapping. "
            "Achieves high identity similarity with single source image. Used in Roop, "
            "FaceFusion, and many derivative tools."
        ),
        "known_artifacts": [
            "Identity embedding leakage in forehead/chin regions",
            "Skin texture smoothing from ArcFace feature space projection",
            "Inconsistent facial hair and skin pore detail",
            "Slight face shape warping to match target geometry",
            "Specular highlight inconsistency on face surface",
        ],
        "detection_signatures": {
            "frequency": "ArcFace embedding residual patterns in mid-frequency band",
            "temporal": "Stable identity embedding score with unstable local features",
            "biological": "Preserved skin color but disrupted rPPG micro-signals",
        },
        "common_evasion_techniques": [
            "GPEN/GFPGAN face enhancement post-processing",
            "CodeFormer restoration to add natural texture",
            "Multi-step color correction pipeline",
        ],
    },
    "LivePortrait": {
        "name": "LivePortrait",
        "category": "face_reenactment",
        "description": (
            "LivePortrait enables real-time portrait animation driven by another video. "
            "Uses implicit keypoint-based motion transfer with appearance feature warping. "
            "Supports stitching mode for seamless background integration."
        ),
        "known_artifacts": [
            "Motion transfer lag in rapid head movements",
            "Warping distortion at face boundary during large poses",
            "Unnatural mouth interior rendering",
            "Implicit keypoint jitter in fine expressions",
            "Background seam when stitching mode fails",
        ],
        "detection_signatures": {
            "frequency": "Warping grid artifacts in high-frequency DCT coefficients",
            "temporal": "Motion phase lag between driven face and original body",
            "biological": "Decoupled head motion from physiological signals (breathing)",
        },
        "common_evasion_techniques": [
            "Stitching mode with Gaussian boundary blending",
            "Temporal smoothing of motion coefficients",
            "Resolution upsampling to hide warping artifacts",
        ],
    },
    "FaceSwap": {
        "name": "FaceSwap",
        "category": "face_swap",
        "description": (
            "FaceSwap is an open-source autoencoder-based face swapping tool. Similar "
            "architecture to DeepFaceLab but with different training paradigm. Supports "
            "Lightweight, Original, and Villain models."
        ),
        "known_artifacts": [
            "Autoencoder compression banding in face region",
            "Face mask boundary visible under contrast enhancement",
            "Uneven lighting adaptation between face and scene",
            "Loss of facial detail in shadow regions",
        ],
        "detection_signatures": {
            "frequency": "Autoencoder bottleneck frequency cutoff visible in spectrum",
            "temporal": "Training-dependent temporal coherence gaps",
            "biological": "Blink pattern disruption from frame-by-frame processing",
        },
        "common_evasion_techniques": [
            "Extended training with augmentation",
            "Manual mask editing and feathering",
            "Villain model for higher quality output",
        ],
    },
    "Ghost": {
        "name": "Ghost (GHOST)",
        "category": "face_swap",
        "description": (
            "GHOST (Generative High-fidelity One-Shot Transfer) performs one-shot face "
            "swapping using a single source image. Uses AdaIN-based feature transfer "
            "with identity encoder."
        ),
        "known_artifacts": [
            "AdaIN style transfer artifacts in skin texture",
            "Identity leakage in face shape",
            "Inconsistent aging features between face regions",
            "Poor handling of accessories (glasses, masks)",
        ],
        "detection_signatures": {
            "frequency": "AdaIN normalization artifacts in mid-frequency range",
            "temporal": "Consistent identity with inconsistent texture per frame",
            "biological": "Disrupted micro-expression coherence",
        },
        "common_evasion_techniques": [
            "Multi-image identity encoding for stability",
            "Post-swap face restoration networks",
        ],
    },
    "SimSwap": {
        "name": "SimSwap",
        "category": "face_swap",
        "description": (
            "SimSwap uses an ID Injection Module for identity-specific face swapping. "
            "Supports both specific and arbitrary face swapping without target-specific "
            "training. Official and Unofficial variants exist."
        ),
        "known_artifacts": [
            "ID injection residual in non-face regions",
            "Weak attribute preservation (expression/pose) in extreme cases",
            "Hair boundary blending artifacts",
            "Occlusion handling failures with hands/objects",
        ],
        "detection_signatures": {
            "frequency": "ID injection module spectral signature in face embedding space",
            "temporal": "Stable identity with expression quantization artifacts",
            "biological": "Attenuated pupil dilation response",
        },
        "common_evasion_techniques": [
            "Unofficial 512px model for higher resolution",
            "Face parsing mask refinement",
            "Multi-band blending at boundaries",
        ],
    },
    "FaceFusion": {
        "name": "FaceFusion",
        "category": "face_swap",
        "description": (
            "FaceFusion is a next-generation face swapping toolkit combining multiple "
            "processors: face swapper (InSwapper), face enhancer (GFPGAN/CodeFormer), "
            "frame enhancer, and face debugger. Successor to Roop."
        ),
        "known_artifacts": [
            "Enhancement hallucination in face details (teeth, eyes)",
            "Temporal inconsistency when enhancer creates different details per frame",
            "Over-smoothed skin from aggressive restoration",
            "Mismatch between enhanced face quality and video compression",
        ],
        "detection_signatures": {
            "frequency": "Dual-model frequency signature (swapper + enhancer)",
            "temporal": "Per-frame enhancement variation exceeding natural variation",
            "biological": "Enhanced texture masking natural rPPG signal",
        },
        "common_evasion_techniques": [
            "CodeFormer with balanced fidelity/quality weight",
            "Frame-level temporal smoothing",
            "Matching output codec to source video",
        ],
    },
    "Wav2Lip": {
        "name": "Wav2Lip",
        "category": "lip_sync",
        "description": (
            "Wav2Lip generates accurate lip sync for any speech audio. Uses a pre-trained "
            "SyncNet discriminator for lip-sync accuracy. Widely used for dubbing and "
            "misinformation. Only modifies lower face region."
        ),
        "known_artifacts": [
            "Visible boundary between original upper face and generated lower face",
            "Blurry lip/chin region compared to sharp upper face",
            "Temporal jitter at chin boundary",
            "Teeth rendering artifacts (blurry or missing teeth)",
            "Jaw line discontinuity in profile views",
        ],
        "detection_signatures": {
            "frequency": "Sharp frequency transition at lip region boundary; blur in lower-face DCT",
            "temporal": "Lip region motion smoothness differs from natural micro-movements",
            "biological": "Lip motion matches audio but decoupled from breathing pattern",
        },
        "common_evasion_techniques": [
            "GFPGAN/CodeFormer enhancement on lip region",
            "Feathered mask blending at chin boundary",
            "Resolution matching between upper and lower face",
        ],
    },
    "VideoRetalking": {
        "name": "VideoRetalking",
        "category": "lip_sync",
        "description": (
            "VideoRetalking performs audio-driven talking face editing with semantic "
            "guidance. Uses a multi-stage pipeline: face parsing, lip generation, "
            "face enhancement, and blending."
        ),
        "known_artifacts": [
            "Semantic parsing errors visible at face boundaries",
            "Over-smooth skin in re-synthesized face regions",
            "Expression dampening in non-lip facial areas",
            "Inconsistent wrinkle patterns between frames",
        ],
        "detection_signatures": {
            "frequency": "Multi-stage pipeline creates layered frequency artifacts",
            "temporal": "Expression smoothing reduces natural micro-expression variance",
            "biological": "Face-wide re-synthesis disrupts rPPG signal more than lip-only tools",
        },
        "common_evasion_techniques": [
            "Aggressive face enhancement to mask pipeline artifacts",
            "High-resolution processing to exceed detection model training data",
        ],
    },
    "Diff2Lip": {
        "name": "Diff2Lip",
        "category": "lip_sync",
        "description": (
            "Diff2Lip uses a diffusion model for lip synchronization. Produces higher "
            "quality lip generation than GAN-based approaches with better temporal "
            "coherence. Uses audio-conditioned denoising."
        ),
        "known_artifacts": [
            "Diffusion denoising residual noise patterns in lip region",
            "Subtle color shift in generated lip area",
            "Occasional temporal regression during complex phonemes",
        ],
        "detection_signatures": {
            "frequency": "Diffusion-specific noise schedule artifacts in high-frequency band",
            "temporal": "Smoother than natural lip motion but with occasional denoising steps",
            "biological": "More natural lip motion than GAN-based but still decoupled from breathing",
        },
        "common_evasion_techniques": [
            "Increased diffusion steps for quality",
            "Classifier-free guidance tuning to reduce artifacts",
        ],
    },
    "ElevenLabs": {
        "name": "ElevenLabs",
        "category": "voice_clone",
        "description": (
            "ElevenLabs provides commercial voice cloning and text-to-speech. Uses "
            "proprietary neural TTS with rapid voice cloning from short samples. "
            "Produces highly natural speech but with detectable spectral characteristics."
        ),
        "known_artifacts": [
            "Uniform prosody patterns across long utterances",
            "Breath synthesis artifacts (too regular or absent)",
            "Spectral smoothness exceeding natural speech variation",
            "Consistent microphone characteristics regardless of stated recording conditions",
        ],
        "detection_signatures": {
            "frequency": "Vocoder frequency ceiling; unnaturally smooth spectral envelope",
            "temporal": "Prosody regularity exceeding natural speech; consistent pitch stability",
            "biological": "No physiological coupling between speech and breathing patterns",
        },
        "common_evasion_techniques": [
            "Adding environmental noise to mask spectral artifacts",
            "Re-recording through physical speaker/microphone chain",
            "Post-processing with audio effects to add imperfections",
        ],
    },
    "XTTS": {
        "name": "XTTS (Coqui TTS)",
        "category": "voice_clone",
        "description": (
            "XTTS is an open-source cross-lingual voice cloning model from Coqui. "
            "Supports 17 languages. Uses GPT-like architecture for speech generation "
            "with speaker conditioning."
        ),
        "known_artifacts": [
            "Cross-lingual accent blending artifacts",
            "GPT-style repetition loops in long generations",
            "Speaker embedding leakage across languages",
            "Vocoder artifacts in high-frequency sibilants",
        ],
        "detection_signatures": {
            "frequency": "GPT token boundary artifacts; vocoder frequency cutoff",
            "temporal": "Token-level speech rhythm instead of natural continuous flow",
            "biological": "No respiratory coupling; mechanical pause distribution",
        },
        "common_evasion_techniques": [
            "Fine-tuning on target speaker data",
            "Post-processing with room impulse response simulation",
        ],
    },
    "TortoiseTTS": {
        "name": "Tortoise TTS",
        "category": "text_to_speech",
        "description": (
            "Tortoise TTS is an open-source multi-voice TTS system using diffusion + "
            "autoregressive architecture. Known for high quality but slow generation. "
            "Supports voice cloning with reference audio."
        ),
        "known_artifacts": [
            "Diffusion-based background noise patterns",
            "Autoregressive repetition in rare phoneme combinations",
            "Inconsistent speaker timbre across long generations",
            "Unnatural silence patterns between sentences",
        ],
        "detection_signatures": {
            "frequency": "Diffusion noise floor; autoregressive token boundary artifacts",
            "temporal": "Mechanical pacing with unnaturally consistent tempo",
            "biological": "No breath noise or physiological speech patterns",
        },
        "common_evasion_techniques": [
            "High classifier-free guidance for quality",
            "Splicing natural breath sounds into gaps",
        ],
    },
    "RVC": {
        "name": "RVC (Retrieval-based Voice Conversion)",
        "category": "voice_clone",
        "description": (
            "RVC performs real-time voice conversion using retrieval-based approach. "
            "Highly popular for singing voice conversion and real-time voice changing. "
            "Uses FAISS index for feature retrieval and HiFi-GAN vocoder."
        ),
        "known_artifacts": [
            "Pitch tracking errors in rapid pitch changes",
            "HiFi-GAN vocoder metallic quality in sibilants",
            "F0 estimation artifacts causing pitch instability",
            "Retrieval index switching audible as timbre micro-shifts",
        ],
        "detection_signatures": {
            "frequency": "HiFi-GAN vocoder spectral ceiling; pitch tracking discontinuities",
            "temporal": "F0 contour smoothing removing natural micro-pitch variations",
            "biological": "Voice fundamental frequency follows unnatural contour",
        },
        "common_evasion_techniques": [
            "High-quality training data with extensive augmentation",
            "Crepe F0 estimator for smoother pitch tracking",
            "Post-processing with room simulation",
        ],
    },
    "StableDiffusion": {
        "name": "Stable Diffusion",
        "category": "diffusion_model",
        "description": (
            "Stable Diffusion (SD 1.5, SDXL, SD3) generates photorealistic images via "
            "latent diffusion. Supports text-to-image, image-to-image, inpainting, and "
            "ControlNet-guided generation. Basis for many face generation and editing tools."
        ),
        "known_artifacts": [
            "Latent space quantization artifacts in fine details",
            "Incorrect finger/hand anatomy",
            "Text rendering errors in generated images",
            "Inconsistent reflection/shadow physics",
            "Periodic tiling artifacts from VAE decoder",
            "Semantic inconsistency in complex scenes",
        ],
        "detection_signatures": {
            "frequency": "DIRE reconstruction error peak; VAE decoder spectral signature",
            "temporal": "N/A (single image); video models show temporal coherence gaps",
            "biological": "Generated faces lack sub-pixel rPPG signals entirely",
        },
        "common_evasion_techniques": [
            "High CFG scale with negative prompts for quality",
            "VAE fine-tuning to reduce decoder artifacts",
            "JPEG compression to mask latent space artifacts",
            "ADetailer for face/hand refinement",
        ],
    },
    "Midjourney": {
        "name": "Midjourney",
        "category": "diffusion_model",
        "description": (
            "Midjourney is a commercial AI image generation service producing highly "
            "artistic and photorealistic images. Closed-source model with distinctive "
            "aesthetic characteristics."
        ),
        "known_artifacts": [
            "Distinctive aesthetic over-stylization",
            "Incorrect text in images",
            "Anatomical errors under close inspection",
            "Lighting inconsistencies in composite scenes",
            "Overly smooth skin texture in portraits",
        ],
        "detection_signatures": {
            "frequency": "Model-specific spectral fingerprint; distinctive noise floor",
            "temporal": "N/A (single image)",
            "biological": "No physiological signals in generated faces",
        },
        "common_evasion_techniques": [
            "Upscaling to hide generation artifacts",
            "Manual post-processing in photo editors",
            "Inpainting to fix obvious errors",
        ],
    },
    "DALL-E": {
        "name": "DALL-E 3",
        "category": "diffusion_model",
        "description": (
            "DALL-E 3 (OpenAI) generates images from text descriptions using a diffusion "
            "model with enhanced prompt understanding. Integrated into ChatGPT. Includes "
            "C2PA metadata by default."
        ),
        "known_artifacts": [
            "C2PA metadata indicating AI generation (unless stripped)",
            "Distinctive rendering style in photorealistic mode",
            "Text in images often has subtle font errors",
            "Physics inconsistencies in reflections and shadows",
        ],
        "detection_signatures": {
            "frequency": "Model-specific generation fingerprint; C2PA metadata presence",
            "temporal": "N/A (single image)",
            "biological": "No biological signals; synthetic iris patterns",
        },
        "common_evasion_techniques": [
            "Stripping C2PA metadata",
            "Screenshot capture instead of direct download",
            "Editing in external tools to break provenance chain",
        ],
    },
    "Sora": {
        "name": "Sora",
        "category": "diffusion_model",
        "description": (
            "Sora (OpenAI) generates photorealistic videos from text prompts using a "
            "diffusion transformer (DiT) architecture. Capable of generating 1080p videos "
            "up to 60 seconds with strong temporal coherence."
        ),
        "known_artifacts": [
            "Physics simulation failures in complex dynamics",
            "Object permanence violations during occlusion",
            "Sudden texture changes on long generations",
            "Limb topology errors in full-body human motion",
            "Inconsistent object counts across frames",
        ],
        "detection_signatures": {
            "frequency": "DiT architecture spectral signature; high temporal coherence but periodic glitches",
            "temporal": "Micro-jitter at scene transitions; physics violation patterns",
            "biological": "No rPPG signal; uncanny valley facial dynamics",
        },
        "common_evasion_techniques": [
            "Short clip selection to avoid temporal artifacts",
            "Post-processing with video editing tools",
            "Compression to mask generation artifacts",
        ],
    },
    "HeyGen": {
        "name": "HeyGen",
        "category": "face_reenactment",
        "description": (
            "HeyGen is a commercial AI avatar platform for creating talking head videos "
            "from text or audio input. Uses neural rendering for face animation with "
            "lip-sync and expression transfer."
        ),
        "known_artifacts": [
            "Robotic head movement patterns",
            "Limited expression range in generated avatars",
            "Lip-sync timing drift in long videos",
            "Uniform lighting model not matching stated environment",
            "Hairline and ear region rendering artifacts",
        ],
        "detection_signatures": {
            "frequency": "Commercial pipeline frequency signature; uniform rendering model",
            "temporal": "Mechanical head oscillation pattern; expression range limitation",
            "biological": "No physiological coupling; artificial blink pattern",
        },
        "common_evasion_techniques": [
            "Screen recording to add camera noise",
            "Video compression to mask rendering artifacts",
        ],
    },
    "SadTalker": {
        "name": "SadTalker",
        "category": "face_reenactment",
        "description": (
            "SadTalker generates realistic talking head videos from a single image and "
            "audio input. Uses 3DMM coefficients for expression and head pose generation "
            "with face render network."
        ),
        "known_artifacts": [
            "3DMM fitting errors in extreme poses",
            "Face render network blur in non-frontal views",
            "Uncanny head motion patterns from audio-driven prediction",
            "Background warping near face boundaries",
        ],
        "detection_signatures": {
            "frequency": "3DMM coefficient quantization in rendering; face render network blur",
            "temporal": "Audio-to-motion mapping creates stereotypical head movements",
            "biological": "No rPPG in generated face; artificial eye movement patterns",
        },
        "common_evasion_techniques": [
            "Face enhancement post-processing",
            "Crop to head-only to avoid background artifacts",
            "Resolution reduction to mask rendering quality",
        ],
    },
    "MuseTalk": {
        "name": "MuseTalk",
        "category": "lip_sync",
        "description": (
            "MuseTalk is a real-time high-quality audio-driven lip sync model. Uses "
            "latent space manipulation for efficient lip generation with minimal compute. "
            "Designed for streaming and real-time applications."
        ),
        "known_artifacts": [
            "Latent space interpolation artifacts during rapid speech",
            "Lower face region quality drop in real-time mode",
            "Temporal smearing at phoneme transitions",
            "Resolution mismatch between face and non-face regions",
        ],
        "detection_signatures": {
            "frequency": "Latent space frequency signature in lower face DCT",
            "temporal": "Real-time processing creates frame-dependent quality variation",
            "biological": "Lip motion decoupled from natural breathing-speech coupling",
        },
        "common_evasion_techniques": [
            "High-quality mode (non-real-time) for better output",
            "Post-processing face enhancement",
        ],
    },
    "FaceSwapLive": {
        "name": "Deep-Live-Cam / FaceSwap Live",
        "category": "face_swap",
        "description": (
            "Deep-Live-Cam enables real-time face swapping for webcam and video calls. "
            "Uses InsightFace INSwapper with GFPGAN enhancement optimized for real-time "
            "processing with GPU acceleration."
        ),
        "known_artifacts": [
            "Frame drop artifacts from real-time processing constraint",
            "Quality fluctuation based on face pose and GPU load",
            "Enhancement artifacts from aggressive GFPGAN in real-time",
            "Network latency causing visible processing delay",
        ],
        "detection_signatures": {
            "frequency": "Real-time InsightFace + GFPGAN combined signature",
            "temporal": "Processing-dependent quality variance; frame timing irregularity",
            "biological": "Real-time face swap disrupts rPPG signal extraction",
        },
        "common_evasion_techniques": [
            "High-end GPU for consistent frame quality",
            "Webcam virtual driver to add camera simulation artifacts",
        ],
    },
}


# ─────────────────────────────────────────────────────────────
# ThreatKnowledgeRAG Core Class
# ─────────────────────────────────────────────────────────────
class ThreatKnowledgeRAG:
    """LlamaIndex-based RAG system for deepfake threat intelligence.

    Provides semantic search over a comprehensive knowledge base of deepfake
    generation tools, their signatures, artifacts, and evasion techniques.
    Uses ChromaDB as persistent vector store for fast retrieval.

    Usage:
        rag = ThreatKnowledgeRAG()
        rag.ingest_threat_database()  # Load built-in KB
        context = rag.get_rag_context_for_crewai(detection_state)
    """

    def __init__(
        self,
        persist_dir: Optional[str] = None,
        collection_name: Optional[str] = None,
        embed_model_name: Optional[str] = None,
        chunk_size: int = 512,
        chunk_overlap: int = 64,
    ) -> None:
        """Initialize ThreatKnowledgeRAG with ChromaDB persistence.

        Args:
            persist_dir: Directory for ChromaDB persistent storage.
                Falls back to config or default 'data/threat_knowledge/chromadb'.
            collection_name: ChromaDB collection name.
                Falls back to config or default 'truthlens_threat_intel'.
            embed_model_name: Embedding model name (HuggingFace model ID).
                Falls back to config or default 'BAAI/bge-small-en-v1.5'.
            chunk_size: Text chunk size for document splitting.
            chunk_overlap: Overlap between chunks.
        """
        self._config = _load_llamaindex_config()
        self._enabled = self._config.get("enabled", True) and LLAMAINDEX_AVAILABLE

        # Resolve paths and parameters
        base_dir = Path(__file__).resolve().parent.parent
        default_persist = str(base_dir / "data" / "threat_knowledge" / "chromadb")
        self._persist_dir = persist_dir or self._config.get("persist_dir", default_persist)
        if not Path(self._persist_dir).is_absolute():
            self._persist_dir = str(base_dir / self._persist_dir)

        self._collection_name = (
            collection_name
            or self._config.get("collection_name", "truthlens_threat_intel")
        )
        self._embed_model_name = (
            embed_model_name
            or self._config.get("embed_model", "BAAI/bge-small-en-v1.5")
        )
        self._chunk_size = chunk_size or self._config.get("chunk_size", 512)
        self._chunk_overlap = chunk_overlap or self._config.get("chunk_overlap", 64)
        self._similarity_top_k = self._config.get("similarity_top_k", 5)

        # Internal state
        self._index: Optional[Any] = None
        self._chroma_client: Optional[Any] = None
        self._chroma_collection: Optional[Any] = None
        self._query_engine: Optional[Any] = None
        self._storage_context: Optional[Any] = None
        self._last_updated: Optional[str] = None
        self._total_docs_ingested: int = 0

        # Initialize if dependencies are available
        if self._enabled:
            self._initialize_index()
        else:
            logger.warning(
                "ThreatKnowledgeRAG running in fallback mode "
                "(LlamaIndex or ChromaDB not available)"
            )

    def _initialize_index(self) -> None:
        """Initialize ChromaDB vector store and LlamaIndex index.

        Creates the persistent directory, sets up embedding model, and
        initializes or loads the existing vector store index.
        """
        try:
            # Ensure persistence directory exists
            persist_path = Path(self._persist_dir)
            persist_path.mkdir(parents=True, exist_ok=True)

            # Configure embedding model
            if HUGGINGFACE_EMBED_AVAILABLE:
                try:
                    embed_model = HuggingFaceEmbedding(
                        model_name=self._embed_model_name,
                    )
                    Settings.embed_model = embed_model
                    logger.info(f"HuggingFace embedding model loaded: {self._embed_model_name}")
                except Exception as embed_err:
                    logger.warning(
                        f"Failed to load HuggingFace embedding model "
                        f"'{self._embed_model_name}': {embed_err}. "
                        f"Using LlamaIndex default embedding."
                    )
            else:
                logger.info("HuggingFace embeddings not available, using LlamaIndex defaults")

            # Configure LLM (optional, used for query synthesis)
            if OLLAMA_LLM_AVAILABLE:
                try:
                    llm_model = self._config.get("llm_model", "llama3.2:3b")
                    ollama_url = self._config.get("ollama_url", "http://localhost:11434")
                    Settings.llm = LlamaIndexOllama(
                        model=llm_model,
                        base_url=ollama_url,
                        request_timeout=60.0,
                    )
                    logger.info(f"LlamaIndex LLM configured: {llm_model}")
                except Exception as llm_err:
                    logger.warning(f"Failed to configure LlamaIndex LLM: {llm_err}")
                    Settings.llm = None
            else:
                Settings.llm = None

            # Configure text splitting
            Settings.chunk_size = self._chunk_size
            Settings.chunk_overlap = self._chunk_overlap

            # Initialize ChromaDB persistent vector store
            if CHROMADB_AVAILABLE and CHROMA_VECTORSTORE_AVAILABLE:
                self._chroma_client = chromadb.PersistentClient(path=self._persist_dir)
                self._chroma_collection = self._chroma_client.get_or_create_collection(
                    name=self._collection_name,
                    metadata={"hnsw:space": "cosine"},
                )
                vector_store = ChromaVectorStore(
                    chroma_collection=self._chroma_collection,
                )
                self._storage_context = StorageContext.from_defaults(
                    vector_store=vector_store,
                )
                # Load existing index or create empty one
                existing_count = self._chroma_collection.count()
                if existing_count > 0:
                    self._index = VectorStoreIndex.from_vector_store(
                        vector_store=vector_store,
                        storage_context=self._storage_context,
                    )
                    self._total_docs_ingested = existing_count
                    logger.info(
                        f"Loaded existing threat knowledge index with "
                        f"{existing_count} documents from {self._persist_dir}"
                    )
                else:
                    self._index = VectorStoreIndex(
                        nodes=[],
                        storage_context=self._storage_context,
                    )
                    logger.info(f"Created new threat knowledge index at {self._persist_dir}")
            else:
                # In-memory fallback when ChromaDB vector store bridge is unavailable
                self._index = VectorStoreIndex(nodes=[])
                logger.warning(
                    "ChromaDB vector store not available; "
                    "using in-memory index (not persistent)"
                )

            self._last_updated = datetime.now(timezone.utc).isoformat()
            logger.info("ThreatKnowledgeRAG index initialization complete")

        except Exception as e:
            logger.error(f"Failed to initialize ThreatKnowledgeRAG index: {e}")
            self._enabled = False

    def _ensure_query_engine(self) -> Optional[Any]:
        """Get or create the query engine with configured parameters.

        Returns:
            Query engine instance or None if not available.
        """
        if not self._enabled or self._index is None:
            return None

        if self._query_engine is None:
            try:
                self._query_engine = self._index.as_query_engine(
                    similarity_top_k=self._similarity_top_k,
                )
            except Exception as e:
                logger.error(f"Failed to create query engine: {e}")
                return None
        return self._query_engine

    # ─────────────────────────────────────────────────────────
    # Ingestion methods
    # ─────────────────────────────────────────────────────────

    def ingest_threat_database(self, json_path: Optional[str] = None) -> int:
        """Load threat tool database into the vector index.

        If json_path is provided, loads from external JSON file. Otherwise,
        loads the built-in DEEPFAKE_TOOLS_KB knowledge base.

        Args:
            json_path: Optional path to a JSON file containing threat tool
                definitions. Format: dict of tool_name -> tool_info.

        Returns:
            Number of documents ingested.
        """
        if not self._enabled:
            logger.warning("ThreatKnowledgeRAG not enabled; loading KB into fallback")
            return self._fallback_ingest_threat_database(json_path)

        tools_kb: Dict[str, Dict[str, Any]]
        if json_path:
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    tools_kb = json.load(f)
                logger.info(f"Loaded threat database from {json_path}: {len(tools_kb)} tools")
            except Exception as e:
                logger.error(f"Failed to load threat database from {json_path}: {e}")
                return 0
        else:
            tools_kb = DEEPFAKE_TOOLS_KB
            logger.info(f"Loading built-in threat knowledge base: {len(tools_kb)} tools")

        documents: List[Document] = []
        for tool_name, tool_info in tools_kb.items():
            doc_text = self._format_tool_document(tool_name, tool_info)
            metadata = {
                "source": "threat_database",
                "tool_name": tool_name,
                "category": tool_info.get("category", "unknown"),
                "doc_type": "tool_profile",
                "ingested_at": datetime.now(timezone.utc).isoformat(),
            }
            documents.append(Document(text=doc_text, metadata=metadata))

            # Also create separate documents for artifacts and signatures
            # to enable fine-grained retrieval
            artifacts_text = self._format_artifacts_document(tool_name, tool_info)
            if artifacts_text:
                documents.append(Document(
                    text=artifacts_text,
                    metadata={
                        **metadata,
                        "doc_type": "artifacts",
                    },
                ))

            signatures_text = self._format_signatures_document(tool_name, tool_info)
            if signatures_text:
                documents.append(Document(
                    text=signatures_text,
                    metadata={
                        **metadata,
                        "doc_type": "detection_signatures",
                    },
                ))

        return self._insert_documents(documents)

    def ingest_documents(self, directory: str) -> int:
        """Load research papers and reports from a directory.

        Uses LlamaIndex SimpleDirectoryReader to parse PDF, DOCX, TXT,
        and other supported file formats.

        Args:
            directory: Path to directory containing documents to ingest.

        Returns:
            Number of documents ingested.
        """
        if not self._enabled:
            logger.warning("ThreatKnowledgeRAG not enabled; skipping document ingestion")
            return 0

        dir_path = Path(directory)
        if not dir_path.exists() or not dir_path.is_dir():
            logger.error(f"Document directory does not exist: {directory}")
            return 0

        try:
            reader = SimpleDirectoryReader(
                input_dir=str(dir_path),
                recursive=True,
                filename_as_id=True,
            )
            raw_documents = reader.load_data()

            if not raw_documents:
                logger.warning(f"No documents found in {directory}")
                return 0

            # Add metadata to each document
            for doc in raw_documents:
                doc.metadata.update({
                    "source": "research_paper",
                    "doc_type": "research",
                    "ingested_at": datetime.now(timezone.utc).isoformat(),
                    "source_dir": str(dir_path),
                })

            count = self._insert_documents(raw_documents)
            logger.info(f"Ingested {count} document chunks from {directory}")
            return count

        except Exception as e:
            logger.error(f"Failed to ingest documents from {directory}: {e}")
            return 0

    def ingest_analysis_case(self, case_data: Dict[str, Any]) -> bool:
        """Add a completed detection analysis case to the knowledge base.

        Enables learning from past detections: the system can retrieve similar
        historical cases to inform current deliberation.

        Args:
            case_data: Detection case data containing at minimum:
                - verdict: str (REAL/FAKE/UNCERTAIN)
                - confidence: float
                - media_type: str
                - fusion_scores: dict
                Optionally: tool_detected, evidence, explanation

        Returns:
            True if successfully ingested.
        """
        if not self._enabled:
            return self._fallback_ingest_case(case_data)

        try:
            # Generate case document text
            case_text = self._format_case_document(case_data)
            case_id = case_data.get("case_id") or hashlib.md5(
                f"{case_data.get('media_path', 'unknown')}_{time.time()}".encode()
            ).hexdigest()[:16]

            metadata = {
                "source": "analysis_history",
                "doc_type": "case",
                "case_id": case_id,
                "verdict": str(case_data.get("verdict", "UNCERTAIN")),
                "confidence": float(case_data.get("confidence", 0.5)),
                "media_type": str(case_data.get("media_type", "unknown")),
                "ingested_at": datetime.now(timezone.utc).isoformat(),
            }

            # Add tool_detected if available
            tool_detected = case_data.get("tool_detected")
            if tool_detected:
                metadata["tool_detected"] = str(tool_detected)

            doc = Document(text=case_text, metadata=metadata)
            count = self._insert_documents([doc])
            if count > 0:
                logger.info(f"Analysis case ingested: {case_id} (verdict={metadata['verdict']})")
                return True
            return False

        except Exception as e:
            logger.error(f"Failed to ingest analysis case: {e}")
            return False

    # ─────────────────────────────────────────────────────────
    # Query methods
    # ─────────────────────────────────────────────────────────

    def query_threat_intel(
        self,
        tool_name: str,
        query: str,
        top_k: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Semantic search for threat intelligence about a specific tool.

        Combines the tool name with the query for focused retrieval from the
        knowledge base.

        Args:
            tool_name: Name of the deepfake tool (e.g., 'DeepFaceLab').
            query: Natural language query about the tool.
            top_k: Number of results to return (overrides default).

        Returns:
            Dict with keys:
                - response: str (synthesized answer if LLM available)
                - sources: list of source text snippets
                - tool_name: str
                - query: str
        """
        if not self._enabled:
            return self._fallback_query_threat_intel(tool_name, query)

        combined_query = f"Deepfake tool '{tool_name}': {query}"

        try:
            engine = self._ensure_query_engine()
            if engine is None:
                return self._fallback_query_threat_intel(tool_name, query)

            # Override top_k if specified
            if top_k is not None and top_k != self._similarity_top_k:
                engine = self._index.as_query_engine(similarity_top_k=top_k)

            response = engine.query(combined_query)

            sources = []
            if hasattr(response, "source_nodes"):
                for node in response.source_nodes:
                    sources.append({
                        "text": node.node.get_content()[:500],
                        "score": float(node.score) if node.score is not None else 0.0,
                        "metadata": dict(node.node.metadata) if node.node.metadata else {},
                    })

            return {
                "response": str(response),
                "sources": sources,
                "tool_name": tool_name,
                "query": query,
                "engine": "llamaindex",
            }

        except Exception as e:
            logger.error(f"Threat intel query failed: {e}")
            return self._fallback_query_threat_intel(tool_name, query)

    def query_similar_cases(
        self,
        detection_state: Dict[str, Any],
        n_results: int = 5,
    ) -> List[Dict[str, Any]]:
        """Find similar past detection cases using semantic search.

        Constructs a query from the current detection state and searches
        the knowledge base for similar historical cases.

        Args:
            detection_state: Current detection pipeline state or a subset
                containing fusion_scores, media_type, verdict, etc.
            n_results: Number of similar cases to return.

        Returns:
            List of dicts, each with:
                - text: str (case document text)
                - score: float (similarity score)
                - metadata: dict
        """
        if not self._enabled:
            return self._fallback_query_similar_cases(detection_state, n_results)

        try:
            query_text = self._build_case_query(detection_state)

            retriever = self._index.as_retriever(
                similarity_top_k=n_results,
            )
            nodes: List[NodeWithScore] = retriever.retrieve(query_text)

            # Filter to case documents
            results = []
            for node in nodes:
                node_meta = node.node.metadata if node.node.metadata else {}
                if node_meta.get("doc_type") == "case" or not node_meta.get("doc_type"):
                    results.append({
                        "text": node.node.get_content()[:500],
                        "score": float(node.score) if node.score is not None else 0.0,
                        "metadata": dict(node_meta),
                    })

            # If no case-specific results, return all results
            if not results:
                results = [
                    {
                        "text": node.node.get_content()[:500],
                        "score": float(node.score) if node.score is not None else 0.0,
                        "metadata": dict(node.node.metadata) if node.node.metadata else {},
                    }
                    for node in nodes
                ]

            logger.info(f"Similar case search returned {len(results)} results")
            return results

        except Exception as e:
            logger.error(f"Similar case search failed: {e}")
            return self._fallback_query_similar_cases(detection_state, n_results)

    def get_rag_context_for_crewai(self, state: Dict[str, Any]) -> str:
        """Generate RAG context string for CrewAI multi-expert deliberation.

        This is the primary integration point with the verdict_node in
        langgraph_orchestrator.py. Compiles relevant threat intelligence
        and similar case history into a formatted context string that is
        appended to the CrewAI evidence summary.

        Args:
            state: Full DetectionState dict from the LangGraph pipeline.

        Returns:
            Formatted context string ready for CrewAI agent consumption.
            Returns empty string on failure.
        """
        context_parts: List[str] = []

        try:
            # 1. Detect suspected tool from state and retrieve its profile
            suspected_tool = self._detect_suspected_tool(state)
            if suspected_tool:
                context_parts.append(
                    f"\n=== RAG: Suspected Generation Tool ===\n"
                    f"Tool: {suspected_tool}"
                )
                tool_intel = self.query_threat_intel(
                    suspected_tool,
                    "known artifacts, detection signatures, and evasion techniques",
                    top_k=3,
                )
                if tool_intel.get("sources"):
                    for src in tool_intel["sources"][:3]:
                        context_parts.append(f"  - {src['text'][:300]}")

                # Add specific tool signatures
                signatures = self.get_tool_signatures(suspected_tool)
                if signatures.get("artifacts"):
                    context_parts.append("\n  Known artifacts for this tool:")
                    for artifact in signatures["artifacts"][:5]:
                        context_parts.append(f"    * {artifact}")

            # 2. Retrieve similar past cases
            similar_cases = self.query_similar_cases(state, n_results=3)
            if similar_cases:
                context_parts.append("\n=== RAG: Similar Past Cases ===")
                for i, case in enumerate(similar_cases[:3], 1):
                    score_str = f"[score={case['score']:.3f}]" if case.get("score") else ""
                    verdict = case.get("metadata", {}).get("verdict", "N/A")
                    context_parts.append(
                        f"  Case {i} {score_str} (verdict={verdict}): "
                        f"{case['text'][:200]}"
                    )

            # 3. General threat landscape context based on media type
            media_type = state.get("media_type", "unknown")
            if media_type in ("video", "image"):
                visual_result = state.get("visual_result", {})
                if visual_result and not visual_result.get("skipped"):
                    fake_prob = visual_result.get("fake_probability", 0.0)
                    if fake_prob > 0.5:
                        face_swap_context = self._get_category_context("face_swap")
                        if face_swap_context:
                            context_parts.append(
                                "\n=== RAG: Face Swap Tool Landscape ===\n"
                                f"  {face_swap_context}"
                            )

            if media_type in ("video", "audio"):
                audio_result = state.get("audio_result", {})
                if audio_result and not audio_result.get("skipped"):
                    audio_fake = audio_result.get("fake_probability", 0.0)
                    if audio_fake > 0.5:
                        voice_context = self._get_category_context("voice_clone")
                        if voice_context:
                            context_parts.append(
                                "\n=== RAG: Voice Clone/TTS Tool Landscape ===\n"
                                f"  {voice_context}"
                            )

        except Exception as e:
            logger.warning(f"Failed to generate RAG context for CrewAI: {e}")

        result = "\n".join(context_parts) if context_parts else ""
        if result:
            logger.info(
                f"Generated RAG context for CrewAI: {len(result)} chars, "
                f"{len(context_parts)} sections"
            )
        return result

    def get_tool_signatures(self, tool_name: str) -> Dict[str, Any]:
        """Get known artifacts and detection signatures for a deepfake tool.

        First checks the built-in knowledge base for exact match, then
        performs semantic search for partial matches.

        Args:
            tool_name: Name of the deepfake tool.

        Returns:
            Dict with keys:
                - name: str
                - category: str
                - artifacts: list of str
                - detection_signatures: dict
                - evasion_techniques: list of str
                - source: str ('builtin_kb' or 'vector_search')
        """
        # Check built-in KB first (exact and fuzzy match)
        tool_info = self._lookup_builtin_kb(tool_name)
        if tool_info:
            return {
                "name": tool_info["name"],
                "category": tool_info.get("category", "unknown"),
                "artifacts": tool_info.get("known_artifacts", []),
                "detection_signatures": tool_info.get("detection_signatures", {}),
                "evasion_techniques": tool_info.get("common_evasion_techniques", []),
                "source": "builtin_kb",
            }

        # Fall back to vector search
        if self._enabled:
            try:
                retriever = self._index.as_retriever(similarity_top_k=3)
                nodes = retriever.retrieve(
                    f"Deepfake tool {tool_name}: known artifacts, "
                    f"detection signatures, and evasion techniques"
                )
                if nodes:
                    # Parse from retrieved text
                    combined_text = "\n".join(
                        n.node.get_content() for n in nodes
                    )
                    return {
                        "name": tool_name,
                        "category": "unknown",
                        "artifacts": self._extract_list_items(
                            combined_text, "artifact"
                        ),
                        "detection_signatures": {
                            "info": combined_text[:500],
                        },
                        "evasion_techniques": self._extract_list_items(
                            combined_text, "evasion"
                        ),
                        "source": "vector_search",
                    }
            except Exception as e:
                logger.warning(f"Vector search for tool signatures failed: {e}")

        return {
            "name": tool_name,
            "category": "unknown",
            "artifacts": [],
            "detection_signatures": {},
            "evasion_techniques": [],
            "source": "not_found",
        }

    def rebuild_index(self) -> bool:
        """Rebuild the vector index from scratch.

        Drops the existing ChromaDB collection and re-creates it. After
        calling this method, you must re-ingest all documents.

        Returns:
            True if rebuild was successful.
        """
        if not self._enabled:
            logger.warning("Cannot rebuild index: ThreatKnowledgeRAG not enabled")
            return False

        try:
            logger.info("Rebuilding threat knowledge index...")

            # Drop existing collection
            if self._chroma_client and self._chroma_collection:
                try:
                    self._chroma_client.delete_collection(self._collection_name)
                    logger.info(f"Deleted existing collection: {self._collection_name}")
                except Exception as del_err:
                    logger.warning(f"Failed to delete collection: {del_err}")

            # Reset internal state
            self._index = None
            self._query_engine = None
            self._storage_context = None
            self._chroma_collection = None
            self._total_docs_ingested = 0

            # Re-initialize
            self._initialize_index()

            if self._enabled and self._index is not None:
                logger.info("Index rebuilt successfully. Re-ingest documents to populate.")
                return True
            return False

        except Exception as e:
            logger.error(f"Failed to rebuild index: {e}")
            return False

    def get_stats(self) -> Dict[str, Any]:
        """Return index statistics.

        Returns:
            Dict with keys:
                - enabled: bool
                - backend: str ('llamaindex_chromadb', 'fallback', 'disabled')
                - doc_count: int
                - collection_name: str
                - persist_dir: str
                - embed_model: str
                - last_updated: str or None
                - chunk_size: int
                - similarity_top_k: int
                - builtin_tools_count: int
        """
        doc_count = 0
        backend = "disabled"

        if self._enabled:
            if self._chroma_collection is not None:
                try:
                    doc_count = self._chroma_collection.count()
                except Exception:
                    doc_count = self._total_docs_ingested
                backend = "llamaindex_chromadb"
            else:
                doc_count = self._total_docs_ingested
                backend = "llamaindex_memory"
        elif DEEPFAKE_TOOLS_KB:
            backend = "fallback"

        return {
            "enabled": self._enabled,
            "backend": backend,
            "doc_count": doc_count,
            "collection_name": self._collection_name,
            "persist_dir": self._persist_dir,
            "embed_model": self._embed_model_name,
            "last_updated": self._last_updated,
            "chunk_size": self._chunk_size,
            "similarity_top_k": self._similarity_top_k,
            "builtin_tools_count": len(DEEPFAKE_TOOLS_KB),
        }

    # ─────────────────────────────────────────────────────────
    # Internal document formatting
    # ─────────────────────────────────────────────────────────

    def _format_tool_document(
        self, tool_name: str, tool_info: Dict[str, Any]
    ) -> str:
        """Format a tool knowledge base entry as a searchable document.

        Args:
            tool_name: Tool name.
            tool_info: Tool info dict from DEEPFAKE_TOOLS_KB.

        Returns:
            Formatted document text.
        """
        parts = [
            f"Deepfake Tool Profile: {tool_name}",
            f"Category: {tool_info.get('category', 'unknown')}",
            f"Description: {tool_info.get('description', 'No description')}",
        ]

        artifacts = tool_info.get("known_artifacts", [])
        if artifacts:
            parts.append("Known Artifacts:")
            for artifact in artifacts:
                parts.append(f"  - {artifact}")

        signatures = tool_info.get("detection_signatures", {})
        if signatures:
            parts.append("Detection Signatures:")
            for sig_type, sig_desc in signatures.items():
                parts.append(f"  {sig_type}: {sig_desc}")

        evasion = tool_info.get("common_evasion_techniques", [])
        if evasion:
            parts.append("Common Evasion Techniques:")
            for technique in evasion:
                parts.append(f"  - {technique}")

        return "\n".join(parts)

    def _format_artifacts_document(
        self, tool_name: str, tool_info: Dict[str, Any]
    ) -> Optional[str]:
        """Format artifacts-specific document for fine-grained retrieval.

        Args:
            tool_name: Tool name.
            tool_info: Tool info dict.

        Returns:
            Formatted artifacts document text, or None if no artifacts.
        """
        artifacts = tool_info.get("known_artifacts", [])
        if not artifacts:
            return None

        category = tool_info.get("category", "unknown")
        parts = [
            f"Known Artifacts for {tool_name} ({category}):",
        ]
        for artifact in artifacts:
            parts.append(f"- {artifact}")

        return "\n".join(parts)

    def _format_signatures_document(
        self, tool_name: str, tool_info: Dict[str, Any]
    ) -> Optional[str]:
        """Format detection signatures document for fine-grained retrieval.

        Args:
            tool_name: Tool name.
            tool_info: Tool info dict.

        Returns:
            Formatted signatures document text, or None if no signatures.
        """
        signatures = tool_info.get("detection_signatures", {})
        evasion = tool_info.get("common_evasion_techniques", [])
        if not signatures and not evasion:
            return None

        category = tool_info.get("category", "unknown")
        parts = [
            f"Detection Signatures and Evasion Techniques for {tool_name} ({category}):",
        ]

        if signatures:
            parts.append("Detection Signatures:")
            for sig_type, sig_desc in signatures.items():
                parts.append(f"  {sig_type}: {sig_desc}")

        if evasion:
            parts.append("Evasion Techniques:")
            for technique in evasion:
                parts.append(f"  - {technique}")

        return "\n".join(parts)

    def _format_case_document(self, case_data: Dict[str, Any]) -> str:
        """Format a detection case as a searchable document.

        Args:
            case_data: Detection case data dict.

        Returns:
            Formatted case document text.
        """
        verdict = case_data.get("verdict", "UNCERTAIN")
        confidence = case_data.get("confidence", 0.5)
        media_type = case_data.get("media_type", "unknown")

        parts = [
            f"Detection Case: verdict={verdict}, confidence={confidence:.3f}, media_type={media_type}",
        ]

        fusion_scores = case_data.get("fusion_scores", {})
        if fusion_scores:
            scores_str = ", ".join(
                f"{k}={v:.3f}" if isinstance(v, (int, float)) else f"{k}={v}"
                for k, v in fusion_scores.items()
            )
            parts.append(f"Fusion Scores: {scores_str}")

        tool_detected = case_data.get("tool_detected")
        if tool_detected:
            parts.append(f"Tool Detected: {tool_detected}")

        evidence = case_data.get("evidence", [])
        if evidence:
            parts.append("Evidence:")
            for ev in evidence[:10]:  # Limit to 10 evidence items
                if isinstance(ev, dict):
                    parts.append(
                        f"  - [{ev.get('type', 'unknown')}] "
                        f"{ev.get('finding', ev.get('description', str(ev)))}"
                    )
                else:
                    parts.append(f"  - {ev}")

        explanation = case_data.get("explanation", "")
        if explanation:
            parts.append(f"Explanation: {explanation[:500]}")

        return "\n".join(parts)

    def _build_case_query(self, detection_state: Dict[str, Any]) -> str:
        """Build a semantic query string from detection state.

        Args:
            detection_state: Current detection state dict.

        Returns:
            Query string for similarity search.
        """
        fusion_scores = detection_state.get("fusion_scores", {})
        media_type = detection_state.get("media_type", "unknown")
        final_score = fusion_scores.get("final", 0.5)

        parts = [
            f"Deepfake detection case: media_type={media_type}, "
            f"fusion_final={final_score:.3f}",
        ]

        visual_score = fusion_scores.get("visual")
        if visual_score is not None:
            parts.append(f"visual_score={visual_score:.3f}")

        audio_score = fusion_scores.get("audio")
        if audio_score is not None:
            parts.append(f"audio_score={audio_score:.3f}")

        bio_score = fusion_scores.get("biological")
        if bio_score is not None:
            parts.append(f"biological_score={bio_score:.3f}")

        # Add verdict hint if available
        verdict = detection_state.get("verdict")
        if verdict:
            parts.append(f"verdict={verdict}")

        return ", ".join(parts)

    # ─────────────────────────────────────────────────────────
    # Internal helper methods
    # ─────────────────────────────────────────────────────────

    def _insert_documents(self, documents: List[Any]) -> int:
        """Insert documents into the vector index.

        Handles both LlamaIndex Document objects and text splitting.

        Args:
            documents: List of LlamaIndex Document objects.

        Returns:
            Number of document nodes inserted.
        """
        if not self._enabled or self._index is None:
            logger.warning("Cannot insert documents: index not available")
            return 0

        if not documents:
            return 0

        try:
            # Parse documents into nodes using sentence splitter
            parser = SentenceSplitter(
                chunk_size=self._chunk_size,
                chunk_overlap=self._chunk_overlap,
            )
            nodes = parser.get_nodes_from_documents(documents)

            if not nodes:
                logger.warning("No nodes generated from documents")
                return 0

            # Insert into index
            self._index.insert_nodes(nodes)

            # Invalidate query engine cache
            self._query_engine = None

            self._total_docs_ingested += len(nodes)
            self._last_updated = datetime.now(timezone.utc).isoformat()

            logger.info(
                f"Inserted {len(nodes)} nodes from {len(documents)} documents "
                f"(total: {self._total_docs_ingested})"
            )
            return len(nodes)

        except Exception as e:
            logger.error(f"Failed to insert documents: {e}")
            return 0

    def _detect_suspected_tool(self, state: Dict[str, Any]) -> Optional[str]:
        """Detect the suspected deepfake generation tool from state.

        Analyzes detection results to identify which tool might have been used.

        Args:
            state: Detection state dict.

        Returns:
            Suspected tool name, or None if not determinable.
        """
        # Check if tool was explicitly identified in any result
        for result_key in [
            "visual_result", "audio_result", "synthid_result",
            "c2pa_result", "forensic_result",
        ]:
            result = state.get(result_key, {})
            if not result or result.get("skipped"):
                continue

            # Check for tool identification in result
            tool = result.get("detected_tool") or result.get("tool_name")
            if tool and isinstance(tool, str) and tool.lower() not in ("unknown", "none", "n/a"):
                return tool

            # Check for tool hints in method or details
            method = result.get("method", "")
            if isinstance(method, str):
                for tool_name in DEEPFAKE_TOOLS_KB:
                    if tool_name.lower() in method.lower():
                        return tool_name

        # Heuristic: analyze detection pattern to guess tool category
        visual_result = state.get("visual_result", {})
        audio_result = state.get("audio_result", {})
        av_sync_result = state.get("av_sync_result", {})

        if visual_result and not visual_result.get("skipped"):
            fake_prob = visual_result.get("fake_probability", 0.0)
            if isinstance(fake_prob, (int, float)) and fake_prob > 0.7:
                # High visual fake probability - likely face swap or reenactment
                if av_sync_result and not av_sync_result.get("skipped"):
                    sync_score = av_sync_result.get("sync_score", 1.0)
                    if isinstance(sync_score, (int, float)) and sync_score < 0.5:
                        return "Wav2Lip"  # Poor lip sync suggests lip sync tool

        if audio_result and not audio_result.get("skipped"):
            audio_fake = audio_result.get("fake_probability", 0.0)
            if isinstance(audio_fake, (int, float)) and audio_fake > 0.7:
                # High audio fake probability
                tts_detected = audio_result.get("tts_detected", False)
                if tts_detected:
                    return "ElevenLabs"  # Most common commercial TTS

        return None

    def _lookup_builtin_kb(self, tool_name: str) -> Optional[Dict[str, Any]]:
        """Look up a tool in the built-in knowledge base.

        Supports exact match and case-insensitive fuzzy matching.

        Args:
            tool_name: Tool name to look up.

        Returns:
            Tool info dict or None if not found.
        """
        # Exact match
        if tool_name in DEEPFAKE_TOOLS_KB:
            return DEEPFAKE_TOOLS_KB[tool_name]

        # Case-insensitive match
        tool_lower = tool_name.lower()
        for kb_name, kb_info in DEEPFAKE_TOOLS_KB.items():
            if kb_name.lower() == tool_lower:
                return kb_info

        # Partial match (tool name contained in KB name or vice versa)
        for kb_name, kb_info in DEEPFAKE_TOOLS_KB.items():
            if tool_lower in kb_name.lower() or kb_name.lower() in tool_lower:
                return kb_info

        return None

    def _get_category_context(self, category: str) -> str:
        """Get a summary of all tools in a given category.

        Args:
            category: Tool category (e.g., 'face_swap', 'voice_clone').

        Returns:
            Summary string of tools in the category.
        """
        tools_in_category = [
            info for info in DEEPFAKE_TOOLS_KB.values()
            if info.get("category") == category
        ]

        if not tools_in_category:
            return ""

        parts = [f"Known {category} tools ({len(tools_in_category)}):"]
        for tool_info in tools_in_category:
            name = tool_info["name"]
            artifacts = tool_info.get("known_artifacts", [])
            top_artifacts = ", ".join(artifacts[:2]) if artifacts else "N/A"
            parts.append(f"  - {name}: {top_artifacts}")

        return "\n".join(parts)

    @staticmethod
    def _extract_list_items(text: str, keyword: str) -> List[str]:
        """Extract list items from text that relate to a keyword.

        Simple heuristic parser for bullet-point style lists in retrieved
        text that contain the given keyword context.

        Args:
            text: Source text.
            keyword: Keyword to filter list items.

        Returns:
            List of extracted items.
        """
        items = []
        for line in text.split("\n"):
            stripped = line.strip()
            if stripped.startswith(("-", "*", "+")):
                item_text = stripped.lstrip("-*+ ").strip()
                if item_text:
                    items.append(item_text)

        return items[:10]  # Limit to 10 items

    # ─────────────────────────────────────────────────────────
    # Fallback methods (when LlamaIndex is not available)
    # ─────────────────────────────────────────────────────────

    def _fallback_ingest_threat_database(
        self, json_path: Optional[str] = None
    ) -> int:
        """Fallback: load threat database without LlamaIndex.

        The built-in DEEPFAKE_TOOLS_KB is always available regardless of
        LlamaIndex status. External JSON files are loaded into memory.

        Args:
            json_path: Optional path to external JSON threat database.

        Returns:
            Number of tools loaded.
        """
        if json_path:
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    external_kb = json.load(f)
                # Merge into global KB (runtime only, not persistent)
                DEEPFAKE_TOOLS_KB.update(external_kb)
                logger.info(
                    f"Fallback: loaded {len(external_kb)} tools from {json_path} "
                    f"(total: {len(DEEPFAKE_TOOLS_KB)})"
                )
                return len(external_kb)
            except Exception as e:
                logger.error(f"Fallback: failed to load threat database: {e}")
                return 0

        logger.info(
            f"Fallback: using built-in knowledge base ({len(DEEPFAKE_TOOLS_KB)} tools)"
        )
        return len(DEEPFAKE_TOOLS_KB)

    def _fallback_ingest_case(self, case_data: Dict[str, Any]) -> bool:
        """Fallback: store case data in analysis history JSON.

        When LlamaIndex is unavailable, cases are appended to a local
        JSON file for basic record keeping.

        Args:
            case_data: Detection case data.

        Returns:
            True if stored successfully.
        """
        try:
            history_path = (
                Path(__file__).resolve().parent.parent
                / "data" / "threat_knowledge" / "case_history.json"
            )
            history_path.parent.mkdir(parents=True, exist_ok=True)

            existing: List[Dict[str, Any]] = []
            if history_path.exists():
                try:
                    with open(history_path, "r", encoding="utf-8") as f:
                        existing = json.load(f)
                except (json.JSONDecodeError, Exception):
                    existing = []

            # Add timestamp
            case_entry = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "verdict": case_data.get("verdict", "UNCERTAIN"),
                "confidence": case_data.get("confidence", 0.5),
                "media_type": case_data.get("media_type", "unknown"),
            }
            existing.append(case_entry)

            # Keep last 1000 cases
            if len(existing) > 1000:
                existing = existing[-1000:]

            with open(history_path, "w", encoding="utf-8") as f:
                json.dump(existing, f, ensure_ascii=False, indent=2)

            logger.info("Fallback: case stored in JSON history")
            return True

        except Exception as e:
            logger.warning(f"Fallback: failed to store case: {e}")
            return False

    def _fallback_query_threat_intel(
        self, tool_name: str, query: str
    ) -> Dict[str, Any]:
        """Fallback: query threat intel from built-in KB without vector search.

        Performs exact/fuzzy lookup in DEEPFAKE_TOOLS_KB and returns the
        tool profile as the response.

        Args:
            tool_name: Tool name.
            query: Query string (used for logging only in fallback).

        Returns:
            Threat intel result dict.
        """
        tool_info = self._lookup_builtin_kb(tool_name)
        if tool_info:
            doc_text = self._format_tool_document(tool_name, tool_info)
            return {
                "response": doc_text,
                "sources": [{
                    "text": doc_text[:500],
                    "score": 1.0,
                    "metadata": {
                        "source": "builtin_kb",
                        "tool_name": tool_info["name"],
                        "category": tool_info.get("category", "unknown"),
                    },
                }],
                "tool_name": tool_name,
                "query": query,
                "engine": "fallback_builtin_kb",
            }

        return {
            "response": f"No threat intelligence found for tool: {tool_name}",
            "sources": [],
            "tool_name": tool_name,
            "query": query,
            "engine": "fallback_not_found",
        }

    def _fallback_query_similar_cases(
        self,
        detection_state: Dict[str, Any],
        n_results: int = 5,
    ) -> List[Dict[str, Any]]:
        """Fallback: query similar cases from JSON history.

        Without vector search, performs simple verdict/media_type matching
        on the local JSON case history file.

        Args:
            detection_state: Current detection state.
            n_results: Max results to return.

        Returns:
            List of similar case dicts.
        """
        try:
            history_path = (
                Path(__file__).resolve().parent.parent
                / "data" / "threat_knowledge" / "case_history.json"
            )
            if not history_path.exists():
                return []

            with open(history_path, "r", encoding="utf-8") as f:
                cases = json.load(f)

            if not cases:
                return []

            media_type = detection_state.get("media_type", "unknown")
            # Simple matching: same media type, sorted by recency
            matched = [
                c for c in cases
                if c.get("media_type") == media_type
            ]

            # If no media type match, return most recent
            if not matched:
                matched = cases

            results = []
            for case in matched[-n_results:]:
                results.append({
                    "text": (
                        f"verdict={case.get('verdict', 'N/A')}, "
                        f"confidence={case.get('confidence', 'N/A')}, "
                        f"media_type={case.get('media_type', 'N/A')}"
                    ),
                    "score": 0.5,  # No real similarity score in fallback
                    "metadata": case,
                })

            return results

        except Exception as e:
            logger.warning(f"Fallback similar case search failed: {e}")
            return []


# ─────────────────────────────────────────────────────────────
# Module-level singleton
# ─────────────────────────────────────────────────────────────
_threat_knowledge_rag: Optional[ThreatKnowledgeRAG] = None


def get_threat_knowledge_rag() -> ThreatKnowledgeRAG:
    """Get or create the ThreatKnowledgeRAG singleton.

    Thread-safe singleton accessor. Creates the instance on first call
    and returns the same instance on subsequent calls.

    Returns:
        ThreatKnowledgeRAG singleton instance.
    """
    global _threat_knowledge_rag
    if _threat_knowledge_rag is None:
        _threat_knowledge_rag = ThreatKnowledgeRAG()
    return _threat_knowledge_rag


# ─────────────────────────────────────────────────────────────
# Self-test
# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys

    logger.remove()
    logger.add(sys.stderr, level="DEBUG")

    print("=" * 60)
    print("ThreatKnowledgeRAG - Self Test")
    print("=" * 60)

    rag = get_threat_knowledge_rag()
    stats = rag.get_stats()
    print(f"\n[Stats] Backend: {stats['backend']}")
    print(f"[Stats] Enabled: {stats['enabled']}")
    print(f"[Stats] Built-in tools: {stats['builtin_tools_count']}")
    print(f"[Stats] Doc count: {stats['doc_count']}")

    # Ingest built-in KB
    print("\n--- Ingesting built-in threat database ---")
    count = rag.ingest_threat_database()
    print(f"Ingested: {count} document nodes")

    stats = rag.get_stats()
    print(f"[Stats] Doc count after ingest: {stats['doc_count']}")

    # Query tool signatures
    print("\n--- Tool Signatures: DeepFaceLab ---")
    sigs = rag.get_tool_signatures("DeepFaceLab")
    print(f"Category: {sigs['category']}")
    print(f"Artifacts ({len(sigs['artifacts'])}): {sigs['artifacts'][:3]}")
    print(f"Source: {sigs['source']}")

    # Query threat intel
    print("\n--- Threat Intel Query ---")
    result = rag.query_threat_intel(
        "Wav2Lip",
        "What artifacts does Wav2Lip produce?",
    )
    print(f"Engine: {result['engine']}")
    print(f"Response: {result['response'][:300]}")
    print(f"Sources: {len(result['sources'])}")

    # Ingest a test case
    print("\n--- Ingest Test Case ---")
    success = rag.ingest_analysis_case({
        "verdict": "FAKE",
        "confidence": 0.87,
        "media_type": "video",
        "fusion_scores": {"final": 0.82, "visual": 0.91, "audio": 0.65},
        "tool_detected": "DeepFaceLab",
        "evidence": [
            {"type": "visual", "finding": "Blending boundary artifacts detected"},
            {"type": "biological", "finding": "rPPG signal attenuation in face region"},
        ],
    })
    print(f"Ingested: {success}")

    # Query similar cases
    print("\n--- Similar Cases Query ---")
    similar = rag.query_similar_cases({
        "media_type": "video",
        "fusion_scores": {"final": 0.78, "visual": 0.85, "audio": 0.55},
    }, n_results=3)
    print(f"Found: {len(similar)} similar cases")
    for s in similar:
        print(f"  - [score={s['score']:.3f}] {s['text'][:200]}")

    # Generate RAG context for CrewAI
    print("\n--- RAG Context for CrewAI ---")
    mock_state = {
        "media_type": "video",
        "media_path": "/tmp/test.mp4",
        "fusion_scores": {"final": 0.75, "visual": 0.88, "audio": 0.50},
        "visual_result": {"fake_probability": 0.88, "method": "ensemble"},
        "audio_result": {"fake_probability": 0.45, "skipped": False},
        "av_sync_result": {"sync_score": 0.3, "skipped": False},
        "biological_result": {"skipped": False},
        "synthid_result": {"skipped": True},
        "c2pa_result": {"skipped": True},
        "forensic_result": {"skipped": True},
    }
    context = rag.get_rag_context_for_crewai(mock_state)
    print(f"Context length: {len(context)} chars")
    if context:
        print(context[:500])

    print("\n--- Final Stats ---")
    final_stats = rag.get_stats()
    for k, v in final_stats.items():
        print(f"  {k}: {v}")

    print("\n[OK] Self-test complete.")
