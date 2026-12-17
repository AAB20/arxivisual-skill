"""FSRS scheduler (Python and the reader's JavaScript copy) and the learning report."""
import datetime as dt
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import SV_SCRIPTS, CourseFixture, load, run_sv
from svlib import fsrs

DAY0 = 20000.0


def run_sequence(ratings, gaps):
    """Apply ratings with the given day gaps; return the list of card dicts after each review."""
    card, now, out = fsrs.Card(), DAY0, []
    for g, gap in zip(ratings, gaps):
        now += gap
        card = fsrs.review(card, g, now)
        out.append(card.to_dict())
    return out


class FsrsTests(unittest.TestCase):
    def test_initial_stability_matches_fsrs45_defaults(self):
        for g, s in {1: 0.4872, 2: 1.4003, 3: 3.7145, 4: 13.8206}.items():
            self.assertAlmostEqual(fsrs.review(fsrs.Card(), g, DAY0).stability, s, places=4)

    def test_retrievability_is_90_percent_at_the_interval(self):
        # By construction the scheduled interval targets 90 % recall (before rounding to whole days).
        s = 10.0
        ivl = s / fsrs.FACTOR * (fsrs.REQUEST_RETENTION ** (1 / fsrs.DECAY) - 1)
        self.assertAlmostEqual(fsrs.retrievability(ivl, s), 0.9, places=6)
        self.assertEqual(fsrs.retrievability(0, s), 1.0)

    def test_states_and_lapses(self):
        c = run_sequence([3, 3, 1, 3], [0, 4, 10, 0.01])
        self.assertEqual([x["state"] for x in c], ["review", "review", "relearning", "review"])
        self.assertEqual(c[2]["lapses"], 1)
        self.assertLess(c[2]["stability"], c[1]["stability"])       # forgetting lowers stability
        self.assertGreater(c[1]["stability"], c[0]["stability"])    # a successful review raises it

    def test_new_card_again_is_learning_and_due_in_minutes(self):
        c = fsrs.review(fsrs.Card(), 1, DAY0)
        self.assertEqual(c.state, "learning")
        self.assertAlmostEqual((c.due - DAY0) * 1440, 1, places=6)

    def test_interval_bounds(self):
        self.assertEqual(fsrs.interval_days(0.01), 1)
        self.assertEqual(fsrs.interval_days(100000), fsrs.MAX_INTERVAL)

    def test_rating_validated(self):
        with self.assertRaises(ValueError):
            fsrs.review(fsrs.Card(), 5, DAY0)

    def test_buckets(self):
        self.assertEqual(fsrs.bucket(None, DAY0), "new")
        c = fsrs.review(fsrs.Card(), 3, DAY0).to_dict()
        self.assertEqual(fsrs.bucket(c, DAY0), "review")
        self.assertEqual(fsrs.bucket(c, DAY0 + 30), "due")
        c["stability"] = 40
        self.assertEqual(fsrs.bucket(c, DAY0), "mastered")
        c["lapses"] = 2
        self.assertEqual(fsrs.bucket(c, DAY0 + 999), "difficult")

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_javascript_copy_matches_python(self):
        seqs = [([3, 3, 3, 3], [0, 3, 8, 20]), ([1, 1, 3, 4, 2], [0, 0.001, 0.01, 2, 9]),
                ([4, 1, 3, 3, 1, 4], [0, 15, 0.01, 1, 30, 0.02]), ([2, 2, 2], [0, 1, 1])]
        js = (SV_SCRIPTS / "assets" / "fsrs.js").as_posix()
        script = (f"const F=require({json.dumps(js)});const seqs={json.dumps(seqs)};const out=[];"
                  f"for(const [r,g] of seqs){{let c=F.newCard(),now={DAY0},o=[];"
                  "for(let i=0;i<r.length;i++){now+=g[i];c=F.review(c,r[i],now);o.push(c);}out.push(o);}"
                  "console.log(JSON.stringify(out));")
        res = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        js_out = json.loads(res.stdout)
        for (ratings, gaps), got in zip(seqs, js_out):
            want = run_sequence(ratings, gaps)
            for a, b in zip(want, got):
                self.assertEqual(a["state"], b["state"])
                self.assertEqual(a["lapses"], b["lapses"])
                self.assertAlmostEqual(a["stability"], b["stability"], places=9)
                self.assertAlmostEqual(a["difficulty"], b["difficulty"], places=9)
                self.assertAlmostEqual(a["due"], b["due"], places=9)


class AnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.course = CourseFixture.fresh()
        self.tmp = Path(tempfile.mkdtemp())

    def progress(self, attempts, cards=None):
        p = self.tmp / "progress.json"
        p.write_text(json.dumps({"schema_version": "1.0", "course_id": "cs201", "attempts": attempts,
                                 "cards": cards or {}, "reviews": [], "exams": [], "settings": {}}), encoding="utf-8")
        return p

    @staticmethod
    def att(qid, topic, ok, i=0):
        return {"qid": qid, "topic_id": topic, "correct": ok, "score": 1 if ok else 0, "mode": "practice",
                "self_graded": False, "at": f"2026-12-17T10:{i:02d}:00Z"}

    def test_weak_topic_needs_enough_attempts(self):
        p = self.progress([self.att("QB2", "T1.2", False, i) for i in range(2)])
        _, rep = run_sv("analytics", self.course, "--progress", p)
        self.assertEqual(rep["weak_topics"], [])                 # 2 attempts: not enough to call it weak
        report = load(self.course, "analytics/learning-report.json")
        t = {x["topic_id"]: x for x in report["topics"]}
        self.assertEqual(t["T1.2"]["status"], "insufficient_data")

    def test_weak_and_strong(self):
        at = [self.att("QB2", "T1.2", i == 0, i) for i in range(4)] + [self.att("QB8", "T2", True, 10 + i) for i in range(3)]
        _, rep = run_sv("analytics", self.course, "--progress", self.progress(at))
        self.assertEqual(rep["weak_topics"], ["T1.2"])
        t = {x["topic_id"]: x for x in load(self.course, "analytics/learning-report.json")["topics"]}
        self.assertEqual(t["T2"]["status"], "strong")
        self.assertEqual(t["T1.3"]["status"], "not_practised")
        md = (self.course / "analytics/weakness-report.md").read_text(encoding="utf-8")
        self.assertIn("do not measure full mastery", md)

    def test_bad_progress_file_rejected(self):
        p = self.tmp / "bad.json"
        p.write_text('{"attempts": "lots"}', encoding="utf-8")
        code, _ = run_sv("analytics", self.course, "--progress", p, check=False)
        self.assertNotEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
