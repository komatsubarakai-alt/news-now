"""Use explicit JMA warning states to prevent a release becoming a new event."""
import re
from jma_edition import decode_compact, local, child, val

def warning_statuses(q):
    # Scope to the already verified official JMA warning XML, never infer from
    # generic prose, headline strings, or forecasts.
    if q.get("feed") != "jma_extra" or q.get("body_kind") != "official_xml":
        return set()
    statuses = set()
    for block in re.findall(r'名前表=.*?\nXML=[^\n]+', q.get("body","")):
        root = decode_compact(block)
        head = child(root, "Head")
        if head is None or val(head, "InfoType") != "発表":
            continue
        body = child(root, "Body")
        if body is None:
            continue
        for warning in body:
            if local(warning) != "Warning":
                continue
            for item in warning:
                if local(item) != "Item":
                    continue
                for kind in item:
                    if local(kind) == "Kind":
                        status = val(kind,"Status")
                        if status and val(kind,"Name"):
                            statuses.add(status)
    return statuses

RELEASE = {"解除"}
DOWNGRADE = {"警報から注意報"}
CONTINUED = {"継続"}
ISSUED = {"発表"}

def guard_new_candidate(q, answer):
    if answer.get("route") != "new_candidate":
        return answer, None
    statuses = warning_statuses(q)
    if not statuses.intersection(RELEASE | CONTINUED | DOWNGRADE):
        return answer, None
    # A whole bulletin can contain a newly issued subtype AND a previously
    # existing advisory. Without a separately proven target do not claim it
    # describes one new incident. Do not turn a real release into exclusion.
    if statuses.intersection(ISSUED) or statuses - (RELEASE | CONTINUED | DOWNGRADE):
        return dict(answer, route="unresolved", source="missing_fact",
                    link="none", progress="unknown", case_id="",
                    reason="発表・継続・解除等が混在。新規案件の対象を特定できない。"), "jma_warning_mixed_state"
    if statuses.intersection(DOWNGRADE):
        return dict(answer, route="continuation_candidate", source="sufficient",
                    link="prior_missing", progress="changed", case_id="",
                    reason="公式電文は警報から注意報への移行。既存警報の状態更新であって新規発生ではない。"), "jma_warning_downgrade_not_new"
    if statuses.intersection(RELEASE):
        return dict(answer, route="continuation_candidate", source="sufficient",
                    link="prior_missing", progress="changed", case_id="",
                    reason="公式警報・注意報の解除。既存の警報の状態更新であり新規発生ではない。"), "jma_warning_release_not_new"
    return dict(answer, route="related_candidate", source="sufficient",
                link="prior_missing", progress="unchanged", case_id="",
                reason="公式警報・注意報の継続。新規発生の根拠なし。"), "jma_warning_continued_not_new"
