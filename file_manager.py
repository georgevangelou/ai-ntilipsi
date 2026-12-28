import os
from pathlib import Path

from typing import List
from config_manager import CONFIG, IGNORED_DIRS


class FileManager:
    """Handles all filesystem operations with robust sandbox security and optimization."""
    def __init__(self):
        self.base_dir = Path.cwd().resolve()
        self._ignored_set = set(IGNORED_DIRS)
        self._allowed_paths = []
        for p in CONFIG.get("settings", {}).get("allowed_paths", []):
            self._allowed_paths.append(Path(p).expanduser().resolve())

    def _get_safe_path(self, filename: str) -> Path:
        """Resolves and validates that the path is within allowed boundaries."""
        target_path = Path(os.path.abspath(os.path.expanduser(filename))).resolve()
        for allowed in self._allowed_paths:
            if target_path.is_relative_to(allowed):
                return target_path
        raise PermissionError(f"Access denied: {filename} points outside the sandbox boundary.")

    def list_dir(self, path: str) -> List[str]:
        """Lists the contents of a directory after validating it is within the sandbox."""
        full_path = self._get_safe_path(path)
        if not full_path.is_dir():
            raise NotADirectoryError(f"Not a directory: {path}")
        return os.listdir(full_path)

    def list_files(self, max_depth: int = 3) -> List[str]:
        """Efficiently lists files while skipping ignored directories."""
        files = []
        for root, dirs, file_names in os.walk(self.base_dir):
            dirs[:] = [d for d in dirs if d not in self._ignored_set and not d.startswith('.')]
            rel_root = os.path.relpath(root, self.base_dir)
            depth = 0 if rel_root == "." else rel_root.count(os.sep) + 1
            if depth <= max_depth:
                for f in file_names:
                    if not f.startswith('.'):
                        files.append(os.path.join(rel_root, f).replace(os.sep, '/') if rel_root != "." else f)
        return files

    def read_file(self, filename: str) -> str:
        """Reads content from a file safely inside the sandbox constraint boundaries."""
        full_path = self._get_safe_path(filename)
        if not full_path.is_file():
            raise FileNotFoundError(f"File not found: {filename}")
        return full_path.read_text(encoding='utf-8')

    def write_file(self, filename: str, content: str) -> str:
        """Writes content to a file, enforcing sandbox parameters."""
        full_path = self._get_safe_path(filename)
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content, encoding='utf-8')
        return filename

    def patch_file(self, filename: str, search_text: str, replace_text: str) -> str:
        """Replaces a specific block of text within a file with robust matching."""
        full_content = self.read_file(filename)
        
        # Stage 1: Direct match attempt
        if search_text in full_content:
            new_content = full_content.replace(search_text, replace_text, 1)
            return self.write_file(filename, new_content)

        # Stage 2: Whitespace-agnostic line matching
        search_lines = [line.strip() for line in search_text.splitlines() if line.strip()]
        if not search_lines:
            raise ValueError("Search block is empty or contains only whitespace.")

        source_lines = full-content.splitlines(keepends=True)
        # Note: We use a slightly different approach here to find the best match
        # by looking for the sequence of stripped lines.
        
        # Let's refine the logic to be more robust
        import difflib

        # Normalize source lines for comparison
        normalized_source = [line.strip() for line in source_lines]
        
        match_found = False
        start_idx = -1
        
        for i in range(len(normalized_source) - len(search_lines) + 1):
            if normalized_source[i:i+len(search_lines)] == search_lines:
                start_idx = i
                match_found = True
                break
        
        if match_found:
            # Reconstruct the actual slice from original lines to preserve exact content
            # but we need to know how many lines were in the original search_text
            # because the user might have provided trailing newlines
            actual_search_lines_count = len([l for l in search_text.splitlines() if l.strip()])
            # If the search_text had a trailing newline, we should account for it
            # But usually, we just want the lines themselves.
            
            # To be safe, let's try to find the end index based on the number of lines
            # provided in the search_text input.
            input_lines = search_text.splitlines()
            target_count = len(input_lines)
            
            # Find the end index in the source lines
            end_idx = start_idx + target_count
            
            # Verify end_idx doesn't exceed bounds
            if end_idx > len(source_lines):
                end_idx = len(source_lines)

            new_content = "".join(source_lines[:start_idx]) + replace_text + "".join(source_lines[end_idx:])
            return self.write_file(filename, new_content)

        raise ValueError(f"Could not find exact block match inside {filename}. Tried direct match and whitespace-insensitive line sequence.")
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