import unittest
from services.fabric.msc_reasoning_model_registry import select,bind,NATIVE,REQUIRED
from services.fabric.msc_context_manifest import ContextHold

class ModelRegistryDenials(unittest.TestCase):
    def test_invalid_or_duplicate_required_capability_held(self):
        for required in (REQUIRED+(REQUIRED[0],),REQUIRED+([],)):
            with self.assertRaises(ContextHold):
                select(configured=NATIVE,engine_available=True,required=required)

    def test_invalid_selection_metadata_not_bound(self):
        r=select(configured=NATIVE,engine_available=True)
        for changed in ({**r,"grants_authority":True},{**r,"external_dispatch_allowed":True},
                        {**r,"adapter_available_at_selection":False}):
            with self.assertRaisesRegex(ValueError,"reasoning_model_selection_mismatch"):
                bind(changed,goal="review",observations={},constraints=[],run_id="r")

    def test_invalid_request_reference_held(self):
        r=select(configured=NATIVE,engine_available=True)
        with self.assertRaisesRegex(ValueError,"reasoning_model_selection_mismatch"):
            bind(r,goal="review",observations={},constraints=[],run_id="")
