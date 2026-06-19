from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tabulate import tabulate

from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import load_config


@dataclass
class BenchmarkRow:
    agent_name: str
    agent_tokens_only: int
    prompt_tokens_processed: int
    recall_score: float
    response_quality: float
    memory_growth_bytes: int
    compactions: int


def load_conversations(path: Path) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def recall_points(answer: str, expected: list[str]) -> float:
    answer_lower = answer.lower()
    matched = sum(1 for e in expected if e.lower() in answer_lower)
    if matched == 0:
        return 0.0
    elif matched == len(expected):
        return 1.0
    else:
        return 0.5


def heuristic_quality(answer: str, expected: list[str]) -> float:
    # A simple offline proxy: if it recalls correctly, it's good.
    return recall_points(answer, expected)


def run_agent_benchmark(agent_name: str, agent, conversations: list[dict[str, Any]], config) -> BenchmarkRow:
    total_agent_tokens = 0
    total_prompt_tokens = 0
    total_recall = 0.0
    total_quality = 0.0
    questions_count = 0
    total_compactions = 0
    max_memory_growth = 0
    
    for conv in conversations:
        thread_id = conv["id"]
        user_id = conv["user_id"]
        
        # 1. Feed all turns to the agent in the main thread
        for turn in conv["turns"]:
            agent.reply(user_id, thread_id, turn)
            
        total_agent_tokens += agent.token_usage(thread_id)
        total_prompt_tokens += agent.prompt_token_usage(thread_id)
        total_compactions += agent.compaction_count(thread_id)
        
        mem_size = agent.memory_file_size(user_id)
        if mem_size > max_memory_growth:
            max_memory_growth = mem_size
            
        # Ask recall questions in a FRESH thread
        recall_thread_id = thread_id + "_recall"
        for q in conv.get("recall_questions", []):
            res = agent.reply(user_id, recall_thread_id, q["question"])
            ans = res["content"]
            
            pts = recall_points(ans, q["expected_contains"])
            qual = heuristic_quality(ans, q["expected_contains"])
            
            total_recall += pts
            total_quality += qual
            questions_count += 1
            
            total_agent_tokens += agent.token_usage(recall_thread_id)
            total_prompt_tokens += agent.prompt_token_usage(recall_thread_id)
            
    avg_recall = total_recall / max(1, questions_count)
    avg_quality = total_quality / max(1, questions_count)

    return BenchmarkRow(
        agent_name=agent_name,
        agent_tokens_only=total_agent_tokens,
        prompt_tokens_processed=total_prompt_tokens,
        recall_score=avg_recall,
        response_quality=avg_quality,
        memory_growth_bytes=max_memory_growth,
        compactions=total_compactions
    )


def format_rows(rows: list[BenchmarkRow]) -> str:
    headers = [
        "Agent Name", "Agent tokens only", "Prompt tokens processed", 
        "Cross-session recall", "Response quality", "Memory growth (bytes)", "Compactions"
    ]
    data = []
    for r in rows:
        data.append([
            r.agent_name,
            r.agent_tokens_only,
            r.prompt_tokens_processed,
            f"{r.recall_score:.2f}",
            f"{r.response_quality:.2f}",
            r.memory_growth_bytes,
            r.compactions
        ])
    return tabulate(data, headers=headers, tablefmt="pipe")


def main() -> None:
    config = load_config()

    std_convs = load_conversations(config.data_dir / "conversations.json")
    stress_convs = load_conversations(config.data_dir / "advanced_long_context.json")

    print("=== STANDARD BENCHMARK ===")
    baseline_std = BaselineAgent(config, force_offline=True)
    advanced_std = AdvancedAgent(config, force_offline=True)
    
    row_b_std = run_agent_benchmark("Baseline", baseline_std, std_convs, config)
    row_a_std = run_agent_benchmark("Advanced", advanced_std, std_convs, config)
    print(format_rows([row_b_std, row_a_std]))
    
    print("\n=== LONG-CONTEXT STRESS BENCHMARK ===")
    baseline_stress = BaselineAgent(config, force_offline=True)
    advanced_stress = AdvancedAgent(config, force_offline=True)
    
    row_b_stress = run_agent_benchmark("Baseline", baseline_stress, stress_convs, config)
    row_a_stress = run_agent_benchmark("Advanced", advanced_stress, stress_convs, config)
    print(format_rows([row_b_stress, row_a_stress]))


if __name__ == "__main__":
    main()
