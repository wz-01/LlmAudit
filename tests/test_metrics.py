from unittest import TestCase
from assessment.scoring.compare import compare, key, metrics
from tests.reference_metrics import evaluate

V, C = "VIOLATED", "COMPLIANT"


class Metrics(TestCase):
    def test_reference(self):
        gt = [dict(contract_id="A", target=str(i), expected_state=s, gt_review_status="confirmed")
              for i,s in enumerate([V,V,V,V,C,C])]
        pred = [dict(contract_id="A", target=str(i), predicted_state=s, judgement_status="JUDGED")
                for i,s in enumerate([V,V,C,"INCONCLUSIVE",V,C,V])]
        for n in (6,7):
            result = metrics(*compare(gt, pred[:n], set(map(key,pred)), {}))
            ref = evaluate({"compliance_findings":[dict(p,state=p["predicted_state"]) for p in pred[:n]]}, gt)
            for k in ("tp","fp","fn","precision","recall","f1","false_compliant","coverage_of_gt"):
                self.assertEqual(result["sesora-compatible"][k], ref[k])
            m = result["labeled-only"]
            self.assertEqual((m["fp"],m["f1"],m["coverage_of_gt"]), (1,0.5714,0.8333))

    def test_cases(self):
        gt = [dict(contract_id="A", target="x", case_id=i, expected_state=V, gt_review_status="confirmed")
              for i in (1,2)]
        p = dict(contract_id="A", target="x", case_id=1, judgement_status="ERROR", predicted_state=None)
        rows, _ = compare(gt,[p],set(map(key,gt)),{})
        self.assertEqual([r["judgement_status"] for r in rows], ["ERROR","NOT_EVALUATED"])
        self.assertEqual(metrics(rows,[])["labeled-only"]["fn"], 2)

    def test_undecided_and_zero_denominators(self):
        gt = [dict(contract_id="x",target="t",expected_state=C,gt_review_status="confirmed")]
        pred = [dict(contract_id="x",target="t",predicted_state="NOT_APPLICABLE",judgement_status="JUDGED")]
        m = metrics(*compare(gt,pred,{key(gt[0])},{}))["labeled-only"]
        self.assertEqual((m["tn"],m["undecided"],m["scored"]),(0,1,1))
        self.assertTrue(m["no_positives"])
        self.assertIn("recall",m["undefined"])

    def test_maturity_first_gate(self):
        # 迁自 RepoAudit tests/maturity/test_pipeline.py，保留首级门槛回归用例。
        from assessment.pipeline.levels import score
        for verdict, status in (("unknown", "insufficient_evidence"),
                                ("conflict", "needs_review"), ("fail", "below_minimum")):
            result = score(["first"], {"first":["id"]}, [dict(criterion_id="id", verdict=verdict)])
            self.assertEqual(result,(None,status))

    def test_micro_average(self):
        from assessment.scoring.ground_truth import benchmark_size
        self.assertEqual(benchmark_size("five-v1"),887)
        self.assertEqual(benchmark_size("all-v1"),893)
        all_records = []
        for sid, states in (("a",[V]),("b",[V,C,C])):
            gt = [dict(contract_id="A",target=str(i),expected_state=V,gt_review_status="confirmed")
                  for i in range(len(states))]
            pred = [dict(contract_id="A",target=str(i),system_id=sid,predicted_state=s,judgement_status="JUDGED")
                    for i,s in enumerate(states)]
            records, _ = compare(gt,pred,set(map(key,gt)),{"system_id":sid})
            all_records.extend(records)
        self.assertEqual(metrics(all_records,[])["labeled-only"]["recall"],0.5)
