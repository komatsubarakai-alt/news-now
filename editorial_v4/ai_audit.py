"""Append-only private AI request/response records, never written to public checkout."""
import os, re, uuid
from pathlib import Path
from tracking_v1 import atomic_save

class ResponseJournal:
    def __init__(self, state, persist, run_id=None, attempt=None):
        run_id = run_id or os.environ.get("GITHUB_RUN_ID") or ("local-"+uuid.uuid4().hex)
        attempt = attempt or os.environ.get("GITHUB_RUN_ATTEMPT") or "1"
        if not re.fullmatch(r"[a-zA-Z0-9-]{1,80}", run_id) or not re.fullmatch(r"[0-9]{1,12}", attempt):
            raise ValueError("invalid_audit_run_id")
        self.directory = Path(state) / "ai_audit" / (run_id+"-"+attempt)
        self.persist = persist
        self.run_id, self.attempt = run_id, attempt
        self.sequence = 0

    def record(self, request, response):
        # API key is passed separately to the transport, never included here.
        # Retain exact supplied prompt, source input, structured-output schema and
        # provider reply, including incomplete or subsequently rejected replies.
        if any(k in request for k in ("api_key", "authorization", "headers")):
            raise ValueError("audit_request_contains_credentials")
        self.directory.mkdir(parents=True, exist_ok=True)
        sequence = self.sequence + 1
        schema = request.get("text", {}).get("format", {}).get("name", "")
        stage = {"rss_trial_v4":"classification",
                 "rss_pair_comparison":"comparison",
                 "rss_title_screen_pilot_v1":"title_screen"}.get(schema, "tracking")
        path = self.directory / ("%04d-%s.json" % (sequence, uuid.uuid4().hex))
        record = {"version":1, "run_id":self.run_id, "attempt":self.attempt,
                  "sequence":sequence, "stage":stage,
                  "request":request, "response":response}
        atomic_save(path, record)
        self.persist()  # durable private read-back before the answer is consumed
        self.sequence = sequence
