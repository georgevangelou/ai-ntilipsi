import unittest

from chat_history import ChatHistory


class ChatHistoryFileSnapshotTests(unittest.TestCase):
    def test_reread_supersedes_previous_snapshot_and_preserves_latest(self):
        history = ChatHistory(token_limit=1000)
        history.add_message("system", "base prompt")

        history.add_file_snapshot("example.py", "old contents")
        history.add_file_snapshot("./example.py", "new contents")

        snapshots = [
            message["content"]
            for message in history.history
            if "AUTO-READ FILE CONTENT" in message["content"]
        ]
        self.assertEqual(len(snapshots), 2)
        self.assertIn("superseded by a newer read", snapshots[0])
        self.assertNotIn("old contents", snapshots[0])
        self.assertIn("new contents", snapshots[1])

        expected_tokens = sum(
            history.count_tokens(message["content"])
            for message in history.history
            if message is not history._system_prompt
        )
        self.assertEqual(history.get_token_count(), expected_tokens)

    def test_clear_forgets_snapshot_tracking(self):
        history = ChatHistory(token_limit=1000)
        history.add_message("system", "base prompt")
        history.add_file_snapshot("example.py", "old contents")
        history.clear()
        history.add_file_snapshot("example.py", "new contents")

        snapshots = [
            message["content"]
            for message in history.history
            if "AUTO-READ FILE CONTENT" in message["content"]
        ]
        self.assertEqual(len(snapshots), 1)
        self.assertIn("new contents", snapshots[0])


if __name__ == "__main__":
    unittest.main()
