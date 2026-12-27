import os
from pathlib import Path
from typing import List
from config_manager import IGNORED_DIRS, CONFIG

class FileManager:
    """Handles all filesystem operations with robust sandbox security and optimization."""
    def __init__(self):
        self.base_dir = Path.cwd().resolve()
        self._ignored_set = set(IGNORED_DIRS)
        self._allowed_paths = []
        for p in CONFIG.get("settings", {}).get("allowed_paths", []):
            self._allowed_paths.append(Path(p).expanduser().resolve())

    def _is_safe_path(self, path: Path) -> bool:
        """Strict sandbox check using commonpath extraction."""
        try:
            target_path = Path(os.path.abspath(path)).resolve()
            # Start with paths from config
            allowed_paths = [p.resolve() for p in self._allowed_paths]
            # Always allow the base directory
            allowed_paths.append(self.base_dir)
            # Also allow ~/coding
            coding_dir = Path("~").expanduser().resolve()
            allowed_paths.append(coding_dir)

            for allowed in allowed_paths:
                if os.path.commonpath([str(allowed), str(target_path)]) == str(allowed):
                    return True
            return False
        except Exception:
            return False

    def _validate_path(self, filename: str) -> None:
        full_path = Path(os.path.abspath(os.path.expanduser(filename)))
        if not self._is_safe_path(full_path):
            raise PermissionError(f"Access denied: {filename} points outside the sandbox boundary.")

    def list_dir(self, path: str) -> List[str]:
        """Lists the contents of a directory after validating it is within the sandbox."""
        full_path = Path(os.path.abspath(os.path.expanduser(path))).resolve()
        if not self._is_safe_path(full_path):
            raise PermissionError(f"Access denied: {path} points outside the sandbox boundary.")
        if not full_path.is_dir():
            raise NotADirectoryError(f"Not a directory: {path}")
        return os.listdir(full_path)

    def list_files(self, max_depth: int = 3) -> List[str]:
        """Efficiently lists files while skipping ignored directories."""
        files = []
        for root, dirs, file_names in os.walk(self.base_dir):
            dirs[:] = [d for d in dirs if d not in self._ignored_set and not d.startswith('.')]
            rel_root = os.path.relpath(root, self.base_dir)
            if rel_root == ".":
                depth = 0
            else:
                depth = rel_root.count(os.sep) + 1
            if depth > max_depth:
                continue
            for f in file_names:
                if not f.startswith('.'):
                    if rel_root == ".":
                        files.append(f)
                    else:
                        files.append(os.path.join(rel_root, f).replace(os.sep, '/'))
        return files

    def read_file(self, filename: str) -> str:
        """Reads content from a file safely inside the sandbox constraint boundaries."""
        self._validate_path(filename)
        if not Path(filename).is_file():
            raise FileNotFoundError(f"File not found: {filename}")
        return Path(filename).read_text(encoding='utf-8')

    def write_file(self, filename: str, content: str) -> str:
        """Writes content to a file, enforcing sandbox parameters."""
        self._validate_path(filename)
        Path(filename).parent.mkdir(parents=True, exist_ok=True)
        Path(filename).write_text(content, encoding='utf-8')
        return filename

    def patch_file(self, filename: str, search_text: str, replace_text: str) -> str:
        """Replaces a specific block of text within a file with robust matching."""
        full_content = self.read_file(filename)
        
        search_block = search_text
        
        variants = [
            search_block,
            '\n'.join([line.rstrip() for line in search_block.splitlines()]),
            search_block.rstrip()
        ]
        for block in variants:
            if block and block in full_content:
                new_content = full_content.replace(block, replace_text, 1)
                return self.write_file(filename, new_content)

        search_lines = [line.strip() for line in search_block.splitlines()]
        source_lines = full_content.splitlines(keepends=True)
        if search_lines and source_lines:
            normalized_source_lines = [
                line.rstrip('\r\n').strip() for line in source_lines
            ]
            offsets = [0]
            for line in source_lines:
                offsets.append(offsets[-1] + len(line))

            matches = []
            for start in range(len(source_lines) - len(search_lines) + 1):
                end = start + len(search_lines)
                if normalized_source_lines[start:end] != search_lines:
                    continue

                match_end = offsets[end]
                if not search_block.endswith(('\n', '\r')):
                    match_end -= len(source_lines[end - 1]) - len(
                        source_lines[end - 1].rstrip('\r\n')
                    )
                matches.append((offsets[start], match_end))

            if len(matches) == 1:
                start, end = matches[0]
                new_content = full_content[:start] + replace_text + full_content[end:]
                return self.write_file(filename, new_content)
            if len(matches) > 1:
                raise ValueError(
                    f"Could not patch {filename}: whitespace-insensitive search "
                    "matched multiple locations."
                )

        raise ValueError(f"Could not find exact block match inside {filename}.")

    def delete_file(self, filename: str) -> str:
        """Deleted a file within the sandbox."""
        self._validate_path(filename)
        if Path(filename).exists() and Path(filename).is_file():
            Path(filename).unlink()
            return f"Deleted {filename}"
        else:
            raise FileNotFoundError(f"File not found: {filename}")