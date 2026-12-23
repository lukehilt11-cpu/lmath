"""`settings`: turn command libraries off and on, hide them from help, remember the choice."""
import tempfile
import unittest

import helpers  # noqa: F401
from helpers import new_ctx, run
from lmath.registry import LIBRARIES, catalog, library_commands
from lmath.session import Context


def flat(text):
    """Messages wrap to the window, so compare with the line breaks removed."""
    return " ".join(text.split())


class SettingsTests(unittest.TestCase):
    def test_list_shows_every_library_on_by_default(self):
        out = run("settings")
        for key in LIBRARIES:
            self.assertIn(key, out)
        self.assertNotIn("OFF  ", out.replace("OFF (", ""))

    def test_turning_calculus_off_hides_and_blocks_it_then_on_restores_it(self):
        ctx = new_ctx()
        self.assertIn("3x² + 2", run("deriv x^3+2x", ctx))
        self.assertIn("Calculus: OFF", run("settings calculus", ctx))
        blocked = run("deriv x^3+2x", ctx)
        self.assertIn("turned off", flat(blocked))
        self.assertIn("settings calculus", flat(blocked))
        help_out = run("help", ctx)
        self.assertNotIn("Calculus", help_out)
        self.assertNotIn("deriv", help_out)
        self.assertIn("Hidden (turned off): calculus", help_out)
        self.assertIn("Algebra", help_out)
        self.assertIn("Calculus: ON", run("settings calculus", ctx))                 # same command toggles it back
        self.assertIn("3x² + 2", run("deriv x^3+2x", ctx))
        self.assertIn("Calculus", run("help", ctx))

    def test_explicit_on_off_and_several_at_once(self):
        ctx = new_ctx()
        out = run("settings linalg stats off", ctx)
        self.assertIn("Linear Algebra: OFF", out)
        self.assertIn("Statistics: OFF", out)
        run("settings linalg off", ctx)                                               # already off: stays off
        self.assertIn("turned off", flat(run("det [[1,2],[3,4]]", ctx)))
        run("settings linalg stats on", ctx)
        self.assertIn("= -2", run("det [[1,2],[3,4]]", ctx))

    def test_all_off_keeps_basics_and_settings(self):
        ctx = new_ctx()
        run("settings all off", ctx)
        self.assertIn("19/12", run("3/4+5/6", ctx))
        self.assertIn("Libraries", run("settings", ctx))
        self.assertIn("help", run("help", ctx))
        self.assertIn("turned off", flat(run("solve x^2=4", ctx)))
        self.assertIn("turned off", flat(run("2x+3=11", ctx)))                              # typing an equation is solving too
        self.assertIn("turned off", flat(run("x>3", ctx)))
        run("settings all on", ctx)
        self.assertIn("x = 4", run("2x+3=11", ctx))

    def test_off_commands_are_not_suggested_for_typos(self):
        ctx = new_ctx()
        run("settings algebra off", ctx)
        self.assertNotIn("Did you mean", run("solv x+1=2", ctx))
        self.assertNotIn("Did you mean: solve", run("solvee", ctx))

    def test_unknown_library_and_aliases(self):
        ctx = new_ctx()
        self.assertIn("no library called", run("settings banana", ctx))
        self.assertIn("Statistics: OFF", run("settings statistics off", ctx))
        self.assertIn("Linear Algebra: OFF", run("settings matrices", ctx))

    def test_choice_is_saved_and_reloaded(self):
        with tempfile.TemporaryDirectory() as d:
            c1 = Context(data_dir=d)
            run("settings trig geometry off", c1)
            c2 = Context(data_dir=d)
            self.assertEqual(c2.settings["off"], ["geometry", "trig"])
            self.assertIn("turned off", flat(run("trig 30", c2)))
            run("settings all on", c2)
            self.assertEqual(Context(data_dir=d).settings["off"], [])

    def test_steps_can_be_set_through_settings(self):
        ctx = new_ctx()
        run("settings steps off", ctx)
        self.assertFalse(ctx.settings["steps"])
        self.assertIn("ON", run("settings steps", ctx))

    def test_website_and_api_catalogs_still_list_everything(self):
        names = [c["name"] for g in catalog() for c in g["commands"]]
        self.assertIn("deriv", names)
        self.assertGreater(len(library_commands("calculus")), 5)


if __name__ == "__main__":
    unittest.main()
