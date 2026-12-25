import logging
import yaml
from pathlib import Path
from typing import Optional

logger = logging.getLogger("Assistant")

DEFAULT_CONFIG = {
    "models": {
        "fast": "deepseek-r1:1.5b",
        "default": "gemma4:12b-mlx",
        "strong": "gemma4:12b-mlx",
        "max": "gemma4:12b-mlx"
    },
    "settings": {
        "token_limit": 32000,
        "user_prompt_history_file": "user_prompt.history",
        "ignored_dirs": [".git", "__pycache__", "node_modules", ".venv", ".env", ".idea", ".vscode", ".github"],
        "allowed_paths": ["."]
    }
}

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
    '7. ALWAYS read `instructions/python-fact-grounded-coding.md` before analyzing any Python code.' 
    '8. If you fail applying a patch on a file retry for two times. If it fails again, then re-write the whole file.'
)

def load_config() -> dict:
    config_path = Path("config.yaml")
    if config_path.exists():
        try:
            with open(config_path, 'r') as f:
                config = yaml.safe_load(f)
                merged = DEFAULT_CONFIG.copy()
                for key, value in config.items():
                    if isinstance(value, dict) and key in merged:
                        merged[key].update(value)
                    else:
                        merged[key] = value
                return merged
        except Exception as e:
            logger.error(f"Error loading config: {e}. Using defaults.")
    return DEFAULT_CONFIG

CONFIG = load_config()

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

_registry = ModelRegistry(CONFIG)

# Exporting registry for more flexible access
MODELS = _registry

TOKEN_LIMIT = CONFIG['settings']['token_limit']
IGNORED_DIRS = CONFIG['settings'].get('ignored_dirs', [])
