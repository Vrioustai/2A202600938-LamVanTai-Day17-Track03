from __future__ import annotations

import os
from pathlib import Path

import pytest

from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import load_config
from memory_store import UserProfileStore


@pytest.fixture
def make_config(tmp_path: Path):
    os.environ["COMPACT_THRESHOLD_TOKENS"] = "20"
    os.environ["COMPACT_KEEP_MESSAGES"] = "2"
    
    config = load_config()
    config.state_dir = tmp_path / "state"
    config.state_dir.mkdir(parents=True, exist_ok=True)
    
    # Update config directly
    config.compact_threshold_tokens = 20
    config.compact_keep_messages = 2
    
    return config


def test_user_markdown_read_write_edit(tmp_path: Path) -> None:
    store = UserProfileStore(tmp_path)
    user_id = "test_user"
    
    # write
    store.write_text(user_id, "Tên: Nguyễn Văn A")
    assert "Nguyễn Văn A" in store.read_text(user_id)
    assert store.file_size(user_id) > 0
    
    # edit
    store.edit_text(user_id, "Nguyễn Văn A", "Trần Văn B")
    assert "Trần Văn B" in store.read_text(user_id)


def test_compact_trigger(make_config) -> None:
    config = make_config
    agent = AdvancedAgent(config, force_offline=True)
    
    thread_id = "thread_compact"
    for i in range(10):
        agent.reply("user_1", thread_id, f"Đây là tin nhắn dài dài dài để test compaction số {i}")
        
    compactions = agent.compaction_count(thread_id)
    assert compactions > 0


def test_cross_session_recall(make_config) -> None:
    config = make_config
    baseline = BaselineAgent(config, force_offline=True)
    advanced = AdvancedAgent(config, force_offline=True)
    
    # Setup knowledge in thread 1
    t1 = "thread_1"
    baseline.reply("user_test", t1, "Mình tên là Vrious")
    advanced.reply("user_test", t1, "Mình tên là Vrious")
    
    # Ask in thread 2
    t2 = "thread_2"
    ans_b = baseline.reply("user_test", t2, "Mình tên gì?")["content"]
    ans_a = advanced.reply("user_test", t2, "Mình tên gì?")["content"]
    
    assert "Vrious" not in ans_b
    assert "Vrious" in ans_a


def test_compact_reduces_prompt_load_on_long_thread(make_config) -> None:
    config = make_config
    baseline = BaselineAgent(config, force_offline=True)
    advanced = AdvancedAgent(config, force_offline=True)
    
    t_long = "thread_long"
    for i in range(20):
        msg = "Chuyện kể rằng ngày xửa ngày xưa có một con bé quàng khăn đỏ đi dạo trong rừng sâu " * 5
        baseline.reply("user_test", t_long, msg)
        advanced.reply("user_test", t_long, msg)
        
    p_b = baseline.prompt_token_usage(t_long)
    p_a = advanced.prompt_token_usage(t_long)
    
    # Because baseline accumulates forever, while advanced compacts it
    assert p_a < p_b
