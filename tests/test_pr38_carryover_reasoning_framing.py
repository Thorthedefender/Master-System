import io
import unittest
from email.message import Message
from services.fabric.msc_reasoning_request import read_cycle_body,validate_inputs

class ReasoningFramingTests(unittest.TestCase):
    def read(self,raw,encoding=None):
        headers=Message()
        headers["Content-Length"]=str(len(raw))
        headers["Content-Type"]="application/json"
        if encoding is not None:headers["Content-Encoding"]=encoding
        stream=io.BytesIO(raw)
        return headers,stream
    def test_encoded_input_held_before_body(self):
        headers,stream=self.read(b'{"goal":"fixture"}',"identity")
        with self.assertRaises(ValueError):read_cycle_body(headers,stream)
        self.assertEqual(stream.tell(),0)
    def test_wire_numeric_overflow_held_before_preflight(self):
        for raw in (b'{"goal":"fixture","observations":{"a":1e999}}',
                    b'{"goal":"fixture","observations":{"a":-1e999}}'):
            headers,stream=self.read(raw)
            with self.assertRaises(ValueError):read_cycle_body(headers,stream)
    def test_normal_wire_and_input_limits_preserved(self):
        headers,stream=self.read(b'{"goal":"fixture","observations":{"a":1.5}}')
        result=read_cycle_body(headers,stream)
        inputs,size=validate_inputs(result["goal"],result["observations"],[])
        self.assertEqual(inputs["observations"],{"a":1.5})
        self.assertGreater(size,0)
