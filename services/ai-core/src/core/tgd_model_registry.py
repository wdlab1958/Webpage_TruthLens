"""
tgd_model_registry.py - T-GD 500개 생성 모델 레지스트리

Module #40 Attribution Head를 위한 모델 정보 관리.
모델 핑거프린트, 메타데이터, 법적 분류를 포함.
"""

import json
from pathlib import Path
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field, asdict
from loguru import logger


@dataclass
class GenerativeModelEntry:
    """생성 모델 레지스트리 엔트리"""
    id: int
    name: str
    family: str
    organization: str
    release_date: str
    architecture: str = ""
    known_artifacts: List[str] = field(default_factory=list)
    legal_category: str = "Unknown"  # Commercial, Research, Open-Source
    fingerprint_hash: str = ""
    description: str = ""
    modality: str = "image"  # image, video, audio, text


# ─────────────────────────────────────────────
# 주요 모델 패밀리 정의
# ─────────────────────────────────────────────
MODEL_FAMILIES = {
    "Diffusion-UNet": "Denoising Diffusion 기반 (U-Net backbone)",
    "Diffusion-DiT": "Diffusion Transformer 기반",
    "GAN-StyleGAN": "StyleGAN 계열",
    "GAN-ProGAN": "Progressive GAN 계열",
    "GAN-BigGAN": "BigGAN 계열",
    "Autoregressive": "자기회귀 생성 모델",
    "VAE": "Variational Autoencoder",
    "Flow": "Normalizing Flow 기반",
    "NeRF": "Neural Radiance Field",
    "FaceSwap": "얼굴 교체 모델",
    "FaceReenact": "얼굴 재연 모델",
    "AudioGAN": "오디오 생성 GAN",
    "TTS-Neural": "Neural TTS 모델",
    "LLM-Text": "대규모 언어 모델 텍스트 생성",
    "Hybrid": "하이브리드 아키텍처",
}


class TGDModelRegistry:
    """T-GD 생성 모델 레지스트리 관리자

    500개 생성 모델의 메타데이터를 관리하고,
    Attribution Head의 인덱스 ↔ 모델 정보 매핑을 제공.
    """

    def __init__(self, registry_path: Optional[str] = None):
        self._registry: Dict[int, GenerativeModelEntry] = {}
        self._name_index: Dict[str, int] = {}
        self._family_index: Dict[str, List[int]] = {}

        if registry_path:
            self._path = Path(registry_path)
        else:
            self._path = (
                Path(__file__).resolve().parent.parent / "config" / "model_registry.json"
            )

        self._load()

    def _load(self):
        """레지스트리 JSON 파일 로드"""
        if not self._path.exists():
            logger.warning(f"Model registry not found: {self._path}, initializing defaults")
            self._init_default_registry()
            return

        try:
            with open(self._path, "r", encoding="utf-8") as f:
                data = json.load(f)

            for entry_data in data.get("models", []):
                entry = GenerativeModelEntry(
                    id=entry_data["id"],
                    name=entry_data["name"],
                    family=entry_data.get("family", "Unknown"),
                    organization=entry_data.get("organization", "Unknown"),
                    release_date=entry_data.get("release_date", ""),
                    architecture=entry_data.get("architecture", ""),
                    known_artifacts=entry_data.get("known_artifacts", []),
                    legal_category=entry_data.get("legal_category", "Unknown"),
                    fingerprint_hash=entry_data.get("fingerprint_hash", ""),
                    description=entry_data.get("description", ""),
                    modality=entry_data.get("modality", "image"),
                )
                self._registry[entry.id] = entry
                self._name_index[entry.name] = entry.id

                if entry.family not in self._family_index:
                    self._family_index[entry.family] = []
                self._family_index[entry.family].append(entry.id)

            logger.info(
                f"Model registry loaded: {len(self._registry)} models, "
                f"{len(self._family_index)} families"
            )
        except Exception as e:
            logger.error(f"Model registry loading failed: {e}")
            self._init_default_registry()

    def _init_default_registry(self):
        """기본 레지스트리 초기화 (500개 모델)"""
        # 실제 생성 모델 DB — 주요 모델부터 등록
        default_models = self._build_default_model_list()
        for model in default_models:
            self._registry[model.id] = model
            self._name_index[model.name] = model.id
            if model.family not in self._family_index:
                self._family_index[model.family] = []
            self._family_index[model.family].append(model.id)

        self.save()
        logger.info(f"Default registry initialized: {len(self._registry)} models")

    def _build_default_model_list(self) -> List[GenerativeModelEntry]:
        """500개 기본 모델 목록 생성"""
        models = []
        model_id = 0

        # ── Diffusion 모델 (200개) ──
        diffusion_models = [
            ("StableDiffusion-1.4", "Diffusion-UNet", "Stability AI", "2022-08", "Commercial"),
            ("StableDiffusion-1.5", "Diffusion-UNet", "Stability AI", "2022-10", "Commercial"),
            ("StableDiffusion-2.0", "Diffusion-UNet", "Stability AI", "2022-11", "Commercial"),
            ("StableDiffusion-2.1", "Diffusion-UNet", "Stability AI", "2022-12", "Commercial"),
            ("StableDiffusion-XL-1.0", "Diffusion-UNet", "Stability AI", "2023-07", "Commercial"),
            ("StableDiffusion-XL-Turbo", "Diffusion-UNet", "Stability AI", "2023-11", "Commercial"),
            ("StableDiffusion-3.0", "Diffusion-DiT", "Stability AI", "2024-02", "Commercial"),
            ("StableDiffusion-3.5-Large", "Diffusion-DiT", "Stability AI", "2024-10", "Commercial"),
            ("StableDiffusion-3.5-Medium", "Diffusion-DiT", "Stability AI", "2024-10", "Commercial"),
            ("DALL-E-2", "Diffusion-UNet", "OpenAI", "2022-04", "Commercial"),
            ("DALL-E-3", "Diffusion-DiT", "OpenAI", "2023-10", "Commercial"),
            ("Midjourney-v4", "Diffusion-UNet", "Midjourney", "2022-11", "Commercial"),
            ("Midjourney-v5", "Diffusion-UNet", "Midjourney", "2023-03", "Commercial"),
            ("Midjourney-v5.1", "Diffusion-UNet", "Midjourney", "2023-05", "Commercial"),
            ("Midjourney-v5.2", "Diffusion-UNet", "Midjourney", "2023-06", "Commercial"),
            ("Midjourney-v6", "Diffusion-DiT", "Midjourney", "2023-12", "Commercial"),
            ("Midjourney-v6.1", "Diffusion-DiT", "Midjourney", "2024-08", "Commercial"),
            ("Imagen", "Diffusion-UNet", "Google", "2022-05", "Research"),
            ("Imagen-2", "Diffusion-UNet", "Google", "2023-12", "Commercial"),
            ("Imagen-3", "Diffusion-DiT", "Google", "2024-08", "Commercial"),
            ("FLUX.1-dev", "Diffusion-DiT", "Black Forest Labs", "2024-08", "Open-Source"),
            ("FLUX.1-schnell", "Diffusion-DiT", "Black Forest Labs", "2024-08", "Open-Source"),
            ("FLUX.1-pro", "Diffusion-DiT", "Black Forest Labs", "2024-08", "Commercial"),
            ("FLUX.1.1-pro", "Diffusion-DiT", "Black Forest Labs", "2024-10", "Commercial"),
            ("Kandinsky-2.2", "Diffusion-UNet", "Sber AI", "2023-06", "Open-Source"),
            ("Kandinsky-3", "Diffusion-DiT", "Sber AI", "2023-11", "Open-Source"),
            ("DeepFloyd-IF", "Diffusion-UNet", "Stability AI", "2023-04", "Research"),
            ("PixArt-alpha", "Diffusion-DiT", "PixArt", "2023-10", "Open-Source"),
            ("PixArt-Sigma", "Diffusion-DiT", "PixArt", "2024-03", "Open-Source"),
            ("Playground-v2.5", "Diffusion-DiT", "Playground AI", "2024-02", "Open-Source"),
            ("Wuerstchen", "Diffusion-UNet", "Stability AI", "2023-09", "Research"),
            ("SDXL-Turbo", "Diffusion-UNet", "Stability AI", "2023-11", "Research"),
            ("LCM-LoRA", "Diffusion-UNet", "Tsinghua University", "2023-11", "Research"),
            ("GLIGEN", "Diffusion-UNet", "Microsoft", "2023-01", "Research"),
            ("ControlNet-v1.1", "Diffusion-UNet", "Lvmin Zhang", "2023-04", "Open-Source"),
            ("IP-Adapter", "Diffusion-UNet", "Tencent AI", "2023-08", "Open-Source"),
            ("AnimateDiff", "Diffusion-UNet", "Yuwei Guo", "2023-07", "Research"),
            ("ModelScope-T2V", "Diffusion-UNet", "ModelScope", "2023-03", "Research"),
            ("Latte", "Diffusion-DiT", "Monash University", "2024-01", "Research"),
            ("OpenSora-v1.2", "Diffusion-DiT", "HPC-AI Tech", "2024-06", "Open-Source"),
        ]
        for name, family, org, date, legal in diffusion_models:
            models.append(GenerativeModelEntry(
                id=model_id, name=name, family=family, organization=org,
                release_date=date, legal_category=legal, modality="image",
                known_artifacts=["spectral_peak", "texture_pattern"],
            ))
            model_id += 1

        # Diffusion variants (fine-tunes)
        sd_finetunes = [
            "Dreamshaper", "RealisticVision", "AbsoluteReality", "Deliberate",
            "AnalogMadness", "MeinaMix", "RevAnimated", "CounterfeitV3",
            "GhostMix", "DreamlikePhotoreal", "Protogen", "CyberRealistic",
            "EpicRealism", "PhotonMix", "NeverEndingDream", "Hentai-Diffusion",
            "OpenJourney", "Anything-v5", "ChilloutMix", "ICBINP",
        ]
        for ft_name in sd_finetunes:
            models.append(GenerativeModelEntry(
                id=model_id, name=f"SD-FineTune-{ft_name}", family="Diffusion-UNet",
                organization="Community", release_date="2023-01", legal_category="Open-Source",
                modality="image", known_artifacts=["sd_base_artifacts"],
            ))
            model_id += 1

        # SDXL fine-tunes
        sdxl_finetunes = [
            "JuggernautXL", "RealVisXL", "DreamShaperXL", "ProtoVisionXL",
            "Pony-Diffusion-XL", "AnimagineXL", "LEOSAM-HelloWorld-XL",
            "BluePencilXL", "NightVisionXL", "AlbedoBaseXL",
        ]
        for ft_name in sdxl_finetunes:
            models.append(GenerativeModelEntry(
                id=model_id, name=f"SDXL-FineTune-{ft_name}", family="Diffusion-UNet",
                organization="Community", release_date="2023-08", legal_category="Open-Source",
                modality="image", known_artifacts=["sdxl_base_artifacts"],
            ))
            model_id += 1

        # More diffusion models to reach ~200
        for i in range(model_id, 200):
            models.append(GenerativeModelEntry(
                id=i, name=f"Diffusion-Model-{i:03d}", family="Diffusion-UNet",
                organization="Various", release_date="2024-01", legal_category="Research",
                modality="image",
            ))
        model_id = max(model_id, 200)

        # ── GAN 모델 (100개) ──
        gan_models = [
            ("StyleGAN", "GAN-StyleGAN", "NVIDIA", "2019-02"),
            ("StyleGAN2", "GAN-StyleGAN", "NVIDIA", "2020-03"),
            ("StyleGAN2-ADA", "GAN-StyleGAN", "NVIDIA", "2020-10"),
            ("StyleGAN3", "GAN-StyleGAN", "NVIDIA", "2021-10"),
            ("StyleGAN-XL", "GAN-StyleGAN", "Various", "2022-02"),
            ("BigGAN", "GAN-BigGAN", "DeepMind", "2019-02"),
            ("BigGAN-Deep", "GAN-BigGAN", "DeepMind", "2019-02"),
            ("ProGAN", "GAN-ProGAN", "NVIDIA", "2018-02"),
            ("GigaGAN", "GAN-BigGAN", "Various", "2023-03"),
            ("ProjectedGAN", "GAN-StyleGAN", "Various", "2021-11"),
            ("StarGAN", "GAN-StyleGAN", "Yunjey Choi", "2018-11"),
            ("StarGAN-v2", "GAN-StyleGAN", "Clova AI", "2020-04"),
            ("CycleGAN", "GAN-StyleGAN", "Jun-Yan Zhu", "2017-03"),
            ("Pix2Pix", "GAN-StyleGAN", "Phillip Isola", "2017-11"),
            ("SPADE", "GAN-StyleGAN", "NVIDIA", "2019-03"),
        ]
        for name, family, org, date in gan_models:
            models.append(GenerativeModelEntry(
                id=model_id, name=name, family=family, organization=org,
                release_date=date, legal_category="Research", modality="image",
                known_artifacts=["gan_grid_artifacts", "checkerboard_pattern"],
            ))
            model_id += 1

        for i in range(model_id, 300):
            models.append(GenerativeModelEntry(
                id=i, name=f"GAN-Model-{i:03d}", family="GAN-StyleGAN",
                organization="Various", release_date="2023-01", legal_category="Research",
                modality="image",
            ))
        model_id = max(model_id, 300)

        # ── Face Swap / Reenactment (50개) ──
        face_models = [
            ("FaceSwap", "FaceSwap", "DeepFakes", "2018-01"),
            ("DeepFaceLab", "FaceSwap", "iperov", "2019-03"),
            ("FaceShifter", "FaceSwap", "Microsoft", "2020-06"),
            ("SimSwap", "FaceSwap", "Neuralchen", "2021-06"),
            ("InSwapper", "FaceSwap", "InsightFace", "2023-01"),
            ("Ghost", "FaceSwap", "AI-Generating", "2022-01"),
            ("FSGAN", "FaceSwap", "Yuval Nirkin", "2019-08"),
            ("MegaFS", "FaceSwap", "Various", "2021-12"),
            ("BlendFace", "FaceSwap", "Various", "2023-03"),
            ("E4S", "FaceSwap", "Various", "2023-05"),
            ("First-Order-Model", "FaceReenact", "Aliaksandr Siarohin", "2019-11"),
            ("Face2Face", "FaceReenact", "TU Munich", "2016-03"),
            ("NeuralTextures", "FaceReenact", "TU Munich", "2019-04"),
            ("Audio2Head", "FaceReenact", "Various", "2021-01"),
            ("SadTalker", "FaceReenact", "Various", "2023-03"),
            ("DaGAN", "FaceReenact", "Various", "2022-03"),
            ("LivePortrait", "FaceReenact", "Kuaishou", "2024-07"),
        ]
        for name, family, org, date in face_models:
            models.append(GenerativeModelEntry(
                id=model_id, name=name, family=family, organization=org,
                release_date=date, legal_category="Research", modality="video",
                known_artifacts=["boundary_artifacts", "temporal_inconsistency"],
            ))
            model_id += 1

        for i in range(model_id, 350):
            models.append(GenerativeModelEntry(
                id=i, name=f"FaceSwap-Model-{i:03d}", family="FaceSwap",
                organization="Various", release_date="2023-01", legal_category="Research",
                modality="video",
            ))
        model_id = max(model_id, 350)

        # ── Video Generation (50개) ──
        video_models = [
            ("Sora", "Diffusion-DiT", "OpenAI", "2024-02", "Commercial"),
            ("Sora-Turbo", "Diffusion-DiT", "OpenAI", "2025-03", "Commercial"),
            ("Runway-Gen2", "Diffusion-UNet", "Runway", "2023-06", "Commercial"),
            ("Runway-Gen3-Alpha", "Diffusion-DiT", "Runway", "2024-06", "Commercial"),
            ("Pika-v1", "Diffusion-DiT", "Pika Labs", "2023-12", "Commercial"),
            ("Pika-v2", "Diffusion-DiT", "Pika Labs", "2025-01", "Commercial"),
            ("Kling-v1", "Diffusion-DiT", "Kuaishou", "2024-06", "Commercial"),
            ("Kling-v1.5", "Diffusion-DiT", "Kuaishou", "2024-10", "Commercial"),
            ("HailuoAI-MiniMax", "Diffusion-DiT", "MiniMax", "2024-09", "Commercial"),
            ("CogVideoX", "Diffusion-DiT", "Zhipu AI", "2024-08", "Open-Source"),
            ("Wan2.1", "Diffusion-DiT", "Alibaba", "2025-02", "Open-Source"),
            ("Veo", "Diffusion-DiT", "Google DeepMind", "2024-05", "Commercial"),
            ("Veo-2", "Diffusion-DiT", "Google DeepMind", "2024-12", "Commercial"),
            ("StableVideo", "Diffusion-UNet", "Stability AI", "2023-11", "Research"),
            ("LumaLabs-DreamMachine", "Diffusion-DiT", "Luma AI", "2024-06", "Commercial"),
        ]
        for name, family, org, date, legal in video_models:
            models.append(GenerativeModelEntry(
                id=model_id, name=name, family=family, organization=org,
                release_date=date, legal_category=legal, modality="video",
                known_artifacts=["temporal_flicker", "motion_artifacts"],
            ))
            model_id += 1

        for i in range(model_id, 400):
            models.append(GenerativeModelEntry(
                id=i, name=f"Video-Model-{i:03d}", family="Diffusion-DiT",
                organization="Various", release_date="2024-01", legal_category="Research",
                modality="video",
            ))
        model_id = max(model_id, 400)

        # ── Audio/TTS 모델 (50개) ──
        audio_models = [
            ("WaveGAN", "AudioGAN", "Chris Donahue", "2019-02"),
            ("WaveRNN", "TTS-Neural", "DeepMind", "2018-02"),
            ("Tacotron2", "TTS-Neural", "Google", "2018-02"),
            ("VITS", "TTS-Neural", "Various", "2021-06"),
            ("VITS2", "TTS-Neural", "Various", "2023-07"),
            ("Bark", "TTS-Neural", "Suno AI", "2023-04"),
            ("VALL-E", "TTS-Neural", "Microsoft", "2023-01"),
            ("VALL-E-X", "TTS-Neural", "Microsoft", "2023-03"),
            ("XTTS-v2", "TTS-Neural", "Coqui AI", "2023-11"),
            ("Tortoise-TTS", "TTS-Neural", "James Betker", "2022-04"),
            ("ElevenLabs-v1", "TTS-Neural", "ElevenLabs", "2023-01"),
            ("ElevenLabs-v2", "TTS-Neural", "ElevenLabs", "2024-01"),
            ("OpenVoice", "TTS-Neural", "MyShell AI", "2023-12"),
            ("OpenVoice-v2", "TTS-Neural", "MyShell AI", "2024-04"),
            ("CosyVoice", "TTS-Neural", "Alibaba", "2024-07"),
            ("F5-TTS", "TTS-Neural", "Various", "2024-10"),
            ("MeloTTS", "TTS-Neural", "MyShell AI", "2024-02"),
            ("StyleTTS2", "TTS-Neural", "Various", "2023-06"),
            ("Voicebox", "TTS-Neural", "Meta AI", "2023-06"),
            ("AudioLDM", "AudioGAN", "Various", "2023-01"),
            ("AudioLDM-2", "AudioGAN", "Various", "2023-08"),
            ("MusicGen", "Autoregressive", "Meta AI", "2023-06"),
            ("MusicLM", "Autoregressive", "Google", "2023-01"),
            ("Udio", "Autoregressive", "Udio", "2024-04"),
            ("Suno-v3", "Autoregressive", "Suno AI", "2024-03"),
        ]
        for name, family, org, date in audio_models:
            models.append(GenerativeModelEntry(
                id=model_id, name=name, family=family, organization=org,
                release_date=date, legal_category="Research", modality="audio",
                known_artifacts=["vocoder_artifacts", "spectral_gaps"],
            ))
            model_id += 1

        for i in range(model_id, 450):
            models.append(GenerativeModelEntry(
                id=i, name=f"Audio-Model-{i:03d}", family="TTS-Neural",
                organization="Various", release_date="2024-01", legal_category="Research",
                modality="audio",
            ))
        model_id = max(model_id, 450)

        # ── Text/LLM 모델 (50개) ──
        text_models = [
            ("GPT-4", "LLM-Text", "OpenAI", "2023-03"),
            ("GPT-4o", "LLM-Text", "OpenAI", "2024-05"),
            ("GPT-4o-mini", "LLM-Text", "OpenAI", "2024-07"),
            ("GPT-3.5-Turbo", "LLM-Text", "OpenAI", "2022-11"),
            ("Claude-3-Opus", "LLM-Text", "Anthropic", "2024-03"),
            ("Claude-3.5-Sonnet", "LLM-Text", "Anthropic", "2024-06"),
            ("Claude-3.5-Haiku", "LLM-Text", "Anthropic", "2024-10"),
            ("Gemini-1.5-Pro", "LLM-Text", "Google DeepMind", "2024-02"),
            ("Gemini-2.0-Flash", "LLM-Text", "Google DeepMind", "2024-12"),
            ("Llama-2-70B", "LLM-Text", "Meta AI", "2023-07"),
            ("Llama-3-70B", "LLM-Text", "Meta AI", "2024-04"),
            ("Llama-3.1-405B", "LLM-Text", "Meta AI", "2024-07"),
            ("Llama-3.2-90B-Vision", "LLM-Text", "Meta AI", "2024-09"),
            ("Mistral-Large", "LLM-Text", "Mistral AI", "2024-02"),
            ("Mixtral-8x22B", "LLM-Text", "Mistral AI", "2024-04"),
            ("Qwen-2.5-72B", "LLM-Text", "Alibaba", "2024-09"),
            ("DeepSeek-V3", "LLM-Text", "DeepSeek", "2024-12"),
            ("DeepSeek-R1", "LLM-Text", "DeepSeek", "2025-01"),
            ("Yi-34B", "LLM-Text", "01.AI", "2023-11"),
            ("Command-R-Plus", "LLM-Text", "Cohere", "2024-04"),
        ]
        for name, family, org, date in text_models:
            models.append(GenerativeModelEntry(
                id=model_id, name=name, family=family, organization=org,
                release_date=date, legal_category="Commercial", modality="text",
                known_artifacts=["statistical_patterns", "perplexity_anomalies"],
            ))
            model_id += 1

        for i in range(model_id, 500):
            models.append(GenerativeModelEntry(
                id=i, name=f"LLM-Model-{i:03d}", family="LLM-Text",
                organization="Various", release_date="2024-01", legal_category="Research",
                modality="text",
            ))
        model_id = max(model_id, 500)

        return models

    def save(self):
        """레지스트리를 JSON으로 저장"""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "version": "1.0",
            "total_models": len(self._registry),
            "families": list(self._family_index.keys()),
            "models": [asdict(m) for m in self._registry.values()],
        }
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info(f"Model registry saved: {len(self._registry)} models → {self._path}")

    def get_model(self, model_id: int) -> Optional[GenerativeModelEntry]:
        return self._registry.get(model_id)

    def get_model_by_name(self, name: str) -> Optional[GenerativeModelEntry]:
        mid = self._name_index.get(name)
        return self._registry.get(mid) if mid is not None else None

    def add_model(self, name: str, family: str, organization: str,
                  release_date: str = "", modality: str = "image",
                  legal_category: str = "Open-Source",
                  known_artifacts: List[str] = None) -> int:
        """동적으로 모델을 레지스트리에 추가. 중복이면 기존 ID 반환."""
        # Duplicate check by name
        for mid, m in self._registry.items():
            if m.name.lower() == name.lower():
                return mid  # Already exists

        new_id = max(self._registry.keys(), default=0) + 1
        entry = GenerativeModelEntry(
            id=new_id, name=name, family=family, organization=organization,
            release_date=release_date, modality=modality,
            legal_category=legal_category,
            known_artifacts=known_artifacts or [],
        )
        self._registry[new_id] = entry
        if family not in self._family_index:
            self._family_index[family] = []
        self._family_index[family].append(new_id)
        return new_id

    def ingest_from_crawl(self, crawl_items: List[Dict]) -> int:
        """크롤링된 위협 인텔리전스 항목에서 생성 모델을 레지스트리에 추가."""
        added = 0
        for item in crawl_items:
            source = item.get("source", "")
            category = item.get("category", "")
            title = item.get("title", "")
            tags = item.get("tags", [])

            # Only add generation/model category from HuggingFace
            if source != "huggingface" or category not in ("generation", "model"):
                continue

            # Determine family from tags
            if any("diffusion" in t.lower() for t in tags + [title]):
                family = "Diffusion-UNet"
            elif any("gan" in t.lower() for t in tags):
                family = "GAN-StyleGAN"
            elif any("tts" in t.lower() or "text-to-speech" in t.lower() for t in tags + [title]):
                family = "TTS-Neural"
            elif any("voice" in t.lower() or "audio" in t.lower() for t in tags + [title]):
                family = "AudioGAN"
            else:
                family = "Hybrid"

            # Determine modality
            pipeline_tag = ""
            for tag in tags:
                if tag in ("text-to-image", "image-to-image"):
                    pipeline_tag = "image"
                elif tag in ("text-to-video", "image-to-video"):
                    pipeline_tag = "video"
                elif tag in ("text-to-speech", "text-to-audio"):
                    pipeline_tag = "audio"

            modality = pipeline_tag or "image"
            org = title.split("/")[0] if "/" in title else "Community"

            mid = self.add_model(
                name=title,
                family=family,
                organization=org,
                modality=modality,
                legal_category="Open-Source",
                known_artifacts=["crawled_from_huggingface"],
            )
            if mid > 500:  # New addition (IDs > 500 are new)
                added += 1

        if added > 0:
            logger.info(f"TGD Registry: {added} models added from crawl (total: {len(self._registry)})")
        return added

    def get_all_models(self) -> List[GenerativeModelEntry]:
        """전체 모델 목록 반환."""
        return sorted(self._registry.values(), key=lambda m: m.name.lower())

    def get_family_models(self, family: str) -> List[GenerativeModelEntry]:
        ids = self._family_index.get(family, [])
        return [self._registry[i] for i in ids if i in self._registry]

    def search(self, query: str) -> List[GenerativeModelEntry]:
        """모델명/조직명 검색"""
        q = query.lower()
        return [
            m for m in self._registry.values()
            if q in m.name.lower() or q in m.organization.lower()
        ]

    @property
    def total_models(self) -> int:
        return len(self._registry)

    @property
    def families(self) -> List[str]:
        return list(self._family_index.keys())

    def get_stats(self) -> Dict[str, Any]:
        """레지스트리 통계"""
        modality_counts = {}
        family_counts = {}
        legal_counts = {}
        for m in self._registry.values():
            modality_counts[m.modality] = modality_counts.get(m.modality, 0) + 1
            family_counts[m.family] = family_counts.get(m.family, 0) + 1
            legal_counts[m.legal_category] = legal_counts.get(m.legal_category, 0) + 1

        return {
            "total_models": len(self._registry),
            "total_families": len(self._family_index),
            "modality_distribution": modality_counts,
            "family_distribution": family_counts,
            "legal_distribution": legal_counts,
        }


# 싱글톤
_registry_instance: Optional[TGDModelRegistry] = None


def get_model_registry(path: Optional[str] = None) -> TGDModelRegistry:
    global _registry_instance
    if _registry_instance is None:
        _registry_instance = TGDModelRegistry(path)
    return _registry_instance
