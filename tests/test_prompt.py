"""The LLM command prompt must stay in step with the real commands (it is the contract for the API's text-to-command helper)."""
import os
import unittest

import helpers  # noqa: F401
from helpers import SRC, new_ctx
from lmath.registry import COMMANDS
from lmath.results import run_structured

PROMPT = os.path.join(SRC, "lmath_api", "command_prompt.txt")


def sections():
    text = open(PROMPT, encoding="utf-8").read()
    commands = text.split("COMMANDS", 1)[1].split("EXAMPLES", 1)[0]
    examples = text.split("EXAMPLES", 1)[1]
    return text, commands, examples


class PromptTests(unittest.TestCase):
    def test_every_listed_command_exists_and_is_allowed_over_the_api(self):
        _, commands, _ = sections()
        names = [l.split()[0] for l in commands.splitlines()[1:] if l.strip()]
        self.assertGreater(len(names), 80)
        for n in names:
            self.assertIn(n, COMMANDS, f"prompt lists unknown command {n!r}")
            self.assertTrue(COMMANDS[n].web, f"{n} is blocked on the API")

    def test_blocked_commands_are_not_offered(self):
        _, commands, _ = sections()
        names = {l.split()[0] for l in commands.splitlines()[1:] if l.strip()}
        for n in ("ask", "quiz", "worksheet", "export", "history", "plot", "scatter", "help"):
            self.assertNotIn(n, names)

    def test_every_example_command_runs(self):
        _, _, examples = sections()
        ctx = new_ctx()
        cmds = [l[len("Command: "):] for l in examples.splitlines() if l.startswith("Command: ")]
        self.assertGreaterEqual(len(cmds), 12)
        for c in cmds:
            if c == "UNSUPPORTED":
                continue
            r = run_structured(ctx, c)
            self.assertTrue(r["ok"], c)
            self.assertTrue(r["result"], c)

    def test_every_registered_api_command_is_either_listed_or_deliberately_left_out(self):
        _, commands, _ = sections()
        listed = {l.split()[0] for l in commands.splitlines()[1:] if l.strip()}
        left_out = {"ask", "quiz", "worksheet", "export", "history", "clear", "reset", "help", "set", "vars", "def", "plot", "scatter",
                    "unset", "get", "fns", "fn", "delfn", "table", "steps", "settings", "version", "gd", "svd", "lu", "qr", "gs", "minfo", "info", "proof"}
        canonical = {c.name for c in COMMANDS.values()}
        missing = sorted(n for n in canonical if n not in listed and n not in left_out and COMMANDS[n].web)
        self.assertEqual(missing, [], f"commands missing from the prompt: {missing}")


if __name__ == "__main__":
    unittest.main()
