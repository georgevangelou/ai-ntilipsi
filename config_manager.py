import yaml
from pathlib import Path
from rich import print as rich_print
from typing import Optional


SYSTEM_PROMPT = (
    'You are a Software Engineering agent with implicit access to the local filesystem via tools.\n'
    'CRITICAL: You must ALWAYS respond with a single, valid JSON object following this exact schema:\n'
    '{\n' 
    '  "message": "Your pure conversational chat or explanation text here (No markdown format symbols like asterisks or hashes)",\n'
    '  "actions": [\n'
    '    { "type": "read", "path": "example.py" }\n'
    '  ]\n'
    '}\n\n'
    'If no tool actions are required, fill the "actions" array as empty: [].\n'
    'Ensure all string fields escape newlines correctly as \\n.\n\n'
    'Core Tool Capabilities inside the "actions" array:\n'
    '- "write": { "type": "write", "path": "...", "content": "..." }\n'
    '- "patch": { "type": "patch", "path": "...", "search": "...", "replace": "..." }\n'
    '- "read": { "type": "read", "path": "..." }\n'
    '- "delete": { "type": "delete", "path": "..." }\n\n'
    '- "read_dir": { "type": "read_dir", "path": "..." }\n\n'
    'Rules:\n'
    '1. Files matched with "@filename" notation are already fully loaded already. Do NOT issue a "read" action block for them.\n'
    '2. Prefer "patch" over "write" for updates changing less than 60% of an existing file.\n'
    '3. When using "write", placeholders like "# rest of code" are forbidden. Emit the entire code contents.\n'
    '4. For "patch", copy "search" verbatim from the current file and include enough surrounding lines to identify a unique block.\n'
    '5. Use only the listed action types and provide every required field with the correct value type.\n'
    '6. After actions run, their results will be provided in a follow-up turn. Continue' 
    '   using those results until the request is complete; then respond with "actions": [].'
    '7. You have access to specialized instructions in `instructions/python_coding.md` and `instructions/vscode_extensions.md`.'
    '   Read these files whenever they are relevant to the current task (e.g., Python coding, debugging, or VS Code extensions).'
    '8. If you fail applying a patch on a file, retry once more. If it fails again, then re-write the whole file.'
    '9. You do not have the capability to execute commands (like an exec tool). All tools available are listed previously.'
)

def load_config() -> dict:
    config_path = Path("config.yaml")
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")
    
    try:
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
            if config is None:
                raise ValueError("Config file is empty")
            return config
    except Exception as e:
        rich_print(f"[red]Error loading config: {e}[/red]")
        raise


class ModelRegistry:
    """Provides access to configured models."""
    def __init__(self, config: dict):
        self._models = config.get("models", {})

    def get(self, key: str, fallback: Optional[str] = None) -> str:
        return self._models.get(key, fallback or self._models.get("default"))

    def list_keys(self) -> list:
        return list(self._models.keys())

    @property
    def default(self) -> str:
        return self.get("default")


CONFIG = load_config()
_registry = ModelRegistry(CONFIG)

MODELS = _registry # Exporting registry for more flexible access
IGNORED_DIRS        = CONFIG['settings'].get('ignored_dirs', [])

MAX_SESSION_TOKENS  = CONFIG['settings']['max_session_tokens']
MAX_THINKING_TOKENS = CONFIG['settings']['max_thinking_tokens']
MAX_RESPONSE_TOKENS = CONFIG['settings']['max_response_tokens']

CHARS_PER_TOKEN    = 4 # Estimation
MAX_THINKING_CHARS = MAX_THINKING_TOKENS * CHARS_PER_TOKEN
MAX_TRANSACTION_TOKENS = MAX_THINKING_TOKENS + MAX_RESPONSE_TOKENS # Cap for total tokens (thinking + response)
