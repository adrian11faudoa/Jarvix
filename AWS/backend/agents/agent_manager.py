"""
JARVIX Agent System
Autonomous AI agents with tool calling and multi-step reasoning
"""

import asyncio
import json
import uuid
from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Dict, Any, Optional, Callable, AsyncGenerator
from loguru import logger

from backend.core.config import settings


# ─────────────────────────────────────────────
# Tool Registry
# ─────────────────────────────────────────────

class Tool:
    def __init__(self, name: str, description: str, fn: Callable, params: Dict = None):
        self.name = name
        self.description = description
        self.fn = fn
        self.params = params or {}

    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.params,
        }


# ─────────────────────────────────────────────
# Base Agent
# ─────────────────────────────────────────────

class BaseAgent(ABC):
    def __init__(self, agent_id: str, name: str, description: str):
        self.agent_id = agent_id
        self.name = name
        self.description = description
        self.tools: List[Tool] = []
        self.task_history: List[Dict] = []
        self.is_running = False
        self._register_tools()

    @abstractmethod
    def _register_tools(self):
        """Register agent-specific tools"""
        pass

    def add_tool(self, tool: Tool):
        self.tools.append(tool)

    def get_tools_description(self) -> str:
        if not self.tools:
            return "No tools available."
        lines = ["Available tools:"]
        for t in self.tools:
            lines.append(f"- {t.name}: {t.description}")
        return "\n".join(lines)

    async def run(
        self,
        task: str,
        ollama_manager,
        on_step: Optional[Callable] = None,
        max_steps: int = 10,
    ) -> Dict:
        """Run agent on a task with ReAct-style reasoning"""
        self.is_running = True
        task_id = str(uuid.uuid4())
        steps = []
        final_answer = None

        system_prompt = f"""You are {self.name}, an autonomous AI agent.
{self.description}

{self.get_tools_description()}

To use a tool, respond with:
THOUGHT: <your reasoning>
ACTION: <tool_name>
ACTION_INPUT: <json input for the tool>

When you have the final answer, respond with:
THOUGHT: <your reasoning>
FINAL_ANSWER: <your complete answer>

Be efficient. Complete the task in as few steps as possible."""

        messages = [{"role": "user", "content": f"Task: {task}"}]

        for step_num in range(max_steps):
            if not self.is_running:
                break

            # Get agent's next action
            response = await ollama_manager.generate(
                prompt=messages[-1]["content"],
                system=system_prompt,
                conversation_history=messages[:-1],
                mode="assistant",
                temperature=0.1,
            )

            step = {
                "step": step_num + 1,
                "thought": "",
                "action": None,
                "action_input": None,
                "observation": None,
                "response": response,
            }

            # Parse response
            lines = response.strip().split("\n")
            i = 0
            while i < len(lines):
                line = lines[i].strip()
                if line.startswith("THOUGHT:"):
                    step["thought"] = line[8:].strip()
                elif line.startswith("ACTION:"):
                    step["action"] = line[7:].strip()
                elif line.startswith("ACTION_INPUT:"):
                    step["action_input"] = line[13:].strip()
                elif line.startswith("FINAL_ANSWER:"):
                    final_answer = line[13:].strip()
                    # Collect multi-line final answer
                    while i + 1 < len(lines) and not lines[i+1].startswith(("THOUGHT:", "ACTION:")):
                        i += 1
                        final_answer += "\n" + lines[i].strip()
                i += 1

            # Execute tool if specified
            if step["action"] and not final_answer:
                observation = await self._execute_tool(
                    step["action"],
                    step["action_input"]
                )
                step["observation"] = observation

                # Add to conversation
                messages.append({"role": "assistant", "content": response})
                messages.append({
                    "role": "user",
                    "content": f"OBSERVATION: {observation}\nContinue with the task."
                })

                if on_step:
                    await on_step(step)

            steps.append(step)

            if final_answer:
                break

        self.is_running = False

        result = {
            "task_id": task_id,
            "task": task,
            "steps": steps,
            "final_answer": final_answer or "Task completed without explicit answer.",
            "completed_at": datetime.utcnow().isoformat(),
            "total_steps": len(steps),
        }
        self.task_history.append(result)
        return result

    async def _execute_tool(self, tool_name: str, tool_input_str: str) -> str:
        """Find and execute a tool"""
        tool = next((t for t in self.tools if t.name == tool_name), None)
        if not tool:
            return f"[ERROR] Tool '{tool_name}' not found. Available: {[t.name for t in self.tools]}"

        try:
            # Parse input
            if tool_input_str:
                try:
                    tool_input = json.loads(tool_input_str)
                except json.JSONDecodeError:
                    tool_input = {"input": tool_input_str}
            else:
                tool_input = {}

            # Execute
            if asyncio.iscoroutinefunction(tool.fn):
                result = await tool.fn(**tool_input)
            else:
                loop = asyncio.get_event_loop()
                result = await loop.run_in_executor(None, lambda: tool.fn(**tool_input))

            return str(result) if result is not None else "Done."

        except Exception as e:
            return f"[ERROR] Tool execution failed: {e}"

    def stop(self):
        self.is_running = False


# ─────────────────────────────────────────────
# Built-in Agents
# ─────────────────────────────────────────────

class CodingAgent(BaseAgent):
    """Expert coding assistant agent"""

    def __init__(self):
        super().__init__(
            agent_id="coding_agent",
            name="CodingAgent",
            description="Expert software engineer. Writes, debugs, reviews, and explains code.",
        )

    def _register_tools(self):
        self.add_tool(Tool(
            name="write_file",
            description="Write code to a file",
            fn=self._write_file,
            params={"path": "string", "content": "string"},
        ))
        self.add_tool(Tool(
            name="read_file",
            description="Read a file's contents",
            fn=self._read_file,
            params={"path": "string"},
        ))
        self.add_tool(Tool(
            name="run_python",
            description="Execute Python code and return output",
            fn=self._run_python,
            params={"code": "string"},
        ))
        self.add_tool(Tool(
            name="run_command",
            description="Run a shell command",
            fn=self._run_command,
            params={"command": "string"},
        ))

    async def _write_file(self, path: str, content: str) -> str:
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(content)
            return f"Written {len(content)} chars to {path}"
        except Exception as e:
            return f"Error: {e}"

    async def _read_file(self, path: str) -> str:
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return f.read()[:5000]
        except Exception as e:
            return f"Error: {e}"

    async def _run_python(self, code: str) -> str:
        try:
            import io, sys
            old_stdout = sys.stdout
            sys.stdout = io.StringIO()
            try:
                exec(code, {})
                output = sys.stdout.getvalue()
            finally:
                sys.stdout = old_stdout
            return output or "Executed (no output)"
        except Exception as e:
            return f"Error: {e}"

    async def _run_command(self, command: str) -> str:
        try:
            proc = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)
            return stdout.decode() + stderr.decode()
        except Exception as e:
            return f"Error: {e}"


class ResearchAgent(BaseAgent):
    """Web research and information gathering agent"""

    def __init__(self):
        super().__init__(
            agent_id="research_agent",
            name="ResearchAgent",
            description="Meticulous researcher that gathers, synthesizes, and presents information.",
        )

    def _register_tools(self):
        self.add_tool(Tool(
            name="web_search",
            description="Search the web for information",
            fn=self._web_search,
            params={"query": "string"},
        ))
        self.add_tool(Tool(
            name="fetch_url",
            description="Fetch content from a URL",
            fn=self._fetch_url,
            params={"url": "string"},
        ))

    async def _web_search(self, query: str) -> str:
        try:
            import httpx
            async with httpx.AsyncClient() as client:
                r = await client.get(
                    "https://html.duckduckgo.com/html/",
                    params={"q": query},
                    headers={"User-Agent": "Mozilla/5.0"},
                    timeout=10,
                )
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(r.text, 'html.parser')
                results = []
                for result in soup.select('.result__body')[:5]:
                    title = result.select_one('.result__title')
                    snippet = result.select_one('.result__snippet')
                    if title and snippet:
                        results.append(f"• {title.get_text()}: {snippet.get_text()}")
                return "\n".join(results) if results else "No results found."
        except Exception as e:
            return f"Search error: {e}"

    async def _fetch_url(self, url: str) -> str:
        try:
            import httpx
            from bs4 import BeautifulSoup
            async with httpx.AsyncClient() as client:
                r = await client.get(url, timeout=10, follow_redirects=True)
                soup = BeautifulSoup(r.text, 'html.parser')
                for tag in soup(["script", "style", "nav", "footer"]):
                    tag.decompose()
                text = soup.get_text(separator='\n', strip=True)
                return text[:3000]
        except Exception as e:
            return f"Fetch error: {e}"


class AutomationAgent(BaseAgent):
    """Desktop automation and task execution agent"""

    def __init__(self, automation=None):
        self._automation = automation
        super().__init__(
            agent_id="automation_agent",
            name="AutomationAgent",
            description="Controls the desktop, opens apps, manages files, and automates workflows.",
        )

    def _register_tools(self):
        self.add_tool(Tool("open_app", "Open an application", self._open_app, {"app_name": "string"}))
        self.add_tool(Tool("take_screenshot", "Take a screenshot", self._screenshot))
        self.add_tool(Tool("type_text", "Type text", self._type_text, {"text": "string"}))
        self.add_tool(Tool("press_key", "Press a keyboard key", self._press_key, {"key": "string"}))
        self.add_tool(Tool("list_files", "List files in directory", self._list_files, {"directory": "string"}))
        self.add_tool(Tool("run_command", "Run shell command", self._run_cmd, {"command": "string"}))

    async def _open_app(self, app_name: str) -> str:
        if self._automation:
            r = await self._automation.open_application(app_name)
            return r.message
        return "Automation not available"

    async def _screenshot(self) -> str:
        if self._automation:
            r = await self._automation.take_screenshot()
            return f"Screenshot saved: {r.get('filepath', 'memory')}"
        return "Automation not available"

    async def _type_text(self, text: str) -> str:
        if self._automation:
            r = await self._automation.type_text(text)
            return r.message
        return "Automation not available"

    async def _press_key(self, key: str) -> str:
        if self._automation:
            r = await self._automation.press_key(key)
            return r.message
        return "Automation not available"

    async def _list_files(self, directory: str) -> str:
        if self._automation:
            files = await self._automation.list_files(directory)
            return "\n".join(f"{'[DIR]' if f['is_dir'] else '[FILE]'} {f['name']}" for f in files[:20])
        return "Automation not available"

    async def _run_cmd(self, command: str) -> str:
        if self._automation:
            r = await self._automation.run_command(command)
            data = r.data or {}
            return data.get("stdout", r.message)[:1000]
        return "Automation not available"


class FileOrganizerAgent(BaseAgent):
    """Intelligent file organization agent"""

    def __init__(self, automation=None):
        self._automation = automation
        super().__init__(
            agent_id="file_organizer",
            name="FileOrganizerAgent",
            description="Organizes, renames, and manages files intelligently.",
        )

    def _register_tools(self):
        self.add_tool(Tool("list_files", "List files", self._list_files, {"directory": "string"}))
        self.add_tool(Tool("move_file", "Move a file", self._move_file, {"src": "string", "dst": "string"}))
        self.add_tool(Tool("create_folder", "Create a folder", self._create_folder, {"path": "string"}))
        self.add_tool(Tool("search_files", "Search for files", self._search_files, {"directory": "string", "query": "string"}))

    async def _list_files(self, directory: str) -> str:
        if self._automation:
            files = await self._automation.list_files(directory)
            return json.dumps([{"name": f["name"], "is_dir": f["is_dir"], "size": f["size"]} for f in files[:30]])
        return "[]"

    async def _move_file(self, src: str, dst: str) -> str:
        if self._automation:
            r = await self._automation.move_file(src, dst)
            return r.message
        return "Automation not available"

    async def _create_folder(self, path: str) -> str:
        try:
            import os
            os.makedirs(path, exist_ok=True)
            return f"Created folder: {path}"
        except Exception as e:
            return f"Error: {e}"

    async def _search_files(self, directory: str, query: str) -> str:
        if self._automation:
            results = await self._automation.search_files(directory, query)
            return "\n".join(results[:20])
        return ""


# ─────────────────────────────────────────────
# Agent Manager
# ─────────────────────────────────────────────

class AgentManager:
    def __init__(self, automation=None, ollama_manager=None):
        self.automation = automation
        self.ollama = ollama_manager
        self.agents: Dict[str, BaseAgent] = {}
        self.running_tasks: Dict[str, asyncio.Task] = {}
        self._load_default_agents()

    def _load_default_agents(self):
        self.agents["coding"] = CodingAgent()
        self.agents["research"] = ResearchAgent()
        self.agents["automation"] = AutomationAgent(self.automation)
        self.agents["file_organizer"] = FileOrganizerAgent(self.automation)

    def get_agent(self, agent_id: str) -> Optional[BaseAgent]:
        return self.agents.get(agent_id)

    def list_agents(self) -> List[Dict]:
        return [
            {
                "id": aid,
                "name": agent.name,
                "description": agent.description,
                "tools": [t.to_dict() for t in agent.tools],
                "is_running": agent.is_running,
            }
            for aid, agent in self.agents.items()
        ]

    async def run_agent(
        self,
        agent_id: str,
        task: str,
        on_step: Optional[Callable] = None,
    ) -> Dict:
        agent = self.get_agent(agent_id)
        if not agent:
            return {"error": f"Agent '{agent_id}' not found"}

        if not self.ollama:
            return {"error": "Ollama not available"}

        return await agent.run(task, self.ollama, on_step=on_step)
