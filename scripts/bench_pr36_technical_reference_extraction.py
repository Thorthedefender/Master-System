"""Labeled synthetic structured reference benchmark; no production input."""
import hashlib
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from services.identity.msc_identity_store import HumanIdentityStore
from services.identity.msc_technical_relationships import authorize_technical, structured_reference, graph_page

def run():
    token="technical-reference-fixture-"+"x"*32
    endpoints=[{"endpoint_id":i,"kind":k} for i,k in [
        ("doc-a","document"),("doc-b","document"),("project-a","project"),
        ("file-a","file"),("file-b","file"),("artifact-a","artifact"),
        ("service-a","service"),("service-b","service"),("package-a","package"),("package-b","package")]]
    # Labels are fixed independent expectations, not produced by the classifier.
    cases=[
        ("citation","document_citation","doc-a","doc-b","references",True),
        ("member","project_member","project-a","file-a","contains",True),
        ("build","build_input","artifact-a","file-a","derived_from",True),
        ("file","file_dependency","file-a","file-b","depends_on",True),
        ("service","service_dependency","service-a","service-b","depends_on",True),
        ("package","package_dependency","package-a","package-b","depends_on",True),
        ("attach","evidence_attachment","doc-a","artifact-a","attached_to",True),
        ("bad-type","service_dependency","doc-a","doc-b","depends_on",False),
        ("unknown","unknown_kind","doc-a","doc-b","references",False),
        ("missing","document_citation","doc-a","absent","references",False),
        ("ungranted","document_citation","doc-b","doc-a","references",False),
    ]
    def key(occ):
        return {"source_id":"synthetic-manifest","occurrence_id":occ,"source_revision":"v1"}
    grant={"token_sha256":hashlib.sha256(token.encode()).hexdigest(),"project":"synthetic-project",
        "principal":"synthetic-principal","actions":["declare","view_graph"],"endpoints":endpoints,
        "declarations":[{**key(o),"predicate":p,"from_id":a,"to_id":b,"permission_ref":"fixture"}
                        for o,k,a,b,p,label in cases if label]}
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"MSC_TECHNICAL_RELATIONSHIP_GRANTS":json.dumps([grant])}):
        store=HumanIdentityStore(Path(tmp)/"synthetic.sqlite3")
        scope=authorize_technical("Bearer "+token,"synthetic-project")
        tp=fp=tn=fn=0
        for o,k,a,b,p,expected in cases:
            try:
                receipt=structured_reference(store,scope,{**key(o),"schema":"MSC-TECHNICAL-REFERENCE-1.0",
                    "kind":k,"from_id":a,"to_id":b,"confirm":True})
                actual=receipt["status"]=="active"
            except (PermissionError,ValueError):
                actual=False
            if actual and expected: tp+=1
            elif actual: fp+=1
            elif expected: fn+=1
            else: tn+=1
        edges=graph_page(store,scope,limit=100)["items"]
        actual_pairs={(e["predicate"],e["from_id"],e["to_id"]) for e in edges}
        expected_pairs={(p,a,b) for _,_,a,b,p,label in cases if label}
        correct=len(actual_pairs & expected_pairs)
        return {"synthetic":True,"case_count":len(cases),"tp":tp,"fp":fp,"tn":tn,"fn":fn,
            "precision":correct/len(actual_pairs) if actual_pairs else None,
            "recall":correct/len(expected_pairs),"actual_edge_count":len(actual_pairs),
            "expected_edge_count":len(expected_pairs),"exact_pairs_match":actual_pairs==expected_pairs,
            "production_accuracy":None}

if __name__=="__main__":
    print(json.dumps(run(),indent=2))
