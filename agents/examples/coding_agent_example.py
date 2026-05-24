"""
JARVIX Example Agent: Advanced Coding Assistant
Demonstrates how to create a custom specialized agent

Usage from CLI:
    python agents/examples/coding_agent_example.py --task "Write a Python web scraper for news.ycombinator.com"
"""

import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.agents.agent_manager import CodingAgent
from backend.core.ollama_manager import OllamaManager


async def run_coding_task(task: str):
    print("\n" + "="*60)
    print(f"  JARVIX Coding Agent")
    print("="*60)
    print(f"\n📋 Task: {task}")
    print("-"*60)

    # Initialize
    ollama = OllamaManager()
    await ollama.initialize()

    if not ollama.is_connected:
        print("❌ Ollama not running. Start with: ollama serve")
        return

    print(f"🤖 Using model: {ollama.current_model}")
    print("\n🔄 Agent running...\n")

    agent = CodingAgent()
    step_count = 0

    async def on_step(step):
        nonlocal step_count
        step_count += 1
        print(f"\n[STEP {step['step']}]")
        if step.get('thought'):
            print(f"  THOUGHT: {step['thought']}")
        if step.get('action'):
            print(f"  ACTION:  {step['action']}")
        if step.get('action_input'):
            inp = step['action_input']
            if len(inp) > 200:
                inp = inp[:200] + "..."
            print(f"  INPUT:   {inp}")
        if step.get('observation'):
            obs = step['observation']
            if len(obs) > 300:
                obs = obs[:300] + "..."
            print(f"  RESULT:  {obs}")

    result = await agent.run(task, ollama, on_step=on_step)

    print("\n" + "="*60)
    print("  FINAL ANSWER")
    print("="*60)
    print(result["final_answer"])
    print(f"\n✅ Completed in {result['total_steps']} steps")

    await ollama.shutdown()


EXAMPLE_TASKS = [
    "Write a Python function that fetches the current Bitcoin price from a public API and formats it nicely",
    "Create a simple CLI todo app in Python with add, list, complete, and delete commands",
    "Write a Python script that monitors a directory for new files and logs them with timestamps",
    "Create a FastAPI endpoint that accepts a URL and returns the page title and meta description",
    "Write a Python decorator that retries a function up to 3 times with exponential backoff",
]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="JARVIX Coding Agent Example")
    parser.add_argument("--task", help="Task for the coding agent")
    parser.add_argument("--example", type=int, choices=range(1, len(EXAMPLE_TASKS)+1),
                        help=f"Use a preset example task (1-{len(EXAMPLE_TASKS)})")
    args = parser.parse_args()

    if args.example:
        task = EXAMPLE_TASKS[args.example - 1]
    elif args.task:
        task = args.task
    else:
        print("Example coding tasks:")
        for i, t in enumerate(EXAMPLE_TASKS, 1):
            print(f"  {i}. {t[:70]}...")
        task = input("\nEnter task (or press Enter for task 1): ").strip()
        if not task:
            task = EXAMPLE_TASKS[0]

    asyncio.run(run_coding_task(task))
