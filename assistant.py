#!/usr/bin/env python3

import asyncio
import json
import re
from pathlib import Path
from prompt_toolkit import prompt
from prompt_toolkit.history import FileHistory
from prompt_toolkit.key_binding import KeyBindings
from response_phase import ResponsePhaseTracker
from rich import print as rich_print
from rich import table
from rich.panel import Panel
from rich.status import Status
from typing import Tuple

from action_processor import ActionProcessor, ActionResponseError
from autocomplete import UnifiedCompleter
from chat_history import ChatHistory
from config_manager import CONFIG, MODELS, SYSTEM_PROMPT, MAX_SESSION_TOKENS, CHARS_PER_TOKEN
from file_manager import FileManager
from ollama_client import OllamaClient, OllamaClientError

NONE = "NONE"
BREAK = "BREAK"
CONTINUE = "CONTINUE"
MAX_AGENT_ITERATIONS = 15
MAX_RESPONSE_ATTEMPTS = 2


class Assistant:
    """High-level Orchestrator for the AI Agent."""

    def __init__(self):
        self.model = MODELS.default
        self.history = ChatHistory(MAX_SESSION_TOKENS)
        self.file_manager = FileManager()
        self.action_processor = ActionProcessor(self.file_manager)
        self.history_log_path = Path.cwd() / CONFIG['settings']['chat_history_file']
        self.history.add_message("system", SYSTEM_PROMPT)
        self._save_history()
        self.is_thinking_allowed = True
        self.bypass_permissions = False
        
        self.attach_pattern = re.compile(r'@([a-zA-Z0-9_\-\.\/]+)')
        
        self.commands = ['/stats', '/clear', '/help', '/default', 
            '/fast', '/strong', '/max', '/ls_dir', '/exit', 
            '/model', '/pure', '/diff', '/limit', '/think', '/no_think', '/allow_all', '/allow_auto'
        ]
        self.completer = UnifiedCompleter(self.commands, self.file_manager)

        # Initialize command registry
        self._register_commands()

        self.kb = KeyBindings()
        @self.kb.add('escape', 'enter')
        def _(event):
            event.current_buffer.insert_text('\n')

        @self.kb.add('enter')
        def _(event):
            event.current_buffer.validate_and_handle()

    def _register_commands(self) -> None:
        """Registers command handlers into a dispatch map."""
        self._command_registry = {
            "/stats": self._cmd_stats,
            "/clear": self._cmd_clear,
            "/help": self._cmd_help,
            "/ls_dir": self._cmd_ls_dir,
            "/no_think": self._cmd_no_think,
            "/think": self._cmd_think,
            "/allow_all": self._cmd_allow_all,
            "/allow_auto": self._cmd_allow_auto,
            "/diff": self._cmd_diff,
        }

    def _save_history(self) -> None:
        """Overwrite the session log with the current conversation messages."""
        try:
            self.history_log_path.write_text(
                json.dumps(self.history.get_history(), indent=2, ensure_ascii=False)
                + "\n",
                encoding="utf-8",
            )
        except OSError as error:
            rich_print(f"[red]Could not save {self.history_log_path}: {error}[/red]")

    def _record_agent_diagnostic(self, message: str) -> None:
        """Persist why an agent request stopped so it is visible in .history.chat."""
        rich_print(f"[yellow]{message}[/yellow]")
        self.history.add_context(
            f"=== AGENT REQUEST DIAGNOSTIC ===\n{message}\n==="
        )
        self._save_history()

    def handle_attachment_logic(self, user_input: str):
        """Processes file attachments identified by the @ symbol notation."""
        matches = self.attach_pattern.findall(user_input)
        for file_path_str in matches:
            try:
                content = self.file_manager.read_file(file_path_str)
                self.history.add_context(
                    f"=== ATTACHED FILE CONTEXT [{file_path_str}] ===\n{content}\n===",
                    defer_until_next_user=True,
                )
                rich_print(f"[green]Attached context from: {file_path_str}[/green]")
            except Exception as e:
                rich_print(f"[red]Error linking {file_path_str}: {e}[/red]")

    def _extract_option(self, prompt: str, option: str) -> Tuple[bool, str]:
        """Returns (True, stripped_prompt) if option is found, else (False, prompt)."""
        pattern = re.compile(re.escape(option), re.IGNORECASE)
        if not pattern.search(prompt):
            return False, prompt
        
        stripped = pattern.sub('', prompt).strip()
        return True, stripped

    def handle_commands(self, cmd: str, user_input: str) -> Tuple[str, bool]:
        """Dispatches commands to their respective handlers."""
        if cmd == "/exit":
            return BREAK, True

        # Check for /pure first
        is_pure, remaining_cmd = self._extract_option(cmd, "/pure")
        attach_system_prompt = not is_pure
        
        if is_pure:
            rich_print("[dim]No system context will be attached to this prompt.[/dim]")
            # If there's nothing left after stripping /pure, we stop here
            if not remaining_cmd.strip():
                rich_print("[yellow]No user prompt added.[/yellow]")
                return CONTINUE, attach_system_prompt
            # Update cmd to the stripped version for further dispatching
            cmd = remaining_cmd.strip()

        # Handle special cases
        if cmd.startswith("/") and (cmd[1:] in MODELS.list_keys()):
            return self._cmd_model_switch(cmd), attach_system_prompt
        
        if cmd.startswith("/model"):
            return self._cmd_model_set(user_input), attach_system_prompt

        if self._extract_option(cmd, "/limit")[0]:
            return self._cmd_limit(user_input), attach_system_prompt

        # Standard dispatch from registry
        handler = self._command_registry.get(cmd)
        if handler:
            result = handler()
            return result, attach_system_prompt

        return NONE, attach_system_prompt

    def _cmd_stats(self):
        params, ctx = OllamaClient.get_stats(self.model)
        tokens_used = self.history.get_token_count()
        t = table.Table(title="Model Statistics", box=None, border_style="blue")
        t.add_column("Category", style="bold")
        t.add_column("Value", style="cyan")
        t.add_row("Model Name", self.model)
        t.add_row("Parameters", params)
        t.add_row("Token Window Limit", ctx)
        t.add_row("Imposed Token Limit", str(self.history.get_limit()))
        t.add_row("Tokens Currently Used", str(tokens_used))
        rich_print(t)
        return CONTINUE

    def _cmd_clear(self):
        self.history.clear()
        self._save_history()
        rich_print("[dim]Context reset to base configuration environment parameters.[/dim]")
        return CONTINUE

    def _cmd_help(self):
        rich_print("""
            [yellow]--- Core Terminal Directory Control Matrix ---[/yellow]
- /stats            Inspect base parameter constraints
- /clear            Wipe dynamic runtime memory array
- /default          Switch to default structural mapping
- /fast             Switch to swift execution layout
- /strong           Switch to deep inference layout
- /max              Switch to max inference layout
- /diff             Toggle full patch diff output
- /ls_dir           List all target contents recursively
- @filename         Bind target resource context array
- Alt+Enter         Insert newline for multi-line copy/pasting
            """)
        return CONTINUE

    def _cmd_model_switch(self, cmd):
        key = "default" if cmd == "/default" else cmd[1:]
        self.model = MODELS.get(key)
        rich_print(f"[green]Active runtime model targets updated: {self.model}[/green]")
        return CONTINUE

    def _cmd_model_set(self, user_input):
        parts = user_input.split()
        if len(parts) > 1:
            self.model = parts[1]
            rich_print(f"Switched model pointer: {self.model}")
        return CONTINUE

    def _cmd_diff(self):
        self.action_processor.show_patch_diff = not self.action_processor.show_patch_diff
        state = "enabled" if self.action_processor.show_patch_diff else "disabled"
        rich_print(f"[green]Full patch diffs {state}.[/green]")
        return CONTINUE

    def _cmd_no_think(self):
        self.is_thinking_allowed = False
        rich_print("[green]Thinking disabled. The model will be instructed to skip its internal reasoning process.[/green]")
        return CONTINUE

    def _cmd_think(self):
        self.is_thinking_allowed = True
        rich_print("[green]Thinking enabled. The model can use its internal reasoning process.[/green]")
        return CONTINUE

    def _cmd_limit(self, user_input):
        try:
            new_limit = int(user_input.split()[-1])
            self.history.set_limit(new_limit)
            rich_print(f"[green]Token limit updated to: {new_limit}[/green]")
            return CONTINUE
        except (ValueError, IndexError):
            rich_print("[red]Invalid limit value. Please provide an integer.[/red]")
            return CONTINUE

    def _cmd_ls_dir(self):
        file_list = self.file_manager.list_files()
        content = str(file_list)
        self.history.add_context(
            f"=== GOT FILE LIST FROM CURRENT DIRECTORY ===\n{content}\n===",
            defer_until_next_user=True,
        )
        rich_print(f"[green]Read file list from current directory.[/green]")
        for f in file_list: 
            rich_print(f"  - [cyan]{f}[/cyan]")
        return CONTINUE

    def _cmd_allow_all(self):
        self.bypass_permissions = True
        rich_print(f"[green]Permissions bypassed. All actions will execute without confirmation.[/green]")
        return CONTINUE

    def _cmd_allow_auto(self): 
        self.bypass_permissions = False
        rich_print(f"[green]Permissions not bypassed. Only read actions will execute without confirmation.[/green]")
        return CONTINUE

    def _format_markdown_to_rich(self, text: str) -> str:
        """Converts basic markdown bold (**text**) to rich markup ([bold]text[/bold])."""
        return re.sub(r'\*\*(.*?)\*\*', r'[bold]\1[/bold]', text)

    async def run_agent_request(self, attach_system_prompt: bool) -> str:
        """Continue model turns and return the request outcome."""
        for iteration in range(1, MAX_AGENT_ITERATIONS + 1):
            messages = self.history.get_history(attach_system_prompt)
            for response_attempt in range(MAX_RESPONSE_ATTEMPTS):
                rich_print("\n[cyan]AI:[/cyan] ", end="", flush=True)

                full_response = ""
                thinking_tokens = 0
                response_phase = ResponsePhaseTracker()
                displayed_status = None
                try:
                    with Status(
                        f"[dim]Thinking (iteration {iteration}/"
                        f"{MAX_AGENT_ITERATIONS})...[/dim]",
                        spinner="dots",
                    ) as status:
                        async for chunk in OllamaClient.chat_stream(
                            self.model, messages, self.is_thinking_allowed
                        ):
                            response, is_thinking = chunk
                            if is_thinking:
                                thinking_tokens += len(response) / CHARS_PER_TOKEN
                                if not full_response:
                                    displayed_status = (
                                        f"Iteration {iteration}/"
                                        f"{MAX_AGENT_ITERATIONS}: "
                                        f"thinking ({int(thinking_tokens):,} tokens)..."
                                    )
                                    status.update(f"[dim]{displayed_status}[/dim]")
                            elif response:
                                full_response += response
                                phase = response_phase.feed(response)
                                phase_description = {
                                    "message": "Writing message...",
                                    "content": "Writing content...",
                                    "actions": "Writing actions...",
                                }.get(phase, "Generating response...")
                                phase_status = (
                                    f"Iteration {iteration}/"
                                    f"{MAX_AGENT_ITERATIONS}: "
                                    f"{phase_description}"
                                )
                                if phase_status != displayed_status:
                                    displayed_status = phase_status
                                    status.update(f"[dim]{phase_status}[/dim]")
                except OllamaClientError as error:
                    print()
                    self._record_agent_diagnostic(
                        f"Model request failed on iteration {iteration}/"
                        f"{MAX_AGENT_ITERATIONS}, attempt "
                        f"{response_attempt + 1}/{MAX_RESPONSE_ATTEMPTS}: {error}"
                    )
                    return "failed"

                print()
                if not full_response:
                    self._record_agent_diagnostic(
                        f"Model {self.model} returned no response content on "
                        f"iteration {iteration}/{MAX_AGENT_ITERATIONS} after "
                        f"one retry with thinking disabled "
                        f"(initial thinking estimate: "
                        f"{int(thinking_tokens):,} tokens)."
                    )
                    return "failed"

                try:
                    parsed_response = self.action_processor.parse_response(
                        full_response
                    )
                except ActionResponseError as error:
                    if response_attempt + 1 < MAX_RESPONSE_ATTEMPTS:
                        messages = [
                            *messages,
                            {"role": "assistant", "content": full_response},
                            {
                                "role": "user",
                                "content": (
                                    "Your previous response failed validation: "
                                    f"{error} Return only one complete JSON "
                                    "object with a string \"message\" field "
                                    "and an \"actions\" array. Do not include "
                                    "markdown fences or text outside the JSON."
                                ),
                            },
                        ]
                        rich_print(
                            "[yellow]The model response was invalid; retrying "
                            "once with a JSON repair prompt.[/yellow]"
                        )
                        continue

                    self._record_agent_diagnostic(
                        f"Model {self.model} returned an invalid response "
                        f"twice on iteration {iteration}/"
                        f"{MAX_AGENT_ITERATIONS} "
                        f"(response length: {len(full_response)} characters): "
                        f"{error}"
                    )
                    return "failed"
                break

            self.history.add_message("assistant", full_response)
            self._save_history()

            conversation_text = parsed_response["message"]
            if conversation_text:
                rich_print(self._format_markdown_to_rich(conversation_text))
            else:
                rich_print(full_response)

            # print()
            action_results = await self.action_processor.process(full_response, self.bypass_permissions)
            
            # Print token count after each AI response
            token_count = self.history.get_token_count()
            rich_print(f"[dim]Tokens used so far: {token_count}/{self.history.get_limit()}[/dim]")
            
            if not parsed_response["actions"]:
                return "completed"

            if not action_results:
                action_types = ", ".join(
                    action["type"] for action in parsed_response["actions"]
                )
                missing_results = (
                    f"No results were returned for requested action(s): "
                    f"{action_types}."
                )
                rich_print(f"[yellow]{missing_results} Continuing the request.[/yellow]")
                action_results = [missing_results]

            summary_items = []
            for result in action_results:
                if isinstance(result, dict) and result.get("type") == "read_success":
                    self.history.add_file_snapshot(
                        result["path"], result["content"]
                    )
                    summary_items.append(f"- {result['status']}")
                else:
                    summary_items.append(f"- {result}")

            summary = "\n".join(summary_items)
            self.history.add_context(
                f"=== TOOL EXECUTION ENVIRONMENT STATUS UPDATE ===\n{summary}"
            )
            self._save_history()
            if any(str(result) == "Execution denied by user permission gate."
                   for result in action_results):
                return "denied"
        else:
            self._record_agent_diagnostic(
                f"Stopped after {MAX_AGENT_ITERATIONS} model iterations. "
                "The request may be incomplete."
            )
            return "iteration_limit"
    
    async def run_async(self):
        """Asynchronous execution core loop."""
        rich_print(Panel(f"Connected to Ollama Backend Layer\nDefault Model: {self.model}\nToken Window Limit: {self.history.get_limit()}", 
                         title="System Initialization Active", subtitle="Type /help for options", border_style="blue"))
        rich_print("[dim] Hint: Use [bold]Alt+Enter[/bold] or [bold]Esc+Enter[/bold] to write multi-line text snippets; press [bold]Enter[/bold] to submit.[/dim]")
        
        while True:
            try:
                user_input = await asyncio.to_thread(
                    prompt,
                    "\nUser > ", 
                    history=FileHistory(CONFIG['settings']['user_prompt_history_file']),
                    completer=self.completer,
                    key_bindings=self.kb,
                    multiline=True
                )
                if not user_input.strip(): continue
                
                cmd = user_input.lower().strip()

                action, attach_system_prompt = self.handle_commands(cmd, user_input)
                if action == BREAK:
                    break
                elif action == CONTINUE:
                    # Command executed, skip message processing and jump to next input
                    continue
                elif action == NONE:
                    # Not a command, proceed to handle attachments and input
                    self.handle_attachment_logic(user_input)
                    clean_input = self.attach_pattern.sub('', user_input).strip()
                    
                    if not attach_system_prompt:
                        _, clean_input = self._extract_option(clean_input, "/pure")
                        clean_input = clean_input.strip()
                    
                    if not clean_input: continue

                    self.history.add_message("user", clean_input)
                    self._save_history()
                    outcome = await self.run_agent_request(attach_system_prompt)
                    if outcome != "completed":
                        rich_print(f"\n[yellow]Agent request ended with status: {outcome}.[/yellow]")
                else:
                    # Fallback for unexpected action types
                    pass

            except (EOFError, KeyboardInterrupt):
                rich_print("\n[yellow]Shutdown intercept caught. Graceful exit initiated.[/yellow]")
                break
            except Exception as e:
                rich_print(f"[red]Fatal Runtime Exception: {e}[/red]")
