import unittest
from itertools import combinations
from unittest.mock import patch
from services.fabric.msc_planning_profile import workload,profile_case,SIZES,SHAPES
from services.fabric import msc_plan_alternatives as alternatives
from services.fabric.msc_plan_graph import validate,MAX_EDGES
from services.fabric.msc_planning_replay import evaluate

class ProfileTests(unittest.TestCase):
    def test_all_workloads_respect_graph_caps(self):
        for n in SIZES:
            for shape in SHAPES:
                g,o,c,s,f,edges=workload(n,shape)
                graph=validate(g,o,c,s)
                self.assertEqual(len(graph["steps"]),n)
                self.assertEqual(sum(len(row["depends_on"]) for row in graph["steps"]),edges)
                self.assertLessEqual(edges,MAX_EDGES)
    def test_optimized_candidates_equal_bounded_enumeration_reference(self):
        # PR37-104 superseded the old first-N-singleton policy: exhaustive
        # combinations for at most ten optional steps, otherwise a bounded
        # singleton scan. The independent set-based reference uses the
        # original dependency walk and the reviewed deterministic ranking.
        from services.fabric.msc_goal_normalization import digest
        for n in SIZES:
            for shape in SHAPES:
                g,o,c,s,f,_=workload(n,shape)
                graph=validate(g,o,c,s);order=graph["order"];steps={r["id"]:r for r in graph["steps"]}
                mandatory=tuple(graph["required_closure"])
                optional=[key for key in order if key not in mandatory]
                candidates={mandatory}
                if len(optional)<=alternatives.MAX_OPTIONAL_ENUM:
                    subsets=(group for count in range(1,len(optional)+1) for group in combinations(optional,count))
                    expected_explored=2**len(optional)
                else:
                    subsets=((key,) for key in optional)
                    expected_explored=1+len(optional)
                for subset in subsets:
                    candidates.add(alternatives.closure([*mandatory,*subset],steps,order))
                full=tuple(order);candidates.add(full)
                ordered=sorted(candidates,key=lambda ids:(len(ids),ids))
                if len(ordered)>alternatives.MAX_VARIANTS:
                    kept=ordered[:alternatives.MAX_VARIANTS-1]
                    ordered=([*kept,full] if full not in kept else ordered[:alternatives.MAX_VARIANTS])
                result=alternatives.generate(g,o,c,s,f)
                expected={digest([graph["graph_sha256"],list(ids)]) for ids in ordered}
                actual={row["alternative_id"] for row in result["alternatives"]+result["excluded"]}
                self.assertEqual(actual,expected)
                self.assertEqual(result["candidate_count"],len(ordered))
                self.assertEqual(result["enumerated_selections"],expected_explored)
                self.assertEqual(result["variants_truncated"],len(candidates)>alternatives.MAX_VARIANTS)
                self.assertEqual(result["enumeration_complete"],len(optional)<=alternatives.MAX_OPTIONAL_ENUM)
                self.assertFalse(result["execution_allowed"])
    def test_fanout_precomputes_closure_and_retains_candidate_budget(self):
        g,o,c,s,f,_=workload(32,"fanout")
        with patch.object(alternatives,"closure",wraps=alternatives.closure) as fn:
            r=alternatives.generate(g,o,c,s,f)
            self.assertLessEqual(fn.call_count,2)
            self.assertEqual(r["enumerated_selections"],32)
            self.assertEqual(r["candidate_count"],alternatives.MAX_VARIANTS)
            self.assertFalse(r["enumeration_complete"])
            self.assertTrue(r["variants_truncated"])
    def test_capability_lookup_once_per_step(self):
        g,o,c,s,f,_=workload(32,"fanout")
        with patch.object(alternatives,"capability_reason",wraps=alternatives.capability_reason) as fn:
            alternatives.generate(g,o,c,s,f)
            self.assertEqual(fn.call_count,32)
    def test_profile_reports_actual_nonnegative_elapsed(self):
        r=profile_case(4,"chain",2)
        self.assertTrue(r["output_stable"])
        for stage in r["stages_ns"].values():
            self.assertGreaterEqual(stage["min"],0)
            self.assertLessEqual(stage["min"],stage["median"])
            self.assertLessEqual(stage["median"],stage["max"])
    def test_invalid_workload_and_repeats_denied(self):
        for n in (0,33,True):
            with self.assertRaises(ValueError):workload(n,"chain")
        for count in (0,11,True):
            with self.assertRaises(ValueError):profile_case(4,"chain",count)
    def test_replay_cooperative_checkpoint(self):
        g,o,c,s,f,_=workload(4,"chain")
        with patch("services.fabric.msc_planning_replay.checkpoint") as check:
            evaluate(g,o,c,s,f)
            self.assertGreaterEqual(check.call_count,6)
