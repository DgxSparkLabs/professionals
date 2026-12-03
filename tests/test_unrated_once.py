"""The list of unrated replies reads each professional's history once, not once per reply (seconds with thousands of rows)."""
import unittest

from helpers import ProTestCase, load_pros


class UnratedOnce(ProTestCase):
    def test_one_read_per_professional(self):
        m = load_pros(self.home)
        self.addCleanup(m.__dict__.clear)
        reads = []

        def verdicts(name):
            reads.append(name)
            return [{"task": "t-1"}] if name == "alpha" else []
        m.verdicts = verdicts
        m.done_tasks = lambda me: [("alpha", "t-%d" % i) for i in range(5)] + [("beta", "t-9")]
        self.assertEqual(m.unrated("user"), [("alpha", "t-0"), ("alpha", "t-2"), ("alpha", "t-3"), ("alpha", "t-4"), ("beta", "t-9")])
        self.assertEqual(sorted(reads), ["alpha", "beta"])


if __name__ == "__main__":
    unittest.main()
