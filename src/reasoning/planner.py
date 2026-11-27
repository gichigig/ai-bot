"""Action planner coordinating prompt construction, Ollama queries, and JSON parsing."""
import json
from typing import List, Optional

from src.core.actions import ActionProposal, ActionType, parse_action
from src.perception.perception_engine import ScreenContext
from src.storage.database import ActionRecord
from src.reasoning.ollama_client import BaseOllamaClient, OllamaClient
from src.reasoning.prompt_builder import PromptBuilder


class ActionPlanner:
    """Queries local Qwen model and produces validated ActionProposals."""

    def __init__(
        self,
        ollama_client: Optional[BaseOllamaClient] = None,
        prompt_builder: Optional[PromptBuilder] = None,
    ):
        self.client = ollama_client or OllamaClient()
        self.prompt_builder = prompt_builder or PromptBuilder()

    async def plan_next_action(
        self,
        task_instruction: str,
        screen_context: Optional[ScreenContext] = None,
        recent_actions: Optional[List[ActionRecord]] = None,
        max_retries: int = 2,
    ) -> ActionProposal:
        """
        Query Qwen for the next action, parse the structured JSON, and handle retries on syntax errors.
        """
        messages = self.prompt_builder.build_messages(
            task_instruction=task_instruction,
            screen_context=screen_context,
            recent_actions=recent_actions,
        )

        last_error = ""
        for attempt in range(max_retries + 1):
            raw_response = await self.client.chat(messages)

            try:
                action = parse_action(raw_response)
                return action
            except Exception as e:
                last_error = str(e)
                # Append targeted correction prompt for the next attempt
                allowed_types = [a.value for a in ActionType]
                messages.append({"role": "assistant", "content": raw_response})
                messages.append({
                    "role": "user",
                    "content": (
                        f"ERROR: Your previous response was rejected ({last_error}).\n"
                        f"Allowed action_type values are strictly: {allowed_types}.\n"
                        "To create a new file, use `create_file` with `filename` (e.g. 'grid.py'). "
                        "To write code, use `type_text`. To save, use `press_key` with key='s', modifiers=['command']. "
                        "Output ONLY the corrected JSON object now."
                    ),
                })

        raise ValueError(
            f"Failed to obtain a valid action proposal from Qwen after {max_retries + 1} attempts. Last error: {last_error}"
        )
