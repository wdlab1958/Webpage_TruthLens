"""
autogen_debate.py - AutoGen Adversarial Debate System

For ambiguous detection cases (fusion score 0.35-0.65), runs an adversarial debate
between Prosecutor (argues FAKE) and Defense (argues REAL) agents, with a Judge
rendering a calibrated verdict. Uses Ollama's OpenAI-compatible endpoint.
"""
import asyncio
import json
import re
import time
from typing import Dict, Any, Optional, List
from pathlib import Path
from loguru import logger
import yaml

# Graceful import with availability flag
AUTOGEN_AVAILABLE = False
GROUPCHAT_AVAILABLE = False
try:
    from autogen import ConversableAgent
    AUTOGEN_AVAILABLE = True
    logger.info("AutoGen (autogen) loaded successfully")
    try:
        from autogen import GroupChat, GroupChatManager
        GROUPCHAT_AVAILABLE = True
    except ImportError:
        pass
except ImportError:
    try:
        from pyautogen import ConversableAgent
        AUTOGEN_AVAILABLE = True
        logger.info("AutoGen (pyautogen) loaded successfully")
        try:
            from pyautogen import GroupChat, GroupChatManager
            GROUPCHAT_AVAILABLE = True
        except ImportError:
            pass
    except ImportError:
        logger.warning("AutoGen not available - adversarial debate disabled")


def _load_agents_config() -> Dict[str, Any]:
    """Load agent configuration from YAML."""
    config_path = Path(__file__).resolve().parent.parent / "config" / "agents_config.yaml"
    if config_path.exists():
        with open(config_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    return {}


class AutoGenDebateSystem:
    """AutoGen-based adversarial debate system for ambiguous detection cases."""

    def __init__(self):
        self.config = _load_agents_config().get("autogen", {})
        self.enabled = self.config.get("enabled", False) and AUTOGEN_AVAILABLE
        self.max_rounds = self.config.get("max_rounds", 3)
        self.threshold_low = self.config.get("debate_threshold_low", 0.35)
        self.threshold_high = self.config.get("debate_threshold_high", 0.65)
        self.always_debate = self.config.get("always_debate", False)

        # Dynamic threshold tuning (Phase 2.5)
        self._update_thresholds()

        if self.enabled:
            model_name = self.config.get("model_name", "llama3.2:3b")
            self._llm_config = {
                "config_list": [{
                    "model": model_name,
                    "base_url": "http://localhost:11434/v1",
                    "api_key": "ollama",
                    "price": [0, 0],
                }],
                "temperature": 0.7,
            }
            self.debate_mode = self.config.get("debate_mode", "1v1")
            logger.info(f"AutoGen debate system initialized: model={model_name}, "
                        f"mode={self.debate_mode}")
        else:
            self._llm_config = None
            self.debate_mode = "1v1"
            logger.info("AutoGen debate system disabled or unavailable")

    def should_debate(self, fusion_scores: Dict[str, float]) -> bool:
        """Check if the case is ambiguous enough to warrant a debate."""
        if self.always_debate:
            return True
        if not self.enabled:
            return False

        final_prob = fusion_scores.get("final", 0.5)
        return self.threshold_low <= final_prob <= self.threshold_high

    def _build_case_summary(self, state: Dict[str, Any]) -> str:
        """Build a case summary for the debate agents."""
        parts = ["=== DEEPFAKE DETECTION CASE SUMMARY ===\n"]

        fusion_scores = state.get("fusion_scores", {})
        final_prob = fusion_scores.get("final", 0.5)
        parts.append(f"Overall fake probability: {final_prob:.3f} (AMBIGUOUS RANGE)")
        parts.append(f"Individual scores: {fusion_scores}\n")

        visual = state.get("visual_result", {})
        if visual and not visual.get("skipped"):
            parts.append(f"Visual analysis: fake_prob={visual.get('fake_probability', 'N/A')}, "
                        f"method={visual.get('method', 'N/A')}, "
                        f"suspicious={visual.get('is_suspicious', 'N/A')}")

        audio = state.get("audio_result", {})
        if audio and not audio.get("skipped"):
            parts.append(f"Audio analysis: fake_prob={audio.get('fake_probability', 'N/A')}, "
                        f"suspicious={audio.get('is_suspicious', 'N/A')}")

        bio = state.get("biological_result", {})
        if bio and not bio.get("skipped"):
            rppg = bio.get("rppg", {})
            parts.append(f"Biological signals: fake_prob={bio.get('fake_probability', 'N/A')}, "
                        f"heart_rate={rppg.get('heart_rate', 'N/A')} BPM, "
                        f"valid={rppg.get('is_valid', 'N/A')}")

        explanation = state.get("explanation", "")
        if explanation:
            parts.append(f"\nXAI explanation:\n{explanation}")

        return "\n".join(parts)

    async def run_debate(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Run an adversarial debate on ambiguous detection results.

        Args:
            state: Current DetectionState dictionary

        Returns:
            Dict with debate_transcript, judge_verdict, confidence, and verdict
        """
        if not self.enabled:
            logger.info("AutoGen debate disabled")
            return {"debate_skipped": True, "reason": "AutoGen not available or disabled"}

        fusion_scores = state.get("fusion_scores", {})
        if not self.should_debate(fusion_scores):
            logger.info(f"Debate not triggered: final_prob={fusion_scores.get('final', 0.5):.3f}")
            return {"debate_skipped": True, "reason": "Scores not in ambiguous range"}

        try:
            case_summary = self._build_case_summary(state)
            agents_config = self.config.get("agents", {})

            # Create base debate agents
            prosecutor = ConversableAgent(
                name="Prosecutor",
                system_message=agents_config.get("prosecutor", {}).get(
                    "system_message",
                    "You are the Prosecutor. Argue that this media is FAKE based on the evidence."
                ),
                llm_config=self._llm_config,
                human_input_mode="NEVER",
                max_consecutive_auto_reply=self.max_rounds,
            )

            defense = ConversableAgent(
                name="Defense_Attorney",
                system_message=agents_config.get("defense", {}).get(
                    "system_message",
                    "You are the Defense Attorney. Argue that this media is REAL."
                ),
                llm_config=self._llm_config,
                human_input_mode="NEVER",
                max_consecutive_auto_reply=self.max_rounds,
            )

            judge = ConversableAgent(
                name="Judge",
                system_message=agents_config.get("judge", {}).get(
                    "system_message",
                    "You are the Judge. Render a verdict after hearing both sides. "
                    "Format: VERDICT:[REAL/FAKE/UNCERTAIN] CONFIDENCE:[0.0-1.0]"
                ),
                llm_config=self._llm_config,
                human_input_mode="NEVER",
                max_consecutive_auto_reply=1,
            )

            loop = asyncio.get_event_loop()

            # Phase 2.4: Support GroupChat mode (with 180s timeout)
            try:
                if self.debate_mode == "groupchat" and GROUPCHAT_AVAILABLE:
                    # Create domain-specific agents for GroupChat
                    groupchat_config = self.config.get("groupchat_agents", {})
                    agents_list = [prosecutor, defense, judge]

                    # Add domain-specific prosecutors/defense if configured
                    for agent_key, agent_conf in groupchat_config.items():
                        if isinstance(agent_conf, dict) and agent_conf.get("name"):
                            agent = ConversableAgent(
                                name=agent_conf["name"],
                                system_message=agent_conf.get("system_message",
                                    f"You are {agent_conf['name']}. Provide your expert analysis."),
                                llm_config=self._llm_config,
                                human_input_mode="NEVER",
                                max_consecutive_auto_reply=self.max_rounds,
                            )
                            agents_list.append(agent)

                    result = await asyncio.wait_for(
                        loop.run_in_executor(
                            None, self._run_groupchat_sync, agents_list, case_summary
                        ),
                        timeout=180
                    )
                else:
                    result = await asyncio.wait_for(
                        loop.run_in_executor(
                            None, self._run_debate_sync,
                            prosecutor, defense, judge, case_summary
                        ),
                        timeout=180
                    )
            except asyncio.TimeoutError:
                logger.warning("AutoGen debate timed out (180s)")
                return {
                    "debate_skipped": True,
                    "reason": "Debate timed out (180s)",
                }

            # Save debate result for threshold optimization
            self.save_debate_result(state, result)

            logger.info(f"AutoGen debate result: {result.get('verdict', 'N/A')}")
            return result

        except Exception as e:
            logger.error(f"AutoGen debate failed: {e}")
            return {
                "debate_skipped": True,
                "reason": f"Debate error: {str(e)}",
                "error": str(e)
            }

    def _run_debate_sync(
        self,
        prosecutor: Any,
        defense: Any,
        judge: Any,
        case_summary: str
    ) -> Dict[str, Any]:
        """Run the synchronous debate sequence."""
        transcript = []

        # Prosecutor presents opening argument
        opening = f"I present the following evidence that this media is FAKE:\n\n{case_summary}\n\nBased on this evidence, I argue this content has been manipulated."

        # Prosecutor -> Defense debate
        try:
            chat_result = prosecutor.initiate_chat(
                defense,
                message=opening,
                max_turns=self.max_rounds,
                silent=True,
            )

            # Collect transcript
            for msg in chat_result.chat_history:
                role = msg.get("role", "unknown")
                name = msg.get("name", role)
                content = msg.get("content", "")
                transcript.append({"speaker": name, "content": content})
        except Exception as e:
            logger.warning(f"Debate exchange failed: {e}")
            transcript.append({"speaker": "system", "content": f"Debate error: {str(e)}"})

        # Judge renders verdict based on debate
        debate_text = "\n\n".join([
            f"[{t['speaker']}]: {t['content']}" for t in transcript
        ])

        judge_prompt = (
            f"Based on the following debate about whether media content is a deepfake, "
            f"render your final verdict.\n\n{debate_text}\n\n"
            f"Your verdict MUST include:\n"
            f"VERDICT:[REAL/FAKE/UNCERTAIN] CONFIDENCE:[0.0-1.0]\n"
            f"Then explain your reasoning briefly."
        )

        try:
            judge_result = judge.generate_reply(
                messages=[{"role": "user", "content": judge_prompt}]
            )
            judge_text = str(judge_result) if judge_result else ""
            transcript.append({"speaker": "Judge", "content": judge_text})
        except Exception as e:
            logger.warning(f"Judge verdict failed: {e}")
            judge_text = ""

        # Parse judge's verdict
        parsed = self._parse_judge_verdict(judge_text)

        return {
            "debate_skipped": False,
            "debate_transcript": transcript,
            "verdict": parsed["verdict"],
            "confidence": parsed["confidence"],
            "reasoning": parsed.get("reasoning", judge_text[:300]),
            "rounds": len(transcript),
        }

    def _run_groupchat_sync(self, agents_list: list,
                             case_summary: str) -> Dict[str, Any]:
        """Run GroupChat debate with multiple domain experts."""
        transcript = []
        try:
            groupchat = GroupChat(
                agents=agents_list,
                messages=[],
                max_round=self.max_rounds * 2,
                speaker_selection_method="round_robin",
            )
            manager = GroupChatManager(
                groupchat=groupchat,
                llm_config=self._llm_config,
            )

            # Initiate with first agent's opening
            opening = (f"Case evidence:\n{case_summary}\n\n"
                       f"I present my analysis of this case.")
            agents_list[0].initiate_chat(
                manager,
                message=opening,
                max_turns=self.max_rounds * 2,
                silent=True,
            )

            # Extract transcript from groupchat messages
            for msg in groupchat.messages:
                role = msg.get("role", "unknown")
                name = msg.get("name", role)
                content = msg.get("content", "")
                transcript.append({"speaker": name, "content": content})

            # Find judge's verdict in transcript
            judge_text = ""
            for msg in reversed(transcript):
                if "Judge" in msg.get("speaker", ""):
                    judge_text = msg.get("content", "")
                    break

            if not judge_text and transcript:
                judge_text = transcript[-1].get("content", "")

            parsed = self._parse_judge_verdict(judge_text)

            return {
                "debate_skipped": False,
                "debate_mode": "groupchat",
                "debate_transcript": transcript,
                "verdict": parsed["verdict"],
                "confidence": parsed["confidence"],
                "reasoning": parsed.get("reasoning", judge_text[:300]),
                "rounds": len(transcript),
            }

        except Exception as e:
            logger.warning(f"GroupChat debate failed: {e}")
            return {
                "debate_skipped": True,
                "reason": f"GroupChat error: {str(e)}",
                "debate_transcript": transcript,
            }

    def _update_thresholds(self) -> None:
        """Auto-optimize debate thresholds based on historical accuracy."""
        history_path = Path(__file__).parent.parent / "logs" / "debate_history.json"
        if not history_path.exists():
            return

        try:
            with open(history_path, 'r') as f:
                history = json.load(f)

            if len(history) < 10:
                return

            # Analyze: for cases where debate improved accuracy, widen range
            correct_debates = [h for h in history if h.get("debate_improved_accuracy")]
            ratio = len(correct_debates) / len(history) if history else 0

            if ratio > 0.7:
                self.threshold_low = max(0.25, self.threshold_low - 0.05)
                self.threshold_high = min(0.75, self.threshold_high + 0.05)
                logger.info(f"Widened debate thresholds: [{self.threshold_low}, {self.threshold_high}]")
            elif ratio < 0.3:
                self.threshold_low = min(0.45, self.threshold_low + 0.05)
                self.threshold_high = max(0.55, self.threshold_high - 0.05)
                logger.info(f"Narrowed debate thresholds: [{self.threshold_low}, {self.threshold_high}]")

        except Exception as e:
            logger.debug(f"Threshold update skipped: {e}")

    def save_debate_result(self, state: Dict, debate_result: Dict) -> None:
        """Log debate result for threshold optimization."""
        if debate_result.get("debate_skipped", True):
            return

        history_path = Path(__file__).parent.parent / "logs" / "debate_history.json"
        try:
            history = []
            if history_path.exists():
                with open(history_path, 'r') as f:
                    history = json.load(f)

            entry = {
                "timestamp": time.time(),
                "fusion_final": state.get("fusion_scores", {}).get("final", 0.5),
                "debate_verdict": debate_result.get("verdict"),
                "debate_confidence": debate_result.get("confidence"),
                "debate_mode": debate_result.get("debate_mode", "1v1"),
                "rounds": debate_result.get("rounds", 0),
            }
            history.append(entry)

            # Keep last 200 entries
            if len(history) > 200:
                history = history[-200:]

            history_path.parent.mkdir(parents=True, exist_ok=True)
            with open(history_path, 'w') as f:
                json.dump(history, f, indent=2)

        except Exception as e:
            logger.debug(f"Failed to save debate result: {e}")

    def _parse_judge_verdict(self, text: str) -> Dict[str, Any]:
        """Parse the judge's verdict text."""
        if not text:
            return {"verdict": "UNCERTAIN", "confidence": 0.5, "reasoning": "No verdict rendered"}

        text_upper = text.upper()

        # Extract verdict
        verdict = "UNCERTAIN"
        verdict_match = re.search(r'VERDICT:\s*\[?\s*(REAL|FAKE|UNCERTAIN)\s*\]?', text_upper)
        if verdict_match:
            verdict = verdict_match.group(1)
        elif "FAKE" in text_upper and "REAL" not in text_upper:
            verdict = "FAKE"
        elif "REAL" in text_upper and "FAKE" not in text_upper:
            verdict = "REAL"

        # Extract confidence
        confidence = 0.5
        conf_match = re.search(r'CONFIDENCE:\s*\[?\s*([\d.]+)\s*\]?', text_upper)
        if conf_match:
            try:
                val = float(conf_match.group(1))
                if 0.0 <= val <= 1.0:
                    confidence = val
            except ValueError:
                pass

        # Extract reasoning
        reasoning = text
        if "REASONING:" in text.upper():
            reasoning = text.upper().split("REASONING:")[1].strip()[:300]

        return {"verdict": verdict, "confidence": confidence, "reasoning": reasoning}


# Module-level singleton
_autogen_debate_system: Optional[AutoGenDebateSystem] = None


def get_autogen_debate_system() -> AutoGenDebateSystem:
    """Get or create the AutoGen debate system singleton."""
    global _autogen_debate_system
    if _autogen_debate_system is None:
        _autogen_debate_system = AutoGenDebateSystem()
    return _autogen_debate_system
