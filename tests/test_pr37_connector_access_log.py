import io
import unittest
from contextlib import redirect_stdout
from services.connector.msc_secure_connector import H

class ConnectorAccessLogTests(unittest.TestCase):
    def test_bootstrap_query_omitted(self):
        h=object.__new__(H)
        h.command="GET"
        h.path="/api/connector/session/bootstrap?code=secret-test-code&next=/msc"
        out=io.StringIO()
        with redirect_stdout(out):
            h.log_request(302)
        self.assertIn("/api/connector/session/bootstrap",out.getvalue())
        self.assertNotIn("secret-test-code",out.getvalue())
        self.assertNotIn("next=",out.getvalue())
