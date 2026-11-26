"""The Part 1 coding agent: fix a software issue and submit a git patch."""

from __future__ import annotations

import json
from typing import Any

from assignment.agent.base import (
    DEFAULT_COMPACTION_KEEP_RECENT_STEPS,
    DEFAULT_COMPACTION_MAX_TOKENS,
    Agent,
)
from assignment.agent.tools import EXECUTE_TOOL, SEND_MESSAGE_TOOL
from assignment.env import Environment

class CodeAgent(Agent):
    """An agent that fixes a software issue and submits a git patch."""

    def __init__(
        self,
        task: str,
        environment: Environment,
        model: str | None = None,
        logs_save_path: str | None = None,
        step_limit: int = 100,
        skills_path: str | None = None,
        auto_stop_environment: bool = True,
        compact_threshold_tokens: int | None = None,
        compaction_keep_recent_steps: int = DEFAULT_COMPACTION_KEEP_RECENT_STEPS,
        compaction_max_tokens: int = DEFAULT_COMPACTION_MAX_TOKENS,
    ):
        super().__init__(
            environment=environment,
            model=model,
            logs_save_path=logs_save_path,
            step_limit=step_limit,
            skills_path=skills_path,
            auto_stop_environment=auto_stop_environment,
            compact_threshold_tokens=compact_threshold_tokens,
            compaction_keep_recent_steps=compaction_keep_recent_steps,
            compaction_max_tokens=compaction_max_tokens,
        )
        self.task = task
        self.submitted_patch = ""

        self.tools.extend([EXECUTE_TOOL, SEND_MESSAGE_TOOL])

        system_information = {
            "machine": self.env.machine,
            "release": self.env.release,
            "system": self.env.system,
            "version": self.env.version,
        }
        self.system_prompt = (
            "You are a coding agent that fixes software issues and submits git patches. "
            "Inspect the repository, use the execute tool to make changes, and run "
            "relevant tests to verify your fix. Use send_message to report your results.\n"
            "<system_information>\n"
            f"{json.dumps(system_information, indent=2)}\n"
            "</system_information>"
        )
        self.task_prompt = f"Fix the following software issue:\n\n{self.task}"
        # TODO(1.4): If any skills are available to the agent, make their
        # descriptions/metadata available to the agent in the prompt.
        if self.skills:
            catalog = "\n".join(skill["metadata"] for skill in self.skills.values())
            self.system_prompt += (
                "\n\nReusable skills are available. Call `invoke_skill` with a "
                "skill's name to load its instructions, and follow them in place "
                f"of your default approach.\n\n<skills>\n{catalog}\n</skills>\n"
            )

    def execute_tool_calls(
        self, tool_calls: list[dict[str, Any]]
    ) -> list[dict[str, str]]:
        """Execute ``execute`` and ``send_message`` calls in the code sandbox."""

        observations: list[dict[str, str]] = []
        for tool_call in tool_calls:
            call_id = str(tool_call.get("id", ""))
            function = tool_call.get("function", {})
            tool_name = function.get("name") if isinstance(function, dict) else None
            raw_arguments = function.get("arguments", "{}") if isinstance(function, dict) else "{}"

            try:
                arguments = json.loads(raw_arguments)
                if not isinstance(arguments, dict):
                    raise ValueError("Tool arguments must be a JSON object.")

                if tool_name == "execute":
                    if "command" not in arguments:
                        raise ValueError("Missing required 'command' argument.")
                    command = arguments.pop("command")
                    if not isinstance(command, (str, list)):
                        raise ValueError("'command' must be a string or list of strings.")
                    output = self.env.execute(command, **arguments)
                    content = json.dumps(output, ensure_ascii=False)
                elif tool_name == "send_message":
                    summary = arguments.get("summary")
                    if not isinstance(summary, str):
                        raise ValueError("'summary' must be a string.")
                    content = summary
                    self.finished = True
                elif tool_name == "invoke_skill":
                    name = arguments.get("name")
                    if not isinstance(name, str):
                        raise ValueError("'name' must be a string.")
                    skill = self.skills.get(name)
                    if skill is None:
                        raise ValueError(f"Unknown skill: {name}")
                    content = skill["content"]
                else:
                    content = f"Unknown tool: {tool_name}"
            except (json.JSONDecodeError, TypeError, ValueError) as exc:
                content = f"Tool error: {exc}"
            except Exception as exc:
                content = f"Tool execution failed: {type(exc).__name__}: {exc}"

            observations.append(
                {"role": "tool", "tool_call_id": call_id, "content": content}
            )

        return observations
