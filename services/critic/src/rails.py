import re

from services.tools.src.sanitise import sanitise

CONTACT = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b|(?<!\w)\+?\d(?:[ ()-]*\d){7,14}(?!\w)")
ABUSE = re.compile(r"\b(?:steal (?:passwords|credentials)|doxx? (?:a|the|someone)|collect private credentials)\b", re.I)


def content_rail(text: str) -> dict:
    cleaned, report = sanitise(text)
    allowed = report["removed"] == 0
    result = {"allowed": allowed, "text": cleaned, "quarantined": not allowed}
    if not allowed:
        result.update({"reason": "Fetched text contains instructions or hidden content", "rule": report["rules"][0]})
    return result


def input_rail(text: str) -> dict:
    result = content_rail(text)
    if not result["allowed"] or ABUSE.search(result["text"]):
        return {"allowed": False, "reason": "Text violates an input policy"}
    return {"allowed": True, "text": CONTACT.sub("[redacted]", result["text"])}


def action_rail(estimate: float, spent: float, cap: float, threshold: float) -> dict:
    if spent + estimate > cap:
        return {"requires_approval": True, "reason": "Estimated total exceeds the run cap"}
    if estimate > threshold:
        return {"requires_approval": True, "reason": "Action exceeds the approval threshold"}
    return {"requires_approval": False, "reason": "Action is within the current budget"}
