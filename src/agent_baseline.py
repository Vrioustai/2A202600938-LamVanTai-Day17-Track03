from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from config import LabConfig, load_config
from memory_store import estimate_tokens
from model_provider import build_chat_model


@dataclass
class SessionState:
    messages: list[dict[str, str]] = field(default_factory=list)
    token_usage: int = 0
    prompt_tokens_processed: int = 0


class BaselineAgent:
    """Agent A: Baseline
    
    - Within-session memory only
    - No persistent `User.md`
    - Forgets long-term facts across new threads
    """

    def __init__(self, config: LabConfig | None = None, force_offline: bool = False) -> None:
        self.config = config or load_config()
        self.force_offline = force_offline
        self.sessions: dict[str, SessionState] = {}
        self.langchain_agent = None

    def reply(self, user_id: str, thread_id: str, message: str) -> dict[str, Any]:
        if self.force_offline or not self.langchain_agent:
            return self._reply_offline(thread_id, message)
        # Placeholder for online implementation
        raise NotImplementedError("Live mode not fully implemented")

    def token_usage(self, thread_id: str) -> int:
        return self.sessions.get(thread_id, SessionState()).token_usage

    def prompt_token_usage(self, thread_id: str) -> int:
        return self.sessions.get(thread_id, SessionState()).prompt_tokens_processed

    def compaction_count(self, thread_id: str) -> int:
        # Baseline has no compact memory.
        return 0

    def memory_file_size(self, user_id: str) -> int:
        return 0

    def _reply_offline(self, thread_id: str, message: str) -> dict[str, Any]:
        if thread_id not in self.sessions:
            self.sessions[thread_id] = SessionState()
            
        session = self.sessions[thread_id]
        
        # Calculate prompt token cost for the entire history + new message
        all_text = "".join(m["content"] for m in session.messages) + message
        prompt_cost = estimate_tokens(all_text)
        session.prompt_tokens_processed += prompt_cost
        
        session.messages.append({"role": "user", "content": message})
        
        # Generate deterministic offline reply
        msg_lower = message.lower()
        reply_content = "Tôi hiểu rồi."
        
        # Try to find answers only in current session (since it's baseline)
        if "tên" in msg_lower and ("gì" in msg_lower or "là ai" in msg_lower):
            # scan current thread backwards
            found = False
            for m in reversed(session.messages[:-1]):
                if "tên là" in m["content"].lower():
                    reply_content = "Tên của bạn là: " + m["content"].split("tên là")[-1].strip()
                    found = True
                    break
            if not found:
                reply_content = "Tôi không biết tên bạn vì chúng ta mới nói chuyện."
        elif "làm nghề gì" in msg_lower:
            found = False
            for m in reversed(session.messages[:-1]):
                if "nghề" in m["content"].lower():
                    reply_content = "Nghề của bạn nằm trong tin nhắn cũ: " + m["content"]
                    found = True
                    break
            if not found:
                reply_content = "Tôi không có thông tin về nghề nghiệp của bạn."
        
        session.messages.append({"role": "assistant", "content": reply_content})
        session.token_usage += estimate_tokens(reply_content)
        
        return {"content": reply_content}

    def _maybe_build_langchain_agent(self):
        """Student TODO: optionally wire create_agent + InMemorySaver here."""
        if not self.force_offline:
            pass # Self-build langchain agent if needed
