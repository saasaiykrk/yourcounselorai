"""The worker starts as `python -m video.reel.worker` (video/Dockerfile): everything main() uses must be defined
before the `if __name__ == "__main__":` line runs it. Review, 25 Dec 2026: `_limit` was defined after it, so every
job would have failed with NameError in production while imported tests passed."""
import ast
import pathlib
import unittest

WORKER = pathlib.Path(__file__).resolve().parents[1] / "reel" / "worker.py"


class EntryPointTests(unittest.TestCase):
    def test_the_main_guard_is_the_last_statement(self):
        tree = ast.parse(WORKER.read_text(encoding="utf-8"))
        guards = [i for i, n in enumerate(tree.body) if isinstance(n, ast.If) and "__main__" in ast.unparse(n.test)]
        self.assertEqual(guards, [len(tree.body) - 1], "nothing may be defined after the main() call")


if __name__ == "__main__":
    unittest.main()
