"""Core agent loop for Kutty Code — the heart of the system."""

import anthropic
from ..config import KuttyConfig
from ..tools.registry import ToolRegistry, PermissionLevel
from ..ui.terminal import TerminalUI
from .context_manager import ContextManager


class AgentLoop:
    """The core agentic loop: message -> LLM -> tool_use -> execute -> loop."""

    def __init__(
        self,
        client: anthropic.Anthropic,
        config: KuttyConfig,
        tool_registry: ToolRegistry,
        ui: TerminalUI,
        permission_checker=None,
        context_manager: ContextManager | None = None,
    ):
        self.client = client
        self.config = config
        self.tools = tool_registry
        self.ui = ui
        self.permission_checker = permission_checker
        self.conversation: list[dict] = []
        self.system_prompt: str = ""
        self.context_manager = context_manager

    def set_system_prompt(self, prompt: str) -> None:
        self.system_prompt = prompt

    def run_turn(self, user_message: str) -> None:
        """Process one user turn. May involve multiple LLM calls (tool loop)."""
        # Checkpoint: rollback conversation here if anything goes wrong mid-turn,
        # so we never leave orphaned tool_use blocks without tool_result replies.
        checkpoint = len(self.conversation)
        self.conversation.append({"role": "user", "content": user_message})

        try:
            self._run_loop()
        except (KeyboardInterrupt, Exception):
            self.conversation = self.conversation[:checkpoint]
            raise

    def _run_loop(self) -> None:
        """Inner loop — separated so run_turn can checkpoint/rollback cleanly."""
        # Auto-compact if context is getting large
        if self.context_manager:
            self.conversation, was_compacted = self.context_manager.compact_if_needed(self.conversation)
            if was_compacted:
                self.ui.show_info("Context auto-compacted to stay within limits.")

        for iteration in range(self.config.max_iterations):
            # Stream the LLM response and collect content blocks
            collected_content = self._stream_response()

            # Separate tool_use blocks from text blocks
            tool_uses = [b for b in collected_content if b["type"] == "tool_use"]

            if not tool_uses:
                # Pure text response — turn is done
                # Add assistant message to conversation
                self.conversation.append({"role": "assistant", "content": collected_content})
                break

            # Add assistant message with all content blocks (text + tool_use)
            self.conversation.append({"role": "assistant", "content": collected_content})

            # Execute each tool call
            tool_results = []
            for tool_call in tool_uses:
                tool_name = tool_call["name"]
                tool_input = tool_call["input"]
                tool_id = tool_call["id"]

                tool = self.tools.get(tool_name)
                if tool is None:
                    result_text = f"Error: Unknown tool '{tool_name}'"
                else:
                    # Check permissions
                    if self.permission_checker and not self.permission_checker(
                        tool_name, tool_input, tool.permission_level
                    ):
                        result_text = "Permission denied by user."
                    else:
                        self.ui.show_tool_execution(tool_name, tool_input)
                        try:
                            result_text = tool.execute(**tool_input)
                        except Exception as e:
                            result_text = f"Error executing {tool_name}: {type(e).__name__}: {e}"
                        self.ui.show_tool_result(tool_name, result_text)

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_id,
                    "content": result_text,
                })

            # Send tool results back as a user message
            self.conversation.append({"role": "user", "content": tool_results})
        else:
            self.ui.show_warning(f"Reached maximum iterations ({self.config.max_iterations}) for this turn.")

    def _stream_response(self) -> list[dict]:
        """Make a streaming API call and render output in real-time.
        Returns the collected content blocks."""
        collected_blocks = []

        tool_schemas = self.tools.all_schemas()

        # Build API call kwargs
        kwargs = {
            "model": self.config.model,
            "max_tokens": self.config.max_tokens,
            "messages": self.conversation,
            "temperature": self.config.temperature,
        }
        if self.system_prompt:
            kwargs["system"] = self.system_prompt
        if tool_schemas:
            kwargs["tools"] = tool_schemas

        try:
            with self.client.messages.stream(**kwargs) as stream:
                for event in stream:
                    if not hasattr(event, "type"):
                        continue
                    # TextEvent fires once per text token — stream it immediately
                    if event.type == "text":
                        self.ui.stream_text(event.text)
                    # content_block_stop fires when a block is fully assembled
                    elif event.type == "content_block_stop":
                        block = event.content_block
                        if block.type == "text":
                            collected_blocks.append({
                                "type": "text",
                                "text": block.text,
                            })
                        elif block.type == "tool_use":
                            collected_blocks.append({
                                "type": "tool_use",
                                "id": block.id,
                                "name": block.name,
                                "input": block.input if isinstance(block.input, dict) else {},
                            })
                    # Track token usage from message stop event
                    elif event.type == "message_stop" and self.context_manager:
                        try:
                            msg = stream.get_final_message()
                            if msg and msg.usage:
                                self.context_manager.record_usage(
                                    msg.usage.input_tokens,
                                    msg.usage.output_tokens,
                                )
                        except Exception:
                            pass
        finally:
            # Always print newline after streaming — even if interrupted or error
            self.ui.end_stream()

        return collected_blocks
