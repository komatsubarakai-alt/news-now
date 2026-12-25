"""Private full-body peer comparisons, reusable across interrupted production runs."""
import copy
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import classifier_v4 as c
from source_first import time_of
from tracking_v1 import atomic_save
from connected_cases import grams_for_case

_POLICY = hashlib.sha256((c.PAIR_PROMPT + "\npeer-v1-proof-gate").encode()).hexdigest()
_ELIGIBLE = {"ready", "classified", "review", "accepted"}

def _digest(obj):
    return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def _candidate(a,b):
    # URL identity is only a retrieval hint. All matched pairs still need
    # independently validated body evidence, never heading-only merging.
    if a.get("source_url") and a.get("source_url") == b.get("source_url"): return True
    if set(a.get("source_refs", ())) & set(b.get("source_refs", ())): return True
    # Original verified isolation heuristics (XML excluded from generic title match).
    if a.get("body_kind") == b.get("body_kind") == "official_xml": return False
    try:
        if any(c.compare_candidates([a,b])): return True
    except (KeyError, ValueError, TypeError): pass
    # Broader cross-format / changed-heading lexical retrieval, with no top-N cutoff.
    da,db=time_of(a.get("date")),time_of(b.get("date"))
    if not da or not db or abs((da-db).total_seconds()) > 7*86400: return False
    x,y=grams_for_case(a.get("rss_title","")),grams_for_case(b.get("rss_title",""))
    return len(x&y)>=4 and len(x&y)/len(x|y)>=.10

def _keytime(date):
    return time_of(date) or datetime.max.replace(tzinfo=timezone.utc)

class PendingPeers:
    def __init__(self,state,db,body,compare_fn,ask_fn,*,persist=lambda:None):
        self.state=Path(state);self.db=db;self.body=body;self.compare_fn=compare_fn
        self.ask_fn=ask_fn;self.persist=persist;self.bodies={}
        self.cache_dir=self.state/"peer_comparisons"

    def order_key(self,item):
        # Supports both (key,row) from sorted(db.items()) and standalone rows.
        key,row=item if isinstance(item,tuple) else ("",item)
        return (_keytime(row.get("row",{}).get("date")),row.get("first_seen_at",""),key)

    def _rows(self):
        result={}
        for row in self.db.values():
            k=row.get("body_key")
            if k and row.get("state") in _ELIGIBLE and row.get("answer",{}).get("route")!="out_of_scope":
                result.setdefault(k,[]).append(row)
        return result

    def _q(self,k):
        if k not in self.bodies:
            x=self.body(self.state,k)
            if x is None:raise ValueError("peer_verified_body_missing")
            self.bodies[k]=dict(x,id="peer_"+k)
        return self.bodies[k]

    def _compare(self,k,l):
        left,right=sorted((k,l))
        a,b=self._q(left),self._q(right)
        # Both complete inputs and exact proof contract are part of the identity.
        identity=_digest([_POLICY,left,right,a,b])
        path=self.cache_dir/(identity+".json")
        pr={q["id"]:c.proof_candidates(q) for q in (a,b)}
        if path.exists():
            record=json.loads(path.read_text())
            v=record.get("verdict")
            if record.get("pair")!=[left,right] or record.get("input_digest")!=identity or not c.accept_pair(v,a,b,pr):
                raise ValueError("peer_comparison_cache_integrity")
            return v
        # Existing compare_full(q,old,ask_fn) passes old as evidence_a.
        # Budget and response journal remain in the shared caller; failure is
        # not cached and never treated as a negative comparison.
        v=self.compare_fn(b,a,self.ask_fn)
        if not c.accept_pair(v,a,b,pr):
            raise ValueError("peer_comparison_evidence_invalid")
        path.parent.mkdir(parents=True,exist_ok=True)
        atomic_save(path,{"pair":[left,right],"input_digest":identity,"verdict":v})
        self.persist()
        return v

    def repair_audited_negatives(self):
        # Only the nine independently reviewed malformed responses from the
        # first paid independent run. The original raw journal is immutable.
        run="51789225123-1"
        directory=self.state/"ai_audit"/run
        marker=self.state/"pair_audit_repairs"/(run+".json")
        if marker.exists() or not directory.exists():return {"pairs":0,"requeued":0}
        targets=(2,4,7,9,11,13,15,17,20)
        corrected=set();affected=set();replayed=[]
        for n in targets:
            matches=list(directory.glob(f"{n:04d}-*.json"))
            if len(matches)!=1:continue
            r=json.loads(matches[0].read_text())
            if r.get("run_id")!="51789225123" or r.get("attempt")!="1" or r.get("sequence")!=n or r.get("stage")!="comparison":continue
            req=r["request"]
            if req.get("instructions")!=c.PAIR_PROMPT:continue
            inp=json.loads(req["input"])
            if len(inp)!=2 or any(not x.get("id","").startswith("peer_") for x in inp):continue
            left,right=[x["id"][5:] for x in inp]
            if left>=right:continue
            try:a,b=self._q(left),self._q(right)
            except ValueError:continue
            pr={q["id"]:c.proof_candidates(q) for q in (a,b)}
            if inp!=[q|{"evidence_candidates":pr[q["id"]]} for q in (a,b)]:continue
            response=r["response"]
            if response.get("status")!="completed":continue
            outputs=[x["text"] for o in response.get("output",[]) for x in o.get("content",[]) if x.get("type")=="output_text"]
            if len(outputs)!=1:continue
            v=json.loads(outputs[0]);fixed=c.normalize_negative_pair(v,a,b,pr)
            if fixed is None or fixed==v:continue
            identity=_digest([_POLICY,left,right,a,b]);path=self.cache_dir/(identity+".json")
            if path.exists():
                old=json.loads(path.read_text())
                if old.get("pair")!=[left,right] or old.get("input_digest")!=identity or not c.accept_pair(old.get("verdict"),a,b,pr):continue
                if old["verdict"]["same_event"]!="no":continue
            else:
                path.parent.mkdir(parents=True,exist_ok=True)
                atomic_save(path,{"pair":[left,right],"input_digest":identity,"verdict":fixed,"audit_repair":{"run":run,"sequence":n}})
            corrected.add(identity);affected.update((left,right));replayed.append(n)
        # Both saved classification and its original raw reply remain intact.
        # Only retry the downstream decision that failed validation, not the AI
        # classification again. Unrelated holds and terminal rows are untouched.
        requeued=set()
        from review_retry import PROTECTED
        for k,group in self._rows().items():
            if k not in affected or any(v.get("editorial_correction") or v.get("previous_event_id") or v.get("state") in ("accepted","excluded") or v.get("reason") in PROTECTED for v in group):continue
            if not group or not all(v.get("state")=="review" and v.get("reason")=="retry_format" and v.get("format_error") in ("pair_format_or_evidence_invalid","peer_comparison_evidence_invalid") and v.get("answer") and v.get("raw_answer") for v in group):continue
            for v in group:
                v.setdefault("pair_audit_repair_history",[]).append({"run":run,"reason":v["reason"],"format_error":v["format_error"]})
                v["state"]="classified";v.pop("format_error",None);v.pop("reason",None)
            requeued.add(k)
        # A partial journal is not treated as complete; never overwrite a valid
        # contradictory cache. All records and queue changes persist together.
        stats={"pairs":len(corrected),"responses":len(replayed),"requeued":len(requeued)}
        if replayed:
            atomic_save(self.state/"queue.json",self.db)
            if len(replayed)==len(targets):
                marker.parent.mkdir(parents=True,exist_ok=True);atomic_save(marker,stats)
            self.persist()
        return stats

    def resolve(self,k,answer,*,resolve_relation=False):
        result={"answer":copy.deepcopy(answer),"reason":"","required_event_id":"","prior_body_keys":[]}
        if answer.get("route")=="out_of_scope" or (answer.get("route")=="unresolved" and not resolve_relation):return result
        q=self._q(k);rows=self._rows()
        possible=[]
        for other,rr in rows.items():
            if other==k:continue
            v=self._q(other)
            if _candidate(q,v):possible.append((other,v))
        possible.sort(key=lambda p:(_keytime(p[1].get("date")),p[0]))
        prior=[];held=[];events=set();relations=set()
        for other,v in possible:
            verdict=self._compare(k,other)
            if verdict["same_event"]=="no":continue
            if verdict["same_event"]=="unknown" or verdict["relation"]=="unknown":
                held.append("peer_identity_or_order_unknown");continue
            accepted={x["event_id"] for x in rows[other] if x.get("state")=="accepted" and x.get("event_id")}
            if verdict["earlier_id"]==q["id"]:
                # When the later story has already become an event, do not
                # incorrectly use this older story as a new event or progression.
                if accepted:held.append("peer_later_already_published")
                continue
            prior.append(other)
            if not accepted:
                held.append("peer_prior_unresolved");continue
            if len(accepted)!=1:
                held.append("peer_prior_multiple_events");continue
            events.update(accepted);relations.add(verdict["relation"])
        result["prior_body_keys"]=prior
        if held:
            result["reason"]=held[0];return result
        if len(events)>1 or len(relations)>1:
            result["reason"]="peer_prior_ambiguous";return result
        if events:
            event_id=next(iter(events));relation=next(iter(relations))
            if answer.get("case_id") and answer["case_id"]!=event_id:
                result["reason"]="peer_case_conflict";return result
            result["required_event_id"]=event_id
            result["answer"].update(case_id=event_id,link="existing_case",
                 route="continuation_candidate" if relation=="changed" else "related_candidate",
                 progress=relation,source="sufficient")
        return result
