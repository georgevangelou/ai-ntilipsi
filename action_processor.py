import re
import json
import asyncio
import difflib
from typing import Any, Dict, List, Union
from prompt_toolkit import prompt
from rich import print as rich_print
from rich.syntax import Syntax
from file_manager import FileManager


class ActionResponseError(ValueError):
    """Raised when a model response does not match the action protocol."""


class ActionProcessor:
    """Handles parsing and execution of JSON action markers in AI responses."""
    def __init__(self, file_manager: FileManager):
        self.fm = file_manager
        self.show_patch_diff = False

    @staticmethod
    def parse_response(response: str) -> Dict[str, Any]:
        clean_response = re.sub(
            r'<think>.*?</think>', '', response, flags=re.DOTALL
        ).strip()
        try:
            data = json.loads(clean_response)
        except json.JSONDecodeError as error:
            raise ActionResponseError(
                f"Model response is not valid JSON at line {error.lineno}, "
                f"column {error.colno}: {error.msg}."
            ) from error

        if not isinstance(data, dict):
            raise ActionResponseError("Model response must be a JSON object.")
        
        if not isinstance(data.get("message"), str):
            raise ActionResponseError('Response field "message" must be a string.')

        actions = data.get("actions", [])
        
        if not isinstance(actions, list):
            raise ActionResponseError('Response field "actions" must be a list.')

        required_fields = {
            "read": {"path"},
            "write": {"path", "content"},
            "patch": {"path", "search", "replace"},
            "delete": {"path"},
            "read_dir": {"path"},
        }
        for index, action in enumerate(actions):
            if not isinstance(action, dict):
                raise ActionResponseError(
                    f"Action {index + 1} must be a JSON object."
                )
            action_type = action.get("type")
            if not isinstance(action_type, str) or action_type not in required_fields:
                raise ActionResponseError(
                    f'Action {index + 1} has unsupported type "{action_type}".'
                )

            missing = required_fields[action_type] - action.keys()
            if missing:
                raise ActionResponseError(
                    f"Action {index + 1} ({action_type}) is missing required "
                    f"field(s): {', '.join(sorted(missing))}."
                )

            filename = action["path"]
            if not isinstance(filename, str) or not filename.strip():
                raise ActionResponseError(
                    f"Action {index + 1} field \"path\" must be a non-empty string."
                )

            for field in required_fields[action_type] - {"path"}:
                value = action[field]
                if field in {"search", "replace"} and isinstance(value, list):
                    if not all(isinstance(line, str) for line in value):
                        raise ActionResponseError(
                            f"Action {index + 1} field \"{field}\" must be a "
                            "string or a list of strings."
                        )
                elif not isinstance(value, str):
                    raise ActionResponseError(
                        f"Action {index + 1} field \"{field}\" must be a string."
                    )

        return data

    async def process(self, response: str, bypass_permissions: bool) -> List[Union[str, Dict]]:
        results = []
        data = self.parse_response(response)
        pending_actions = []
        actions = data.get("actions", [])

        for action in actions:
            action_type = action["type"]
            path = action["path"]
            if action_type == "read":
                try:
                    content = self.fm.read_file(path)
                    rich_print(f"[green]> Read: {path}[/green]")
                    results.append({
                        "type": "read_success",
                        "path": path,
                        "content": content,
                        "status": (
                            f"Successfully read {path}. "
                            f"Content length: {len(content)} chars."
                        )
                    })
                except Exception as error:
                    rich_print(f"[red][ERROR] {error}[/red]")
                    results.append(f"Error reading {path}: {error}")
            elif action_type == "read_dir":
                try:
                    files = self.fm.list_dir(path)
                    rich_print(
                        f"[green][SYSTEM] Found in '{path}' following items: "
                        f"{files}[/green]"
                    )
                    results.append(f"Successfully found files/dirs: {files}")
                except Exception as error:
                    rich_print(f"[red][ERROR] {error}[/red]")
                    results.append(f"Error reading {path}: {error}")
            else:
                pending_actions.append(action)

        if pending_actions:
            rich_print(
                f"\n[yellow]PERMISSION REQUESTED for "
                f"{len(pending_actions)} actions:[/yellow]"
            )
            for action in pending_actions:
                rich_print(
                    f"  - {action['type'].capitalize()} targeting: "
                    f"{action['path']}"
                )

            allow = bypass_permissions
            if not bypass_permissions:
                user_choice = await asyncio.to_thread(
                    prompt, "Proceed with all actions? (y/n): "
                )
                allow = user_choice.lower().strip() in ["y", "yes"]
                
            if allow:
                for action in pending_actions:
                    action_type = action["type"]
                    filename = action["path"]
                    try:
                        if action_type == "write":
                            path = self.fm.write_file(filename, action["content"])
                            rich_print(
                                f"[green][SYSTEM] File configured: {path}[/green]"
                            )
                            results.append(f"Successfully wrote {filename}")
                        elif action_type == "patch":
                            search_val = action["search"]
                            replace_val = action["replace"]
                            if isinstance(search_val, list):
                                search_val = "\n".join(search_val)
                            if isinstance(replace_val, list):
                                replace_val = "\n".join(replace_val)

                            original = (
                                self.fm.read_file(filename)
                                if self.show_patch_diff else None
                            )
                            path = self.fm.patch_file(
                                filename, search_val, replace_val
                            )
                            if original is not None:
                                updated = self.fm.read_file(filename)
                                diff = "".join(difflib.unified_diff(
                                    original.splitlines(keepends=True),
                                    updated.splitlines(keepends=True),
                                    fromfile=f"a/{filename}",
                                    tofile=f"b/{filename}",
                                ))
                                if diff:
                                    rich_print(Syntax(diff, "diff", theme="monokai"))
                                else:
                                    rich_print("[dim]Patch made no changes.[/dim]")
                            rich_print(
                                f"[green][SYSTEM] File patched successfully: "
                                f"{path}[/green]"
                            )
                            results.append(f"Successfully patched {filename}")
                        elif action_type == "delete":
                            result = self.fm.delete_file(filename)
                            rich_print(f"[green][SYSTEM] {result}[/green]")
                            results.append(result)
                    except Exception as error:
                        rich_print(f"[red][ERROR] {error}[/red]")
                        results.append(
                            f"Error executing {action_type} on {filename}: {error}"
                        )
            else:
                results.append("Execution denied by user permission gate.")

        return results
