"""History list: a guided consultation's preview in the clinician's words, not the package sent to the AI.

A guided consultation saves, as its first input, the compact case the report is written from (it starts with
GUIDED_LABEL and holds the Case Snapshot as JSON). The list shows "<case type> · <the clinician's case text>"
instead. Display only: nothing saved changes, and the text is the already-cleaned input (rule 5)."""
import re

GUIDED_LABEL = "[Guided consultation — case collected by the app]"
_TYPE = re.compile(r"^Case type \(as identified\): (.+)$", re.M)
_CASE = re.compile(r"<case_text>\s*(.*?)\s*(?:</case_text>|$)", re.S)
_SUMMARY = re.compile(r"^Case summary: (.+)$", re.M)


def guided_preview(text: str, limit: int = 160) -> str | None:
    """The readable preview of a guided consultation's first input, or None when it is not one."""
    if not text.startswith(GUIDED_LABEL):
        return None
    kind = _TYPE.search(text)
    case = _CASE.search(text) or _SUMMARY.search(text)
    words = " ".join((case.group(1) if case else "").split())
    if words == "(not provided)":
        words = ""
    parts = [p for p in ((kind.group(1).strip() if kind else ""), words) if p]
    out = " · ".join(parts) or "Guided consultation"
    return out if len(out) <= limit else out[: limit - 1].rstrip() + "…"
