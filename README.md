# AI-ntilipsi

A terminal-based AI assistant with local filesystem integration and model switching.

## Features
- **File Interaction**: Read, write, patch, and delete files and read directory contents using a secure sandbox.
- **Model Switching**: Easily switch between different models (fast, default, strong).
- **Context Awareness**: Maintains conversation history and respects token limits.
- **Action Processing**: Parses structured JSON responses to perform file operations.
- **Interactive Completion**: Integrated auto-completion for slash commands and file context (@filename).

## Commands
- `/stats` - Show model parameters
- `/clear` - Clear conversation history
- `/help` - List available commands
- `/default` | `/fast` | `/strong` - Switch models
- `/exit` - Terminate session
- `/model <name>` - Set custom model
- `/pure` - Disable system prompt
- `/diff` - Toggle full patch diff output
- `/self` - Inject active workspace context
- `/ls_dir` - List directory contents
- `@filename` - Attach file context
- `Alt+Enter` - Insert newline for multi-line input

## Usage
```bash
python main.py --model <model_name>
```