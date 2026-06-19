from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from config import LabConfig, load_config
from memory_store import CompactMemoryManager, UserProfileStore, estimate_tokens, extract_profile_updates
from model_provider import build_chat_model


@dataclass
class AgentContext:
    user_id: str
    memory_path: str


class AdvancedAgent:
    """Agent B / Advanced Agent.

    Required memory layers:
    1. within-session memory
    2. persistent `User.md`
    3. compact memory for long threads
    """

    def __init__(self, config: LabConfig | None = None, force_offline: bool = False) -> None:
        self.config = config or load_config()
        self.force_offline = force_offline
        self.profile_store = UserProfileStore(self.config.state_dir / "profiles")
        self.compact_memory = CompactMemoryManager(
            threshold_tokens=self.config.compact_threshold_tokens,
            keep_messages=self.config.compact_keep_messages,
        )
        self.thread_tokens: dict[str, int] = {}
        self.thread_prompt_tokens: dict[str, int] = {}

        self.langchain_agent = None

    def reply(self, user_id: str, thread_id: str, message: str) -> dict[str, Any]:
        if self.force_offline or not self.langchain_agent:
            return self._reply_offline(user_id, thread_id, message)
        raise NotImplementedError("Live mode not implemented yet")

    def token_usage(self, thread_id: str) -> int:
        return self.thread_tokens.get(thread_id, 0)

    def prompt_token_usage(self, thread_id: str) -> int:
        return self.thread_prompt_tokens.get(thread_id, 0)

    def memory_file_size(self, user_id: str) -> int:
        return self.profile_store.file_size(user_id)

    def compaction_count(self, thread_id: str) -> int:
        return self.compact_memory.compaction_count(thread_id)

    def _reply_offline(self, user_id: str, thread_id: str, message: str) -> dict[str, Any]:
        # 1. Extract stable profile facts
        facts = extract_profile_updates(message)
        
        # 2. Persist facts into User.md (using upsert logic for conflict handling)
        for key, value in facts.items():
            self.profile_store.upsert_fact(user_id, key, value)
            
        # 3. Initialize thread counters if needed
        if thread_id not in self.thread_prompt_tokens:
            self.thread_prompt_tokens[thread_id] = 0
            self.thread_tokens[thread_id] = 0
            
        # 4. Estimate prompt-context load from User.md + summary + kept messages + new message
        prompt_cost = self._estimate_prompt_context_tokens(user_id, thread_id) + estimate_tokens(message)
        self.thread_prompt_tokens[thread_id] += prompt_cost
        
        # 5. Append message into compact memory
        self.compact_memory.append(thread_id, "user", message)
        
        # 6. Generate deterministic response
        reply_content = self._offline_response(user_id, thread_id, message)
        
        # 7. Append assistant reply and update token counters
        self.compact_memory.append(thread_id, "assistant", reply_content)
        self.thread_tokens[thread_id] += estimate_tokens(reply_content)
        
        return {"content": reply_content}

    def _estimate_prompt_context_tokens(self, user_id: str, thread_id: str) -> int:
        profile_text = self.profile_store.read_text(user_id)
        profile_tokens = estimate_tokens(profile_text)
        
        ctx = self.compact_memory.context(thread_id)
        summary_tokens = estimate_tokens(str(ctx["summary"]))
        
        msgs: list[dict[str, str]] = ctx["messages"] # type: ignore
        messages_text = "".join(m["content"] for m in msgs)
        messages_tokens = estimate_tokens(messages_text)
        
        return profile_tokens + summary_tokens + messages_tokens

    def _offline_response(self, user_id: str, thread_id: str, message: str) -> str:
        profile_text = self.profile_store.read_text(user_id)
        msg_lower = message.lower()
        
        # Deterministic offline answering based on profile facts
        if "tên" in msg_lower and ("gì" in msg_lower or "là ai" in msg_lower):
            if "Tên:" in profile_text:
                val = re.search(r"Tên:\s*(.+)", profile_text).group(1) # type: ignore
                return f"Tên của bạn là {val}"
        elif "nghề" in msg_lower or "công việc" in msg_lower:
            if "Nghề nghiệp:" in profile_text:
                val = re.search(r"Nghề nghiệp:\s*(.+)", profile_text).group(1) # type: ignore
                return f"Nghề nghiệp của bạn là {val}"
        elif "sở thích" in msg_lower or "thích" in msg_lower or "style" in msg_lower:
            if "Sở thích/Phong cách:" in profile_text:
                val = re.search(r"Sở thích/Phong cách:\s*(.+)", profile_text).group(1) # type: ignore
                return f"Sở thích của bạn là {val}"
        elif "dị ứng" in msg_lower:
            if "Dị ứng:" in profile_text:
                val = re.search(r"Dị ứng:\s*(.+)", profile_text).group(1) # type: ignore
                return f"Bạn bị dị ứng {val}"
        
        # Also check history if it's a generic question not covered by profile
        ctx = self.compact_memory.context(thread_id)
        history_text = str(ctx["summary"]) + " ".join(m["content"] for m in ctx["messages"]) # type: ignore
        if "trước đó" in msg_lower and "nói về" in msg_lower:
            return "Chúng ta đã nói về nhiều thứ, lịch sử có ghi lại."
            
        return "Tôi đã ghi nhận thông tin."

    def _maybe_build_langchain_agent(self):
        if not self.force_offline:
            pass
