"""Every reason the figure solver claims to know has a real scenario that produces it in an actual answer (with the angle solver pinned, so
the theorem prover can't answer first with a shorter proof that names a different theorem)."""
import unittest

from helpers import new_ctx, run
from lmath import figure_reasons as R
from reason_scenarios import S


class ReasonScenarios(unittest.TestCase):
    def test_the_claims_match_the_scenarios(self):
        self.assertEqual(set(S), set(R.ALL) - R.NOT_USED, "every reason in the teacher's list needs a scenario (except the ones deliberately not used)")
        self.assertTrue(R.FALSE_CONVERSES <= set(R.ALL))
        self.assertEqual(R.IMPLEMENTED | R.FALSE_CONVERSES, set(S))
        self.assertEqual(R.NOT_USED, {"Protractor Postulate"})

    def test_every_reason_shows_up_in_a_real_proof(self):
        failures = []
        for name, (cmd, needle) in S.items():
            line = ("figure " + cmd) if cmd.startswith("sides") else ("figure new ; engine figure ; " + cmd)   # the catalogue is the angle solver's
            out = run(line, new_ctx())
            if needle not in " ".join(out.split()):
                failures.append(f"{name}: {out[:200]!r}")
        self.assertEqual(failures, [])


if __name__ == "__main__":
    unittest.main()
