"""
a2a_orchestrator.py - Google ADK-Inspired A2A Protocol + Hierarchical Agent Tree Orchestrator

Implements the Agent-to-Agent (A2A) protocol for TruthLens distributed agent architecture.
Inspired by Google ADK's hierarchical agent tree and A2A inter-agent communication patterns,
built natively using asyncio and aiohttp without requiring the Google ADK dependency.

Architecture:
    TruthLens Root Orchestrator
    +-- Visual Analysis Cluster
    |   +-- VLM Analyzer
    |   +-- GAN Fingerprint Detector
    |   +-- Frequency Analyzer
    |   +-- Blending Detector
    +-- Audio Analysis Cluster
    |   +-- Voice Clone Detector
    |   +-- Lip-Sync Analyzer
    |   +-- Vocoder Identifier
    +-- Biological Analysis Cluster
    |   +-- rPPG Analyzer
    |   +-- Eye Blink Detector
    |   +-- Micro Expression Analyzer
    +-- Verdict Deliberation
    |   +-- CrewAI Panel (12 experts)
    |   +-- AutoGen Debate (9 agents)
    +-- External Agents (A2A protocol)
        +-- Fact-Check Agent (configurable endpoint)
        +-- Content Provenance Agent (configurable endpoint)

Key concepts:
- AgentNode: A node in the hierarchical agent tree with capabilities and metrics.
- A2AMessage: Standardized message format for inter-agent communication.
- A2AOrchestrator: Manages the agent tree, dispatches tasks, and handles routing.
- A2AServer: Exposes TruthLens as an A2A-compatible service endpoint.
- A2AClient: Connects to external A2A-compatible agents.

Usage:
    from agents.a2a_orchestrator import get_a2a_orchestrator, A2A_AVAILABLE

    orchestrator = get_a2a_orchestrator()
    if A2A_AVAILABLE:
        tree = orchestrator.get_agent_tree()
        status = orchestrator.get_cluster_status()
"""

import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import (
    Any,
    Callable,
    Coroutine,
    Dict,
    List,
    Literal,
    Optional,
    Set,
    Tuple,
    Union,
)

import yaml
from loguru import logger

# Optional aiohttp import — A2A server/client features require it,
# but the orchestrator tree can work without it.
_AIOHTTP_AVAILABLE = False
try:
    import aiohttp
    from aiohttp import web

    _AIOHTTP_AVAILABLE = True
except ImportError:
    logger.info("aiohttp not installed — A2A server/client features disabled")


# ---------------------------------------------------------------------------
# Configuration helpers
# ---------------------------------------------------------------------------

def _load_agents_config() -> Dict[str, Any]:
    """Load agent configuration from agents_config.yaml.

    Searches in the canonical config path relative to this module's location
    inside ``services/ai-core/src/agents/``.
    """
    config_path = Path(__file__).resolve().parent.parent / "config" / "agents_config.yaml"
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as fh:
            return yaml.safe_load(fh) or {}
    # Fallback: project-level config
    project_config = Path(__file__).resolve().parent.parent.parent.parent.parent / "config" / "agents_config.yaml"
    if project_config.exists():
        with open(project_config, "r", encoding="utf-8") as fh:
            return yaml.safe_load(fh) or {}
    logger.warning("agents_config.yaml not found — using defaults for A2A orchestrator")
    return {}


def _load_a2a_config() -> Dict[str, Any]:
    """Extract the ``a2a`` section from the agents config.

    Returns a dict with sensible defaults when the section is absent.
    """
    full_config = _load_agents_config()
    defaults: Dict[str, Any] = {
        "enabled": True,
        "server_port": 8001,
        "server_host": "0.0.0.0",
        "external_agents": [],
        "cluster_config": {},
        "heartbeat_interval_sec": 30,
        "task_timeout_sec": 120,
        "max_retries": 2,
        "broadcast_timeout_sec": 10,
    }
    a2a_section = full_config.get("a2a", {})
    defaults.update(a2a_section)
    return defaults


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class AgentNode:
    """A node in the hierarchical agent tree.

    Each node represents an agent (or cluster of agents) with a well-defined
    set of capabilities and runtime metrics.

    Attributes:
        name: Human-readable agent name.
        agent_type: One of ``analysis``, ``deliberation``, ``routing``, ``external``.
        capabilities: List of capability tags (e.g. ``["gan_fingerprint", "frequency"]``).
        sub_agents: Child agents in the tree hierarchy.
        endpoint: HTTP(S) endpoint for remote / external agents. ``None`` for local agents.
        status: Current operational status.
        metrics: Runtime performance metrics.
        metadata: Arbitrary extra metadata (version, model name, etc.).
    """

    name: str
    agent_type: Literal["analysis", "deliberation", "routing", "external"]
    capabilities: List[str] = field(default_factory=list)
    sub_agents: List["AgentNode"] = field(default_factory=list)
    endpoint: Optional[str] = None
    status: Literal["active", "inactive", "busy", "error"] = "active"
    metrics: Dict[str, Any] = field(default_factory=lambda: {
        "latency_ms": 0.0,
        "success_rate": 1.0,
        "total_calls": 0,
        "last_call_ts": None,
        "error_count": 0,
    })
    metadata: Dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def record_call(self, latency_ms: float, success: bool) -> None:
        """Update rolling metrics after a call completes."""
        self.metrics["total_calls"] += 1
        self.metrics["last_call_ts"] = datetime.now(timezone.utc).isoformat()
        if not success:
            self.metrics["error_count"] += 1
        total = self.metrics["total_calls"]
        errors = self.metrics["error_count"]
        self.metrics["success_rate"] = round((total - errors) / total, 4) if total > 0 else 1.0
        # Exponential moving average for latency
        alpha = 0.3
        prev = self.metrics["latency_ms"]
        self.metrics["latency_ms"] = round(alpha * latency_ms + (1 - alpha) * prev, 2)

    def to_dict(self, include_children: bool = True) -> Dict[str, Any]:
        """Serialize to a JSON-compatible dictionary."""
        result: Dict[str, Any] = {
            "name": self.name,
            "agent_type": self.agent_type,
            "capabilities": self.capabilities,
            "endpoint": self.endpoint,
            "status": self.status,
            "metrics": dict(self.metrics),
            "metadata": dict(self.metadata),
        }
        if include_children:
            child_list = [child.to_dict() for child in self.sub_agents]
            result["sub_agents"] = child_list
            result["children"] = child_list  # alias for dashboard compatibility
        return result

    def find_agent(self, name: str) -> Optional["AgentNode"]:
        """Recursively search for an agent by name."""
        if self.name == name:
            return self
        for child in self.sub_agents:
            found = child.find_agent(name)
            if found is not None:
                return found
        return None

    def collect_all(self) -> List["AgentNode"]:
        """Return a flat list of this node and all descendants."""
        result: List["AgentNode"] = [self]
        for child in self.sub_agents:
            result.extend(child.collect_all())
        return result


@dataclass
class A2AMessage:
    """Standardized A2A protocol message format.

    Follows the request-response pattern where ``correlation_id`` links a
    response back to its originating request.

    Attributes:
        message_id: Unique identifier for this message.
        sender: Name or identifier of the sending agent.
        receiver: Name or identifier of the target agent / cluster.
        message_type: Semantic type of the message.
        payload: Arbitrary data payload.
        timestamp: UTC datetime when the message was created.
        correlation_id: Links response messages to their originating request.
        priority: 0 = low, 1 = normal, 2 = high, 3 = critical.
    """

    message_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    sender: str = ""
    receiver: str = ""
    message_type: Literal[
        "task_request",
        "task_response",
        "status_query",
        "status_response",
        "handoff",
        "broadcast",
    ] = "task_request"
    payload: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    correlation_id: Optional[str] = None
    priority: int = 1  # 0=low, 1=normal, 2=high, 3=critical

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to a JSON-compatible dictionary."""
        return {
            "message_id": self.message_id,
            "sender": self.sender,
            "receiver": self.receiver,
            "message_type": self.message_type,
            "payload": self.payload,
            "timestamp": self.timestamp.isoformat(),
            "correlation_id": self.correlation_id,
            "priority": self.priority,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "A2AMessage":
        """Deserialize from a dictionary (e.g. incoming JSON)."""
        ts = data.get("timestamp")
        if isinstance(ts, str):
            try:
                ts = datetime.fromisoformat(ts)
            except (ValueError, TypeError):
                ts = datetime.now(timezone.utc)
        elif not isinstance(ts, datetime):
            ts = datetime.now(timezone.utc)

        return cls(
            message_id=data.get("message_id", str(uuid.uuid4())),
            sender=data.get("sender", ""),
            receiver=data.get("receiver", ""),
            message_type=data.get("message_type", "task_request"),
            payload=data.get("payload", {}),
            timestamp=ts,
            correlation_id=data.get("correlation_id"),
            priority=int(data.get("priority", 1)),
        )


# ---------------------------------------------------------------------------
# A2A Orchestrator — hierarchical agent tree
# ---------------------------------------------------------------------------

class A2AOrchestrator:
    """Hierarchical agent tree orchestrator with A2A protocol support.

    Builds and manages TruthLens' agent tree, dispatches tasks to the
    appropriate cluster, and handles inter-agent messaging including
    communication with external A2A-compatible agents.
    """

    def __init__(self) -> None:
        self._config = _load_a2a_config()
        self._enabled = self._config.get("enabled", True)
        self._task_timeout = self._config.get("task_timeout_sec", 120)
        self._max_retries = self._config.get("max_retries", 2)
        self._broadcast_timeout = self._config.get("broadcast_timeout_sec", 10)

        # Message bus: message_id -> asyncio.Future for request/response tracking
        self._pending_responses: Dict[str, asyncio.Future] = {}

        # Message handlers registered by agent name
        self._message_handlers: Dict[str, Callable[..., Coroutine]] = {}

        # Message log for audit trail
        self._message_log: List[Dict[str, Any]] = []
        self._max_log_size = 500

        # Build the agent tree
        self._root = self._build_agent_tree()

        # Register external agents from config
        self._register_configured_external_agents()

        # A2A server and client references (lazily initialized)
        self._server: Optional["A2AServer"] = None
        self._external_clients: Dict[str, "A2AClient"] = {}

        logger.info(
            f"A2A Orchestrator initialized: enabled={self._enabled}, "
            f"agents={len(self._root.collect_all())}, "
            f"external={len(self._get_external_cluster().sub_agents)}"
        )

    # ------------------------------------------------------------------
    # Agent tree construction
    # ------------------------------------------------------------------

    def _build_agent_tree(self) -> AgentNode:
        """Construct the full hierarchical agent tree.

        Returns the root orchestrator node with all clusters and leaf agents
        assembled according to the TruthLens architecture.
        """
        cluster_config = self._config.get("cluster_config", {})

        # -- Visual Analysis Cluster ----------------------------------------
        visual_cluster = AgentNode(
            name="Visual Analysis Cluster",
            agent_type="analysis",
            capabilities=["visual", "image", "video", "face_detection"],
            sub_agents=[
                AgentNode(
                    name="VLM Analyzer",
                    agent_type="analysis",
                    capabilities=["vlm", "face_anomaly", "gan_detection", "frame_analysis"],
                    metadata={
                        "model": "llava / OpenCV fallback",
                        "description": "Vision-Language Model for frame-level deepfake detection",
                    },
                ),
                AgentNode(
                    name="GAN Fingerprint Detector",
                    agent_type="analysis",
                    capabilities=["gan_fingerprint", "spectral_analysis", "architecture_classification"],
                    metadata={
                        "description": "Detects GAN-specific spectral fingerprints and classifies source architecture",
                    },
                ),
                AgentNode(
                    name="Frequency Analyzer",
                    agent_type="analysis",
                    capabilities=["fft", "dct", "wavelet", "frequency_domain"],
                    metadata={
                        "description": "FFT/DCT/wavelet frequency-domain analysis for synthetic artifacts",
                    },
                ),
                AgentNode(
                    name="Blending Detector",
                    agent_type="analysis",
                    capabilities=["blending_boundary", "face_swap", "inpainting"],
                    metadata={
                        "description": "Detects face-swap blending boundaries and inpainting artifacts",
                    },
                ),
            ],
            metadata=cluster_config.get("visual", {}),
        )

        # -- Audio Analysis Cluster -----------------------------------------
        audio_cluster = AgentNode(
            name="Audio Analysis Cluster",
            agent_type="analysis",
            capabilities=["audio", "voice", "speech", "spectral"],
            sub_agents=[
                AgentNode(
                    name="Voice Clone Detector",
                    agent_type="analysis",
                    capabilities=["voice_clone", "tts_detection", "ssl_embedding", "speaker_verification"],
                    metadata={
                        "description": "SSL-based voice cloning and TTS detection (Wav2Vec2, HuBERT, WavLM)",
                    },
                ),
                AgentNode(
                    name="Lip-Sync Analyzer",
                    agent_type="analysis",
                    capabilities=["lip_sync", "av_sync", "temporal_alignment"],
                    metadata={
                        "description": "LipForensics and SyncNet-based lip manipulation detection",
                    },
                ),
                AgentNode(
                    name="Vocoder Identifier",
                    agent_type="analysis",
                    capabilities=["vocoder_fingerprint", "tts_system_id", "waveform_analysis"],
                    metadata={
                        "description": "Identifies source vocoder and TTS system from waveform fingerprints",
                    },
                ),
            ],
            metadata=cluster_config.get("audio", {}),
        )

        # -- Biological Analysis Cluster ------------------------------------
        biological_cluster = AgentNode(
            name="Biological Analysis Cluster",
            agent_type="analysis",
            capabilities=["biological", "physiological", "biometric"],
            sub_agents=[
                AgentNode(
                    name="rPPG Analyzer",
                    agent_type="analysis",
                    capabilities=["rppg", "heart_rate", "hrv", "blood_flow"],
                    metadata={
                        "description": "Remote photoplethysmography (rPPG) heart rate and HRV analysis",
                    },
                ),
                AgentNode(
                    name="Eye Blink Detector",
                    agent_type="analysis",
                    capabilities=["eye_blink", "blink_rate", "blink_pattern"],
                    metadata={
                        "description": "Eye blink frequency and pattern anomaly detection via MediaPipe",
                    },
                ),
                AgentNode(
                    name="Micro Expression Analyzer",
                    agent_type="analysis",
                    capabilities=["micro_expression", "facial_action_units", "emotion_consistency"],
                    metadata={
                        "description": "Facial action unit and micro-expression temporal consistency analysis",
                    },
                ),
            ],
            metadata=cluster_config.get("biological", {}),
        )

        # -- Verdict Deliberation -------------------------------------------
        verdict_cluster = AgentNode(
            name="Verdict Deliberation",
            agent_type="deliberation",
            capabilities=["verdict", "consensus", "debate", "multi_expert"],
            sub_agents=[
                AgentNode(
                    name="CrewAI Panel",
                    agent_type="deliberation",
                    capabilities=["crewai", "multi_expert", "sequential_deliberation", "hierarchical"],
                    metadata={
                        "expert_count": 12,
                        "description": "CrewAI crew of 12 specialist experts for structured deliberation",
                    },
                ),
                AgentNode(
                    name="AutoGen Debate",
                    agent_type="deliberation",
                    capabilities=["autogen", "adversarial_debate", "groupchat", "prosecutor_defense"],
                    metadata={
                        "agent_count": 9,
                        "description": "AutoGen adversarial debate between prosecutor and defense agents",
                    },
                ),
            ],
            metadata=cluster_config.get("verdict", {}),
        )

        # -- External Agents (A2A protocol) ---------------------------------
        external_cluster = AgentNode(
            name="External Agents",
            agent_type="external",
            capabilities=["a2a", "external", "federation"],
            sub_agents=[
                AgentNode(
                    name="Fact-Check Agent",
                    agent_type="external",
                    capabilities=["fact_check", "claim_verification", "source_verification"],
                    endpoint=None,  # Configured at runtime
                    status="inactive",
                    metadata={
                        "description": "External fact-checking agent (configurable endpoint)",
                        "protocol": "a2a",
                    },
                ),
                AgentNode(
                    name="Content Provenance Agent",
                    agent_type="external",
                    capabilities=["c2pa", "content_provenance", "watermark_detection", "origin_tracing"],
                    endpoint=None,  # Configured at runtime
                    status="inactive",
                    metadata={
                        "description": "External content provenance and C2PA verification agent",
                        "protocol": "a2a",
                    },
                ),
            ],
            metadata=cluster_config.get("external", {}),
        )

        # -- Root Orchestrator -----------------------------------------------
        root = AgentNode(
            name="TruthLens Root Orchestrator",
            agent_type="routing",
            capabilities=[
                "orchestration", "routing", "task_dispatch", "a2a_protocol",
                "deepfake_detection", "media_forensics",
            ],
            sub_agents=[
                visual_cluster,
                audio_cluster,
                biological_cluster,
                verdict_cluster,
                external_cluster,
            ],
            metadata={
                "version": "3.0.0",
                "protocol": "a2a",
                "description": "TruthLens hierarchical agent tree root orchestrator",
            },
        )

        return root

    def _get_external_cluster(self) -> AgentNode:
        """Return the External Agents cluster node."""
        for child in self._root.sub_agents:
            if child.name == "External Agents":
                return child
        # Should never happen; create a minimal fallback
        fallback = AgentNode(
            name="External Agents",
            agent_type="external",
            capabilities=["a2a", "external"],
        )
        self._root.sub_agents.append(fallback)
        return fallback

    def _register_configured_external_agents(self) -> None:
        """Register external agents defined in the YAML config.

        Each entry under ``a2a.external_agents`` should have:
          - name: str
          - endpoint: str
          - capabilities: list[str]
        """
        external_agents_config = self._config.get("external_agents", [])
        if not external_agents_config:
            return

        ext_cluster = self._get_external_cluster()
        existing_names: Set[str] = {a.name for a in ext_cluster.sub_agents}

        for agent_def in external_agents_config:
            name = agent_def.get("name", "")
            endpoint = agent_def.get("endpoint", "")
            caps = agent_def.get("capabilities", [])
            if not name or not endpoint:
                logger.warning(f"Skipping external agent with missing name/endpoint: {agent_def}")
                continue

            if name in existing_names:
                # Update the existing placeholder node
                existing_node = ext_cluster.find_agent(name)
                if existing_node is not None:
                    existing_node.endpoint = endpoint
                    existing_node.capabilities = list(set(existing_node.capabilities + caps))
                    existing_node.status = "active"
                    existing_node.metadata["configured"] = True
                    logger.info(f"Updated external agent from config: {name} -> {endpoint}")
            else:
                node = AgentNode(
                    name=name,
                    agent_type="external",
                    capabilities=caps,
                    endpoint=endpoint,
                    status="active",
                    metadata={
                        "protocol": "a2a",
                        "configured": True,
                        "description": f"External A2A agent: {name}",
                    },
                )
                ext_cluster.sub_agents.append(node)
                logger.info(f"Registered external agent from config: {name} -> {endpoint}")

    # ------------------------------------------------------------------
    # Cluster name resolution
    # ------------------------------------------------------------------

    _CLUSTER_ALIASES: Dict[str, str] = {
        "visual": "Visual Analysis Cluster",
        "audio": "Audio Analysis Cluster",
        "biological": "Biological Analysis Cluster",
        "bio": "Biological Analysis Cluster",
        "verdict": "Verdict Deliberation",
        "deliberation": "Verdict Deliberation",
        "external": "External Agents",
        "a2a": "External Agents",
    }

    def _resolve_cluster(self, target: str) -> Optional[AgentNode]:
        """Resolve a cluster by exact name or alias."""
        canonical = self._CLUSTER_ALIASES.get(target.lower(), target)
        return self._root.find_agent(canonical)

    # ------------------------------------------------------------------
    # Task dispatch
    # ------------------------------------------------------------------

    async def dispatch_task(
        self,
        task: Dict[str, Any],
        target_cluster: str,
        priority: int = 1,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Dispatch a task to a specific agent cluster.

        Args:
            task: Task payload containing the analysis parameters.
            target_cluster: Name or alias of the target cluster
                (e.g. ``"visual"``, ``"audio"``, ``"biological"``).
            priority: Message priority (0-3).
            timeout: Per-task timeout in seconds. Defaults to config value.

        Returns:
            A dictionary with the dispatch result containing at least
            ``status``, ``cluster``, and ``responses`` keys.

        Raises:
            ValueError: If the target cluster cannot be resolved.
        """
        timeout = timeout or self._task_timeout
        cluster = self._resolve_cluster(target_cluster)
        if cluster is None:
            raise ValueError(
                f"Unknown cluster: '{target_cluster}'. "
                f"Available: {list(self._CLUSTER_ALIASES.keys())}"
            )

        logger.info(
            f"Dispatching task to cluster '{cluster.name}' "
            f"(agents={len(cluster.sub_agents)}, priority={priority})"
        )

        message = A2AMessage(
            sender="TruthLens Root Orchestrator",
            receiver=cluster.name,
            message_type="task_request",
            payload=task,
            priority=priority,
        )
        self._log_message(message)

        # For external agents, use the A2A client
        if cluster.agent_type == "external":
            return await self._dispatch_to_external(cluster, message, timeout)

        # For local clusters, dispatch to each sub-agent concurrently
        return await self._dispatch_to_local_cluster(cluster, message, timeout)

    async def _dispatch_to_local_cluster(
        self,
        cluster: AgentNode,
        message: A2AMessage,
        timeout: float,
    ) -> Dict[str, Any]:
        """Fan out a task to all active sub-agents in a local cluster."""
        tasks: List[asyncio.Task] = []
        agent_names: List[str] = []

        for agent in cluster.sub_agents:
            if agent.status in ("inactive", "error"):
                logger.debug(f"Skipping inactive agent: {agent.name}")
                continue
            agent.status = "busy"
            agent_names.append(agent.name)
            tasks.append(
                asyncio.create_task(
                    self._execute_local_agent(agent, message),
                    name=f"a2a-dispatch-{agent.name}",
                )
            )

        if not tasks:
            return {
                "status": "no_active_agents",
                "cluster": cluster.name,
                "responses": [],
            }

        try:
            results = await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=True),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            logger.warning(f"Cluster dispatch timed out after {timeout}s: {cluster.name}")
            for agent in cluster.sub_agents:
                if agent.status == "busy":
                    agent.status = "active"
            return {
                "status": "timeout",
                "cluster": cluster.name,
                "responses": [],
                "timeout_sec": timeout,
            }

        responses: List[Dict[str, Any]] = []
        for agent_name, result in zip(agent_names, results):
            if isinstance(result, Exception):
                logger.error(f"Agent '{agent_name}' raised exception: {result}")
                responses.append({
                    "agent": agent_name,
                    "status": "error",
                    "error": str(result),
                })
            else:
                responses.append({
                    "agent": agent_name,
                    "status": "success",
                    "result": result,
                })

        return {
            "status": "complete",
            "cluster": cluster.name,
            "responses": responses,
            "agent_count": len(responses),
        }

    async def _execute_local_agent(
        self,
        agent: AgentNode,
        message: A2AMessage,
    ) -> Dict[str, Any]:
        """Execute a task on a local agent and update its metrics.

        If a handler is registered for the agent, invoke it.
        Otherwise return an acknowledgement with the agent's capabilities.
        """
        start_ms = time.monotonic() * 1000
        success = True
        try:
            handler = self._message_handlers.get(agent.name)
            if handler is not None:
                result = await handler(message.payload)
            else:
                # No concrete handler — return capability-based acknowledgement
                result = {
                    "agent": agent.name,
                    "capabilities": agent.capabilities,
                    "accepted": True,
                    "note": "No handler registered; task acknowledged but not executed.",
                }
            return result
        except Exception as exc:
            success = False
            agent.status = "error"
            raise exc
        finally:
            elapsed = time.monotonic() * 1000 - start_ms
            agent.record_call(elapsed, success)
            if agent.status == "busy":
                agent.status = "active"

    async def _dispatch_to_external(
        self,
        cluster: AgentNode,
        message: A2AMessage,
        timeout: float,
    ) -> Dict[str, Any]:
        """Send task to external agents via A2A HTTP protocol."""
        responses: List[Dict[str, Any]] = []

        for agent in cluster.sub_agents:
            if agent.status in ("inactive", "error") or not agent.endpoint:
                logger.debug(f"Skipping external agent without endpoint: {agent.name}")
                continue

            client = self._get_or_create_client(agent.name, agent.endpoint)
            start_ms = time.monotonic() * 1000
            try:
                result = await asyncio.wait_for(
                    client.send_task(message.payload),
                    timeout=timeout,
                )
                elapsed = time.monotonic() * 1000 - start_ms
                agent.record_call(elapsed, success=True)
                responses.append({
                    "agent": agent.name,
                    "status": "success",
                    "result": result,
                    "latency_ms": round(elapsed, 2),
                })
            except asyncio.TimeoutError:
                elapsed = time.monotonic() * 1000 - start_ms
                agent.record_call(elapsed, success=False)
                logger.warning(f"External agent '{agent.name}' timed out ({timeout}s)")
                responses.append({
                    "agent": agent.name,
                    "status": "timeout",
                    "timeout_sec": timeout,
                })
            except Exception as exc:
                elapsed = time.monotonic() * 1000 - start_ms
                agent.record_call(elapsed, success=False)
                logger.error(f"External agent '{agent.name}' error: {exc}")
                responses.append({
                    "agent": agent.name,
                    "status": "error",
                    "error": str(exc),
                })

        return {
            "status": "complete",
            "cluster": cluster.name,
            "responses": responses,
            "agent_count": len(responses),
        }

    # ------------------------------------------------------------------
    # Broadcasting
    # ------------------------------------------------------------------

    async def broadcast(
        self,
        message: A2AMessage,
        scope: str = "all",
    ) -> Dict[str, Any]:
        """Broadcast a message to all agents within a given scope.

        Args:
            message: The A2A message to broadcast.
            scope: Target scope — ``"all"`` for the entire tree, or a cluster
                name / alias to limit the broadcast.

        Returns:
            Summary of delivery results.
        """
        message.message_type = "broadcast"
        self._log_message(message)

        if scope.lower() == "all":
            targets = self._root.collect_all()
        else:
            cluster = self._resolve_cluster(scope)
            if cluster is None:
                logger.warning(f"Broadcast scope '{scope}' not found — broadcasting to root")
                targets = self._root.collect_all()
            else:
                targets = cluster.collect_all()

        logger.info(f"Broadcasting to {len(targets)} agent(s) in scope '{scope}'")

        delivery_results: List[Dict[str, Any]] = []
        tasks: List[asyncio.Task] = []

        for agent in targets:
            if agent.agent_type == "routing":
                continue  # Skip orchestrator nodes
            handler = self._message_handlers.get(agent.name)
            if handler is not None:
                tasks.append(
                    asyncio.create_task(
                        self._safe_broadcast_deliver(agent.name, handler, message.payload),
                        name=f"a2a-broadcast-{agent.name}",
                    )
                )
            else:
                delivery_results.append({
                    "agent": agent.name,
                    "status": "no_handler",
                })

        if tasks:
            try:
                results = await asyncio.wait_for(
                    asyncio.gather(*tasks, return_exceptions=True),
                    timeout=self._broadcast_timeout,
                )
                for result in results:
                    if isinstance(result, Exception):
                        delivery_results.append({"status": "error", "error": str(result)})
                    elif isinstance(result, dict):
                        delivery_results.append(result)
            except asyncio.TimeoutError:
                logger.warning("Broadcast timed out")

        return {
            "status": "broadcast_complete",
            "scope": scope,
            "total_targets": len(targets),
            "delivered": len([r for r in delivery_results if r.get("status") == "delivered"]),
            "results": delivery_results,
        }

    async def _safe_broadcast_deliver(
        self,
        agent_name: str,
        handler: Callable,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Safely deliver a broadcast to a single agent handler."""
        try:
            await handler(payload)
            return {"agent": agent_name, "status": "delivered"}
        except Exception as exc:
            return {"agent": agent_name, "status": "error", "error": str(exc)}

    # ------------------------------------------------------------------
    # External agent registration
    # ------------------------------------------------------------------

    def register_external_agent(
        self,
        name: str,
        endpoint: str,
        capabilities: List[str],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> AgentNode:
        """Register (or update) an external A2A-compatible agent at runtime.

        Args:
            name: Unique agent name.
            endpoint: HTTP(S) base URL of the remote agent.
            capabilities: List of capability tags.
            metadata: Optional extra metadata.

        Returns:
            The newly created or updated ``AgentNode``.
        """
        ext_cluster = self._get_external_cluster()
        existing = ext_cluster.find_agent(name)

        if existing is not None:
            existing.endpoint = endpoint
            existing.capabilities = list(set(existing.capabilities + capabilities))
            existing.status = "active"
            existing.metadata.update(metadata or {})
            logger.info(f"Updated external agent: {name} -> {endpoint}")
            return existing

        node = AgentNode(
            name=name,
            agent_type="external",
            capabilities=capabilities,
            endpoint=endpoint,
            status="active",
            metadata={
                "protocol": "a2a",
                "registered_at": datetime.now(timezone.utc).isoformat(),
                **(metadata or {}),
            },
        )
        ext_cluster.sub_agents.append(node)
        logger.info(f"Registered new external agent: {name} -> {endpoint}")
        return node

    def unregister_external_agent(self, name: str) -> bool:
        """Remove an external agent by name.

        Returns True if the agent was found and removed, False otherwise.
        """
        ext_cluster = self._get_external_cluster()
        for i, agent in enumerate(ext_cluster.sub_agents):
            if agent.name == name:
                ext_cluster.sub_agents.pop(i)
                # Clean up client if exists
                if name in self._external_clients:
                    del self._external_clients[name]
                logger.info(f"Unregistered external agent: {name}")
                return True
        return False

    # ------------------------------------------------------------------
    # A2A messaging
    # ------------------------------------------------------------------

    async def send_a2a_message(self, message: A2AMessage) -> Dict[str, Any]:
        """Send a message via the A2A protocol.

        For external agents with an HTTP endpoint, the message is sent over
        HTTP. For local agents with a registered handler, the handler is
        invoked directly.

        Args:
            message: The A2A message to send.

        Returns:
            A result dict with ``status`` and any response data.
        """
        self._log_message(message)
        target_agent = self._root.find_agent(message.receiver)

        if target_agent is None:
            logger.warning(f"A2A send: receiver '{message.receiver}' not found in agent tree")
            return {"status": "error", "error": f"Unknown receiver: {message.receiver}"}

        # External agent → HTTP
        if target_agent.agent_type == "external" and target_agent.endpoint:
            client = self._get_or_create_client(target_agent.name, target_agent.endpoint)
            try:
                if message.message_type == "task_request":
                    result = await client.send_task(message.payload)
                elif message.message_type == "status_query":
                    result = await client.get_status()
                else:
                    result = await client.send_task(message.to_dict())
                return {"status": "sent", "response": result}
            except Exception as exc:
                logger.error(f"A2A send to '{message.receiver}' failed: {exc}")
                return {"status": "error", "error": str(exc)}

        # Local agent → handler
        handler = self._message_handlers.get(message.receiver)
        if handler is not None:
            try:
                result = await handler(message.payload)
                return {"status": "delivered", "response": result}
            except Exception as exc:
                logger.error(f"A2A local handler for '{message.receiver}' failed: {exc}")
                return {"status": "error", "error": str(exc)}

        # No handler and no endpoint — acknowledge but cannot execute
        return {
            "status": "acknowledged",
            "note": f"Agent '{message.receiver}' exists but has no handler or endpoint.",
        }

    async def receive_a2a_message(self, message: A2AMessage) -> Dict[str, Any]:
        """Handle an incoming A2A message.

        Processes the message based on its type:
        - ``task_request``: Dispatch to the appropriate cluster or agent.
        - ``task_response``: Resolve a pending response future.
        - ``status_query``: Return the orchestrator or agent status.
        - ``status_response``: Forward to the requesting agent.
        - ``handoff``: Transfer task to a different agent.
        - ``broadcast``: Broadcast to the specified scope.

        Args:
            message: Incoming A2A message.

        Returns:
            Processing result dictionary.
        """
        self._log_message(message)
        logger.debug(
            f"Received A2A message: type={message.message_type}, "
            f"from={message.sender}, to={message.receiver}"
        )

        if message.message_type == "task_request":
            return await self._handle_task_request(message)
        elif message.message_type == "task_response":
            return self._handle_task_response(message)
        elif message.message_type == "status_query":
            return self._handle_status_query(message)
        elif message.message_type == "status_response":
            return self._handle_status_response(message)
        elif message.message_type == "handoff":
            return await self._handle_handoff(message)
        elif message.message_type == "broadcast":
            return await self.broadcast(message, scope=message.receiver or "all")
        else:
            logger.warning(f"Unknown A2A message type: {message.message_type}")
            return {"status": "error", "error": f"Unknown message type: {message.message_type}"}

    async def _handle_task_request(self, message: A2AMessage) -> Dict[str, Any]:
        """Route an incoming task request to the best matching cluster."""
        receiver = message.receiver
        target = self._resolve_cluster(receiver)

        if target is not None:
            return await self.dispatch_task(
                message.payload,
                target_cluster=target.name,
                priority=message.priority,
            )

        # Try capability-based routing
        required_caps = message.payload.get("required_capabilities", [])
        if required_caps:
            best_cluster = self._find_cluster_by_capabilities(required_caps)
            if best_cluster is not None:
                return await self.dispatch_task(
                    message.payload,
                    target_cluster=best_cluster.name,
                    priority=message.priority,
                )

        return {"status": "error", "error": f"Cannot route task to '{receiver}'"}

    def _handle_task_response(self, message: A2AMessage) -> Dict[str, Any]:
        """Resolve a pending response future if one exists for the correlation_id."""
        cid = message.correlation_id
        if cid and cid in self._pending_responses:
            future = self._pending_responses.pop(cid)
            if not future.done():
                future.set_result(message.payload)
            return {"status": "resolved", "correlation_id": cid}
        return {"status": "no_pending_request", "correlation_id": cid}

    def _handle_status_query(self, message: A2AMessage) -> Dict[str, Any]:
        """Return the status of the orchestrator or a specific agent."""
        target_name = message.payload.get("agent_name", "")
        if target_name:
            agent = self._root.find_agent(target_name)
            if agent is not None:
                return {"status": "ok", "agent": agent.to_dict(include_children=False)}
            return {"status": "not_found", "agent_name": target_name}
        return {"status": "ok", "orchestrator": self.get_cluster_status()}

    def _handle_status_response(self, message: A2AMessage) -> Dict[str, Any]:
        """Forward a status response to the correlation future if pending."""
        return self._handle_task_response(message)

    async def _handle_handoff(self, message: A2AMessage) -> Dict[str, Any]:
        """Transfer a task from one agent to another (handoff pattern)."""
        new_target = message.payload.get("handoff_to", "")
        task_data = message.payload.get("task", {})
        reason = message.payload.get("reason", "unspecified")

        logger.info(
            f"Handoff from '{message.sender}' to '{new_target}' — reason: {reason}"
        )

        if not new_target:
            return {"status": "error", "error": "handoff_to field is required"}

        handoff_message = A2AMessage(
            sender=message.sender,
            receiver=new_target,
            message_type="task_request",
            payload=task_data,
            correlation_id=message.correlation_id,
            priority=message.priority,
        )
        return await self.send_a2a_message(handoff_message)

    def _find_cluster_by_capabilities(self, required: List[str]) -> Optional[AgentNode]:
        """Find the cluster with the best capability overlap."""
        best_cluster: Optional[AgentNode] = None
        best_score = 0

        for cluster in self._root.sub_agents:
            all_caps: Set[str] = set()
            for agent in cluster.collect_all():
                all_caps.update(agent.capabilities)
            overlap = len(set(required) & all_caps)
            if overlap > best_score:
                best_score = overlap
                best_cluster = cluster

        return best_cluster

    # ------------------------------------------------------------------
    # Intelligent routing
    # ------------------------------------------------------------------

    def route_to_cluster(
        self,
        media_type: str,
        analysis_mode: str = "precise",
    ) -> List[str]:
        """Determine which clusters should process a given media type.

        Args:
            media_type: One of ``"video"``, ``"audio"``, ``"image"``.
            analysis_mode: One of ``"realtime"``, ``"fast"``, ``"precise"``, ``"forensic"``.

        Returns:
            Ordered list of cluster names (aliases) to invoke.
        """
        clusters: List[str] = []

        if media_type in ("video", "image"):
            clusters.append("visual")
        if media_type in ("video", "audio"):
            clusters.append("audio")
        if media_type == "video":
            clusters.append("biological")

        # In precise and forensic modes, always run verdict deliberation
        if analysis_mode in ("precise", "forensic"):
            clusters.append("verdict")

        # In forensic mode, also query external agents if available
        if analysis_mode == "forensic":
            ext_cluster = self._get_external_cluster()
            has_active_external = any(
                a.status == "active" and a.endpoint
                for a in ext_cluster.sub_agents
            )
            if has_active_external:
                clusters.append("external")

        logger.info(
            f"Route decision: media_type={media_type}, mode={analysis_mode} "
            f"-> clusters={clusters}"
        )
        return clusters

    # ------------------------------------------------------------------
    # Handler registration
    # ------------------------------------------------------------------

    def register_handler(
        self,
        agent_name: str,
        handler: Callable[..., Coroutine],
    ) -> None:
        """Register an async handler function for a named agent.

        When a task is dispatched to the agent, the handler will be invoked
        with the task payload as its argument.

        Args:
            agent_name: Name of the agent (must exist in the tree).
            handler: Async callable ``(payload: dict) -> dict``.
        """
        agent = self._root.find_agent(agent_name)
        if agent is None:
            logger.warning(
                f"Registering handler for unknown agent '{agent_name}' — "
                f"agent will be auto-created as inactive"
            )
        self._message_handlers[agent_name] = handler
        logger.debug(f"Handler registered for agent: {agent_name}")

    def unregister_handler(self, agent_name: str) -> bool:
        """Remove a previously registered handler."""
        if agent_name in self._message_handlers:
            del self._message_handlers[agent_name]
            return True
        return False

    # ------------------------------------------------------------------
    # Tree inspection and status
    # ------------------------------------------------------------------

    def get_agent_tree(self) -> Dict[str, Any]:
        """Return the full agent tree structure for dashboard visualization.

        Returns a nested dictionary representing every node in the tree
        with its status, capabilities, and metrics.
        """
        return self._root.to_dict()

    def get_cluster_status(self) -> Dict[str, Any]:
        """Return a summary of all cluster statuses.

        Returns:
            Dictionary keyed by cluster name with agent counts, status
            breakdown, and aggregate metrics.
        """
        result: Dict[str, Any] = {
            "orchestrator": {
                "name": self._root.name,
                "status": self._root.status,
                "total_agents": len(self._root.collect_all()),
                "enabled": self._enabled,
            },
            "clusters": {},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        for cluster in self._root.sub_agents:
            agents = cluster.sub_agents
            status_counts: Dict[str, int] = {
                "active": 0,
                "inactive": 0,
                "busy": 0,
                "error": 0,
            }
            total_calls = 0
            total_errors = 0

            for agent in agents:
                status_counts[agent.status] = status_counts.get(agent.status, 0) + 1
                total_calls += agent.metrics.get("total_calls", 0)
                total_errors += agent.metrics.get("error_count", 0)

            result["clusters"][cluster.name] = {
                "agent_type": cluster.agent_type,
                "capabilities": cluster.capabilities,
                "agent_count": len(agents),
                "status_breakdown": status_counts,
                "total_calls": total_calls,
                "success_rate": round(
                    (total_calls - total_errors) / total_calls, 4
                ) if total_calls > 0 else 1.0,
                "agents": [
                    {
                        "name": a.name,
                        "status": a.status,
                        "capabilities": a.capabilities,
                        "endpoint": a.endpoint,
                        "metrics": dict(a.metrics),
                    }
                    for a in agents
                ],
            }

        return result

    def get_agent_by_name(self, name: str) -> Optional[AgentNode]:
        """Look up an agent by name in the tree."""
        return self._root.find_agent(name)

    def get_all_capabilities(self) -> Dict[str, List[str]]:
        """Return a mapping of agent names to their capabilities."""
        result: Dict[str, List[str]] = {}
        for agent in self._root.collect_all():
            result[agent.name] = agent.capabilities
        return result

    # ------------------------------------------------------------------
    # Client management
    # ------------------------------------------------------------------

    def _get_or_create_client(self, name: str, endpoint: str) -> "A2AClient":
        """Get or lazily create an A2A client for a named external agent."""
        if name not in self._external_clients:
            self._external_clients[name] = A2AClient(endpoint, agent_name=name)
        return self._external_clients[name]

    # ------------------------------------------------------------------
    # Server lifecycle
    # ------------------------------------------------------------------

    async def start_server(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
    ) -> Optional["A2AServer"]:
        """Start the A2A HTTP server to receive external requests.

        Args:
            host: Bind host. Defaults to config value or ``"0.0.0.0"``.
            port: Bind port. Defaults to config value or ``8001``.

        Returns:
            The ``A2AServer`` instance, or ``None`` if aiohttp is unavailable.
        """
        if not _AIOHTTP_AVAILABLE:
            logger.warning("Cannot start A2A server: aiohttp not installed")
            return None

        host = host or self._config.get("server_host", "0.0.0.0")
        port = port or self._config.get("server_port", 8001)
        self._server = A2AServer(self, host=host, port=port)
        await self._server.start()
        return self._server

    async def stop_server(self) -> None:
        """Stop the A2A HTTP server if running."""
        if self._server is not None:
            await self._server.stop()
            self._server = None

    # ------------------------------------------------------------------
    # Message logging
    # ------------------------------------------------------------------

    def _log_message(self, message: A2AMessage) -> None:
        """Append a message to the internal audit log."""
        entry = {
            "message_id": message.message_id,
            "sender": message.sender,
            "receiver": message.receiver,
            "type": message.message_type,
            "priority": message.priority,
            "timestamp": message.timestamp.isoformat(),
        }
        self._message_log.append(entry)
        if len(self._message_log) > self._max_log_size:
            self._message_log = self._message_log[-self._max_log_size:]

    def get_message_log(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Return the most recent message log entries."""
        return self._message_log[-limit:]

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    async def shutdown(self) -> None:
        """Gracefully shut down the orchestrator, server, and clients."""
        logger.info("Shutting down A2A Orchestrator...")
        await self.stop_server()

        # Close all external clients
        for name, client in self._external_clients.items():
            try:
                await client.close()
            except Exception as exc:
                logger.debug(f"Error closing client for '{name}': {exc}")
        self._external_clients.clear()

        # Cancel pending futures
        for mid, future in self._pending_responses.items():
            if not future.done():
                future.cancel()
        self._pending_responses.clear()

        # Mark all agents as inactive
        for agent in self._root.collect_all():
            agent.status = "inactive"

        logger.info("A2A Orchestrator shutdown complete")


# ---------------------------------------------------------------------------
# A2A Server — expose TruthLens as an A2A-compatible service
# ---------------------------------------------------------------------------

class A2AServer:
    """HTTP server that exposes TruthLens as an A2A-compatible service.

    Endpoints:
        POST /a2a/task         — Receive an analysis task from an external agent.
        GET  /a2a/status       — Return agent status and capabilities.
        POST /a2a/result       — Receive results sent back by an external agent.
        GET  /a2a/capabilities — List available detection capabilities.
        GET  /a2a/tree         — Return the full agent tree (dashboard).
        POST /a2a/register     — Register a new external agent dynamically.
        POST /a2a/message      — Generic A2A message ingestion endpoint.
    """

    def __init__(
        self,
        orchestrator: A2AOrchestrator,
        host: str = "0.0.0.0",
        port: int = 8001,
    ) -> None:
        if not _AIOHTTP_AVAILABLE:
            raise RuntimeError("aiohttp is required for A2AServer")

        self._orchestrator = orchestrator
        self._host = host
        self._port = port
        self._app: Optional[web.Application] = None
        self._runner: Optional[web.AppRunner] = None
        self._site: Optional[web.TCPSite] = None

    async def start(self) -> None:
        """Start the A2A HTTP server."""
        self._app = web.Application()
        self._setup_routes()

        self._runner = web.AppRunner(self._app)
        await self._runner.setup()
        self._site = web.TCPSite(self._runner, self._host, self._port)
        await self._site.start()
        logger.info(f"A2A Server started on {self._host}:{self._port}")

    async def stop(self) -> None:
        """Stop the A2A HTTP server."""
        if self._site is not None:
            await self._site.stop()
        if self._runner is not None:
            await self._runner.cleanup()
        self._app = None
        self._runner = None
        self._site = None
        logger.info("A2A Server stopped")

    def _setup_routes(self) -> None:
        """Register all A2A HTTP endpoints."""
        assert self._app is not None
        self._app.router.add_post("/a2a/task", self._handle_task)
        self._app.router.add_get("/a2a/status", self._handle_status)
        self._app.router.add_post("/a2a/result", self._handle_result)
        self._app.router.add_get("/a2a/capabilities", self._handle_capabilities)
        self._app.router.add_get("/a2a/tree", self._handle_tree)
        self._app.router.add_post("/a2a/register", self._handle_register)
        self._app.router.add_post("/a2a/message", self._handle_generic_message)

    # -- Endpoint handlers --------------------------------------------------

    async def _handle_task(self, request: "web.Request") -> "web.Response":
        """POST /a2a/task — receive an analysis task from an external agent."""
        try:
            body = await request.json()
        except Exception:
            return web.json_response(
                {"error": "Invalid JSON body"}, status=400
            )

        sender = body.get("sender", "external")
        target = body.get("target_cluster", "visual")
        priority = int(body.get("priority", 1))
        task_payload = body.get("task", body)

        message = A2AMessage(
            sender=sender,
            receiver=target,
            message_type="task_request",
            payload=task_payload,
            priority=priority,
        )

        try:
            result = await self._orchestrator.receive_a2a_message(message)
            return web.json_response(result)
        except Exception as exc:
            logger.error(f"A2A /task error: {exc}")
            return web.json_response(
                {"error": str(exc)}, status=500
            )

    async def _handle_status(self, request: "web.Request") -> "web.Response":
        """GET /a2a/status — return agent status and capabilities."""
        status = self._orchestrator.get_cluster_status()
        return web.json_response(status)

    async def _handle_result(self, request: "web.Request") -> "web.Response":
        """POST /a2a/result — receive results from an external agent."""
        try:
            body = await request.json()
        except Exception:
            return web.json_response(
                {"error": "Invalid JSON body"}, status=400
            )

        message = A2AMessage(
            sender=body.get("sender", "external"),
            receiver=body.get("receiver", "TruthLens Root Orchestrator"),
            message_type="task_response",
            payload=body.get("result", body),
            correlation_id=body.get("correlation_id"),
        )

        result = await self._orchestrator.receive_a2a_message(message)
        return web.json_response(result)

    async def _handle_capabilities(self, request: "web.Request") -> "web.Response":
        """GET /a2a/capabilities — list available detection capabilities."""
        capabilities = self._orchestrator.get_all_capabilities()
        flat_caps: Set[str] = set()
        for caps in capabilities.values():
            flat_caps.update(caps)

        return web.json_response({
            "agent": "TruthLens",
            "version": "3.0.0",
            "protocol": "a2a",
            "capabilities": sorted(flat_caps),
            "capabilities_by_agent": {
                name: sorted(caps) for name, caps in capabilities.items()
            },
        })

    async def _handle_tree(self, request: "web.Request") -> "web.Response":
        """GET /a2a/tree — return the full agent tree for dashboard visualization."""
        tree = self._orchestrator.get_agent_tree()
        return web.json_response(tree)

    async def _handle_register(self, request: "web.Request") -> "web.Response":
        """POST /a2a/register — dynamically register an external agent."""
        try:
            body = await request.json()
        except Exception:
            return web.json_response(
                {"error": "Invalid JSON body"}, status=400
            )

        name = body.get("name", "")
        endpoint = body.get("endpoint", "")
        capabilities = body.get("capabilities", [])
        metadata = body.get("metadata", {})

        if not name or not endpoint:
            return web.json_response(
                {"error": "name and endpoint are required"}, status=400
            )

        node = self._orchestrator.register_external_agent(
            name=name,
            endpoint=endpoint,
            capabilities=capabilities,
            metadata=metadata,
        )
        return web.json_response({
            "status": "registered",
            "agent": node.to_dict(include_children=False),
        })

    async def _handle_generic_message(self, request: "web.Request") -> "web.Response":
        """POST /a2a/message — generic A2A message ingestion."""
        try:
            body = await request.json()
        except Exception:
            return web.json_response(
                {"error": "Invalid JSON body"}, status=400
            )

        try:
            message = A2AMessage.from_dict(body)
            result = await self._orchestrator.receive_a2a_message(message)
            return web.json_response(result)
        except Exception as exc:
            logger.error(f"A2A /message error: {exc}")
            return web.json_response(
                {"error": str(exc)}, status=500
            )


# ---------------------------------------------------------------------------
# A2A Client — connect to external A2A-compatible agents
# ---------------------------------------------------------------------------

class A2AClient:
    """HTTP client for communicating with external A2A-compatible agents.

    Provides methods to send analysis tasks, query status, and retrieve
    capabilities from a remote agent endpoint.

    Usage::

        client = A2AClient("http://external-agent:8001")
        status = await client.get_status()
        result = await client.send_task({"media_path": "/tmp/video.mp4"})
        await client.close()
    """

    def __init__(
        self,
        endpoint: str,
        agent_name: str = "a2a_client",
        timeout_sec: float = 60,
    ) -> None:
        """Initialize the A2A client.

        Args:
            endpoint: Base URL of the remote A2A agent (e.g. ``http://host:8001``).
            agent_name: Name to identify this client in messages.
            timeout_sec: Default HTTP request timeout in seconds.
        """
        if not _AIOHTTP_AVAILABLE:
            raise RuntimeError("aiohttp is required for A2AClient")

        self._endpoint = endpoint.rstrip("/")
        self._agent_name = agent_name
        self._timeout = aiohttp.ClientTimeout(total=timeout_sec)
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> "aiohttp.ClientSession":
        """Lazily create the aiohttp session."""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=self._timeout)
        return self._session

    async def send_task(self, task_data: Dict[str, Any]) -> Dict[str, Any]:
        """Send an analysis task to the remote agent.

        Args:
            task_data: Task payload to send.

        Returns:
            The response body parsed as a dictionary.

        Raises:
            ConnectionError: If the remote agent is unreachable.
            RuntimeError: If the response indicates an error.
        """
        session = await self._get_session()
        url = f"{self._endpoint}/a2a/task"
        payload = {
            "sender": self._agent_name,
            "task": task_data,
            "priority": task_data.get("priority", 1),
        }

        try:
            async with session.post(url, json=payload) as resp:
                if resp.status >= 400:
                    body = await resp.text()
                    raise RuntimeError(
                        f"A2A task request failed (HTTP {resp.status}): {body}"
                    )
                return await resp.json()
        except aiohttp.ClientError as exc:
            raise ConnectionError(
                f"Cannot reach A2A agent at {self._endpoint}: {exc}"
            ) from exc

    async def send_result(
        self,
        result_data: Dict[str, Any],
        correlation_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Send analysis results back to the remote agent.

        Args:
            result_data: The result payload.
            correlation_id: Optional ID linking this result to the original request.

        Returns:
            The response body parsed as a dictionary.
        """
        session = await self._get_session()
        url = f"{self._endpoint}/a2a/result"
        payload = {
            "sender": self._agent_name,
            "result": result_data,
            "correlation_id": correlation_id,
        }

        try:
            async with session.post(url, json=payload) as resp:
                if resp.status >= 400:
                    body = await resp.text()
                    raise RuntimeError(
                        f"A2A result submission failed (HTTP {resp.status}): {body}"
                    )
                return await resp.json()
        except aiohttp.ClientError as exc:
            raise ConnectionError(
                f"Cannot reach A2A agent at {self._endpoint}: {exc}"
            ) from exc

    async def get_status(self) -> Dict[str, Any]:
        """Query the remote agent's status.

        Returns:
            Status information as a dictionary.
        """
        session = await self._get_session()
        url = f"{self._endpoint}/a2a/status"

        try:
            async with session.get(url) as resp:
                if resp.status >= 400:
                    body = await resp.text()
                    raise RuntimeError(
                        f"A2A status query failed (HTTP {resp.status}): {body}"
                    )
                return await resp.json()
        except aiohttp.ClientError as exc:
            raise ConnectionError(
                f"Cannot reach A2A agent at {self._endpoint}: {exc}"
            ) from exc

    async def get_capabilities(self) -> Dict[str, Any]:
        """Query the remote agent's capabilities.

        Returns:
            Capabilities information as a dictionary.
        """
        session = await self._get_session()
        url = f"{self._endpoint}/a2a/capabilities"

        try:
            async with session.get(url) as resp:
                if resp.status >= 400:
                    body = await resp.text()
                    raise RuntimeError(
                        f"A2A capabilities query failed (HTTP {resp.status}): {body}"
                    )
                return await resp.json()
        except aiohttp.ClientError as exc:
            raise ConnectionError(
                f"Cannot reach A2A agent at {self._endpoint}: {exc}"
            ) from exc

    async def send_message(self, message: A2AMessage) -> Dict[str, Any]:
        """Send a generic A2A message to the remote agent.

        Args:
            message: The A2A message to send.

        Returns:
            The response body parsed as a dictionary.
        """
        session = await self._get_session()
        url = f"{self._endpoint}/a2a/message"

        try:
            async with session.post(url, json=message.to_dict()) as resp:
                if resp.status >= 400:
                    body = await resp.text()
                    raise RuntimeError(
                        f"A2A message send failed (HTTP {resp.status}): {body}"
                    )
                return await resp.json()
        except aiohttp.ClientError as exc:
            raise ConnectionError(
                f"Cannot reach A2A agent at {self._endpoint}: {exc}"
            ) from exc

    async def register_self(
        self,
        name: str,
        capabilities: List[str],
        callback_endpoint: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Register this TruthLens instance with the remote agent.

        Sends a registration request so the remote agent can call back
        to TruthLens for analysis tasks.

        Args:
            name: Name to register under.
            capabilities: Capabilities to advertise.
            callback_endpoint: The URL where the remote agent can reach us.
            metadata: Optional extra metadata.

        Returns:
            Registration result from the remote agent.
        """
        session = await self._get_session()
        url = f"{self._endpoint}/a2a/register"
        payload = {
            "name": name,
            "endpoint": callback_endpoint,
            "capabilities": capabilities,
            "metadata": metadata or {},
        }

        try:
            async with session.post(url, json=payload) as resp:
                if resp.status >= 400:
                    body = await resp.text()
                    raise RuntimeError(
                        f"A2A registration failed (HTTP {resp.status}): {body}"
                    )
                return await resp.json()
        except aiohttp.ClientError as exc:
            raise ConnectionError(
                f"Cannot reach A2A agent at {self._endpoint}: {exc}"
            ) from exc

    async def health_check(self) -> bool:
        """Perform a quick health check on the remote agent.

        Returns:
            True if the agent is reachable and responds, False otherwise.
        """
        try:
            status = await self.get_status()
            return status.get("orchestrator", {}).get("status", "") == "active" or bool(status)
        except Exception:
            return False

    async def close(self) -> None:
        """Close the underlying HTTP session."""
        if self._session is not None and not self._session.closed:
            await self._session.close()
            self._session = None


# ---------------------------------------------------------------------------
# Integration helpers — graceful degradation and singleton
# ---------------------------------------------------------------------------

# Availability flag — True when the module loaded without critical errors.
# External code can check this before attempting to use A2A features.
A2A_AVAILABLE: bool = True

# Module-level singleton
_a2a_orchestrator: Optional[A2AOrchestrator] = None


def get_a2a_orchestrator() -> A2AOrchestrator:
    """Get or create the singleton A2A orchestrator instance.

    This is the primary entry point for other TruthLens modules to access
    the A2A orchestrator. The instance is created lazily on first call.

    Returns:
        The ``A2AOrchestrator`` singleton.
    """
    global _a2a_orchestrator
    if _a2a_orchestrator is None:
        try:
            _a2a_orchestrator = A2AOrchestrator()
        except Exception as exc:
            logger.error(f"Failed to initialize A2A Orchestrator: {exc}")
            # Create a minimal orchestrator that operates in degraded mode
            _a2a_orchestrator = A2AOrchestrator.__new__(A2AOrchestrator)
            _a2a_orchestrator._config = _load_a2a_config()
            _a2a_orchestrator._enabled = False
            _a2a_orchestrator._task_timeout = 120
            _a2a_orchestrator._max_retries = 2
            _a2a_orchestrator._broadcast_timeout = 10
            _a2a_orchestrator._pending_responses = {}
            _a2a_orchestrator._message_handlers = {}
            _a2a_orchestrator._message_log = []
            _a2a_orchestrator._max_log_size = 500
            _a2a_orchestrator._root = AgentNode(
                name="TruthLens Root Orchestrator (degraded)",
                agent_type="routing",
                capabilities=["orchestration"],
                status="error",
            )
            _a2a_orchestrator._server = None
            _a2a_orchestrator._external_clients = {}
            logger.warning("A2A Orchestrator running in degraded mode")
    return _a2a_orchestrator


def reset_a2a_orchestrator() -> None:
    """Reset the singleton (primarily for testing)."""
    global _a2a_orchestrator
    if _a2a_orchestrator is not None:
        # Do not await shutdown in sync context; just clear the reference
        _a2a_orchestrator = None


async def start_a2a_service(
    host: Optional[str] = None,
    port: Optional[int] = None,
) -> Optional[A2AServer]:
    """Convenience function to start the A2A service.

    Initializes the orchestrator singleton if needed and starts the HTTP
    server. Safe to call multiple times — only one server will be created.

    Args:
        host: Bind host. Defaults to config value.
        port: Bind port. Defaults to config value.

    Returns:
        The ``A2AServer`` instance, or ``None`` if aiohttp is unavailable.
    """
    orchestrator = get_a2a_orchestrator()
    if not orchestrator._enabled:
        logger.info("A2A service is disabled in configuration")
        return None
    return await orchestrator.start_server(host=host, port=port)


async def stop_a2a_service() -> None:
    """Convenience function to stop the A2A service and clean up."""
    global _a2a_orchestrator
    if _a2a_orchestrator is not None:
        await _a2a_orchestrator.shutdown()


# ---------------------------------------------------------------------------
# CLI entry point for standalone testing
# ---------------------------------------------------------------------------

async def _cli_main() -> None:
    """Run the A2A orchestrator as a standalone service for testing."""
    import signal
    import sys

    logger.info("Starting TruthLens A2A Orchestrator (standalone mode)")

    orchestrator = get_a2a_orchestrator()

    # Print agent tree
    tree = orchestrator.get_agent_tree()
    _print_tree(tree)

    # Print cluster status
    status = orchestrator.get_cluster_status()
    logger.info(f"Total agents: {status['orchestrator']['total_agents']}")
    for name, info in status["clusters"].items():
        logger.info(
            f"  {name}: {info['agent_count']} agents, "
            f"status={info['status_breakdown']}"
        )

    # Print routing decisions
    for media_type in ("video", "audio", "image"):
        for mode in ("realtime", "fast", "precise", "forensic"):
            clusters = orchestrator.route_to_cluster(media_type, mode)
            logger.info(f"  Route({media_type}, {mode}) -> {clusters}")

    # Start server if aiohttp is available
    server = await start_a2a_service()
    if server is not None:
        logger.info("A2A server is running. Press Ctrl+C to stop.")

        stop_event = asyncio.Event()

        def _signal_handler() -> None:
            stop_event.set()

        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, _signal_handler)
            except NotImplementedError:
                pass  # Windows

        await stop_event.wait()
        await stop_a2a_service()
    else:
        logger.info(
            "A2A server not started (aiohttp unavailable). "
            "Orchestrator is available for in-process use."
        )


def _print_tree(node: Dict[str, Any], prefix: str = "", is_last: bool = True) -> None:
    """Pretty-print the agent tree to the logger."""
    connector = "+-- " if prefix else ""
    status_icon = {
        "active": "[OK]",
        "inactive": "[--]",
        "busy": "[..]",
        "error": "[!!]",
    }.get(node.get("status", "active"), "[??]")

    name = node.get("name", "?")
    agent_type = node.get("agent_type", "?")
    caps = ", ".join(node.get("capabilities", [])[:4])
    endpoint = node.get("endpoint")
    ep_str = f" @ {endpoint}" if endpoint else ""

    logger.info(f"{prefix}{connector}{status_icon} {name} ({agent_type}) [{caps}]{ep_str}")

    children = node.get("sub_agents", [])
    for i, child in enumerate(children):
        is_child_last = (i == len(children) - 1)
        child_prefix = prefix + ("    " if is_last else "|   ")
        _print_tree(child, child_prefix, is_child_last)


if __name__ == "__main__":
    asyncio.run(_cli_main())
