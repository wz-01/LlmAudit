from unittest import TestCase
from profiles import system, CONTRACTS, SCOPE
from assessment.scoring.ground_truth import load
from assessment.scoring.compare import compare, key, metrics


class GroundTruth(TestCase):
    def test_empty(self):
        for sid, expected in [("online-boutique",(151,142,60)), ("otel-demo-full",(246,224,135)),
                              ("train-ticket",(521,521,253))]:
            config = system(sid)
            data, ok = load(sid, config["system_version"])
            self.assertTrue(ok)
            scope = {(c, t, None) for c,v in CONTRACTS.items() if v["dimension"] in SCOPE["five-v1"]
                     for t in config["targets"]}
            records, extra = compare(data, [], scope, {})
            m = metrics(records, extra)["labeled-only"]
            self.assertEqual((len(records), m["scored"], m["fn"]), expected)
            self.assertEqual((m["coverage_of_gt"], m["false_compliant"]), (0,0))
            self.assertFalse(load(sid, "drift")[1])

    def test_priority(self):
        g = dict(contract_id="A", target="frontend", expected_state="NOT_APPLICABLE",
                 gt_review_status="pending_review")
        self.assertEqual(compare([g], [], {}, {}, False)[0][0]["score_status"], "VERSION_MISMATCH")
        self.assertEqual(compare([g], [], {}, {})[0][0]["score_status"], "PENDING_REVIEW")
        g.update(gt_review_status="confirmed")
        p = dict(contract_id="A", target="frontend", judgement_status="JUDGED", predicted_state="VIOLATED")
        rows, extras = compare([g], [p], {key(g)}, {})
        self.assertTrue(rows[0]["na_claim"])
        self.assertIsNone(rows[0]["covered"])
        self.assertFalse(extras)
        with self.assertRaises(ValueError):
            compare([g,g], [], {}, {})
        with self.assertRaises(ValueError):
            compare([g], [p,p], {key(g)}, {})
        with self.assertRaises(ValueError):
            compare([g], [p], {key(g)}, {"system_id":"other"})
        with self.assertRaises(ValueError):
            compare([g], [dict(p,predicted_state="invalid")], {key(g)}, {})

    def test_profiles_and_counts(self):
        from collections import Counter
        self.assertEqual(len(CONTRACTS),41)
        self.assertEqual(sum(c["dimension"] in SCOPE["five-v1"] for c in CONTRACTS.values()),30)
        counts = Counter()
        for sid in ("online-boutique","otel-demo-full","train-ticket"):
            data, _ = load(sid,system(sid)["system_version"])
            counts.update(g["expected_state"] for g in data)
        self.assertEqual(counts,dict(VIOLATED=452,COMPLIANT=441,NOT_APPLICABLE=25))
