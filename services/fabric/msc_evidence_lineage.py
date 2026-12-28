"""PR37-065: bounded declared lineage clustering; never independent proof."""
import hashlib
import json
import re

MAX_NODES=64
MAX_PARENTS=24
HEX=re.compile(r"[0-9a-f]{64}")

def _key(kind,value):
    return hashlib.sha256(json.dumps([kind,value],ensure_ascii=True,separators=(",",":")).encode("ascii")).hexdigest()

def _label(value):
    return type(value) is str and 0<len(value)<=300 and bool(value.strip())

def keys(item,lane):
    result=set()
    if _label(item.get("memory_id")):
        result.add(_key(lane,item["memory_id"]))
    # Exact content, not semantic equivalence. Recompute rather than trust digest.
    content=item.get("content")
    if type(content) is str and 0<len(content)<=30000:
        result.add(_key("content",content))
    if lane=="memory" and _label(item.get("source_kind")) and _label(item.get("source_ref")) and item["source_kind"]!="consolidation":
        result.add(_key("source",[item["source_kind"],item["source_ref"]]))
    return result

def _scoped(item):
    return any(item.get(key) is not None for key in ("person_ref","session_ref"))


def native_lineage(con,record):
    """Read only unscoped native ancestors, no ancestor content or IDs in receipt."""
    if type(record) is not dict:
        raise ValueError("lineage_record_invalid")
    if _scoped(record):
        return {"schema":"MSC-NATIVE-LINEAGE-1.0","keys":[],"gaps":["root_scope_excluded"],"declared_only":True}
    seen=set()
    active=set()
    tokens=set()
    gaps=set()
    def visit(item):
        mid=item.get("memory_id")
        if not _label(mid):
            gaps.add("missing_memory_id")
            return
        if mid in active:
            gaps.add("lineage_cycle")
            return
        if mid in seen:
            return
        if len(seen)>=MAX_NODES:
            gaps.add("lineage_node_budget")
            return
        seen.add(mid)
        active.add(mid)
        tokens.update(keys(item,"memory"))
        if item.get("source_kind")=="consolidation":
            rows=con.execute("SELECT source_ids_json FROM consolidation_runs WHERE result_memory_id=? LIMIT 2",(mid,)).fetchall()
            if len(rows)!=1:
                gaps.add("missing_or_ambiguous_consolidation")
            else:
                try:
                    raw=rows[0][0]
                    parents=json.loads(raw) if type(raw) is str and len(raw)<=8192 else None
                    if type(parents) is not list or not 2<=len(parents)<=MAX_PARENTS or not all(_label(p) for p in parents) or len(set(parents))!=len(parents):
                        raise ValueError("bad parents")
                except (ValueError,TypeError,RecursionError):
                    gaps.add("malformed_consolidation")
                else:
                    for parent in parents:
                        row=con.execute("SELECT memory_id,source_kind,source_ref,content FROM memories WHERE memory_id=? AND person_ref IS NULL AND session_ref IS NULL AND status='active'",(parent,)).fetchone()
                        if row is None:
                            gaps.add("ancestor_unavailable")
                        else:
                            visit(dict(row))
        elif not (_label(item.get("source_kind")) and _label(item.get("source_ref"))):
            gaps.add("source_unattributed")
        active.remove(mid)
    visit(record)
    return {"schema":"MSC-NATIVE-LINEAGE-1.0","keys":sorted(tokens),"gaps":sorted(gaps),"declared_only":True}

def group_evidence(memory,reasoning):
    if type(memory) is not dict or type(reasoning) is not dict:
        raise ValueError("lineage_record_invalid")
    entries=[]
    for lane,items in (("memory",memory.get("items",[])),("association",reasoning.get("associations",[]))):
        if type(items) is not list or len(items)>10:
            raise ValueError("lineage_record_budget")
        for i,item in enumerate(items):
            if type(item) is not dict:
                raise ValueError("lineage_record_invalid")
            if _scoped(item):
                entries.append((lane,i,set(),{"root_scope_excluded"}))
                continue
            tokens=keys(item,lane)
            gaps={"association_origin_unverified"} if lane=="association" else {"native_lineage_unavailable"}
            lineage=item.get("native_lineage")
            if lane=="memory" and type(lineage) is dict and lineage.get("schema")=="MSC-NATIVE-LINEAGE-1.0" and lineage.get("declared_only") is True:
                values=lineage.get("keys")
                reasons=lineage.get("gaps")
                if (type(values) is list and 1<=len(values)<=MAX_NODES*3
                        and all(type(v) is str and HEX.fullmatch(v) for v in values)
                        and len(set(values))==len(values) and tokens and tokens.issubset(values)
                        and type(reasons) is list and len(reasons)<=16 and all(_label(v) for v in reasons)
                        and len(set(reasons))==len(reasons)):
                    tokens.update(values)
                    gaps=set(reasons)
            entries.append((lane,i,tokens,gaps))
    groups=[]
    for lane,i,tokens,gaps in entries:
        matches=[g for g in groups if tokens & g["keys"]]
        merged={"keys":set(tokens),"members":[[lane,i]],"gaps":set(gaps)}
        for g in matches:
            merged["keys"].update(g["keys"])
            merged["members"].extend(g["members"])
            merged["gaps"].update(g["gaps"])
            groups.remove(g)
        groups.append(merged)
    families=[{"members":sorted(g["members"]),"lineage_gaps":sorted(g["gaps"]),"independence_verified":False} for g in groups]
    families.sort(key=lambda g:g["members"])
    return {"schema":"MSC-EVIDENCE-LINEAGE-1.0","record_count":len(entries),"observed_family_count":len(families),
            "families":families,"known_duplicate_records":len(entries)-len(families),
            "independent_authenticated_sources":0,"unlinked_families_may_share_origin":True,
            "corroboration_credit":0,"grants_authority":False}
