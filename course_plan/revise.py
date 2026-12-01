"""The revised-plan builder, test seam 1: apply(plan_text, issues, decisions) -> {"text", "parts"}.

`decisions` maps an issue id to {"action": "accept" | "edit" | "reject" | "seen", "text": ...}.
Accept and edit put the decision's "text" (the draft the page showed, or the teacher's edit; accept
falls back to the issue's "draft") into the issue's section by its mode:
  append:  after the section's text,
  replace: instead of the quoted passage, or instead of the whole section text when the quote is "".
A section that is missing or just "-" becomes the draft, and a missing heading is added in the
plan's heading order. Reject, seen and undecided issues leave the plan as it is.

The plan is kept as "parts": pieces of text marked ai=True (text that came from a draft, tinted on
the review screen) or ai=False (the teacher's own text). "text" is the parts joined: the plain
revised plan for Copy revised plan.
"""

from course_plan.parser import PLAN_HEADINGS

DECIDED = ("accept", "edit")  # the actions that put text into the plan


def split_blocks(plan_text):
    """The plan as blocks: {"heading": canonical heading or None, "head": the heading line as written,
    "parts": [the section's text as one non-AI part]}. The text before the first heading is a block too."""
    by_key = {h.lower(): h for h in PLAN_HEADINGS}
    blocks = [{"heading": None, "head": "", "parts": [{"text": "", "ai": False}]}]
    for line in plan_text.splitlines(keepends=True):
        heading = by_key.get(line.strip().lower())
        if heading:
            blocks.append({"heading": heading, "head": line, "parts": [{"text": "", "ai": False}]})
        else:
            blocks[-1]["parts"][0]["text"] += line
    return blocks


def find_block(blocks, heading):
    """The block for `heading`; a missing one is added before the next heading in PLAN_HEADINGS order."""
    for block in blocks:
        if block["heading"] == heading:
            return block
    block = {"heading": heading, "head": heading + "\n", "parts": [{"text": "\n\n", "ai": False}]}
    rank = PLAN_HEADINGS.index(heading)
    later = [i for i, b in enumerate(blocks) if b["heading"] and PLAN_HEADINGS.index(b["heading"]) > rank]
    if later:
        blocks.insert(later[0], block)
    else:  # at the end: make sure a blank line comes before the new heading
        end = "".join(part["text"] for part in blocks[-1]["parts"])
        blocks[-1]["parts"].append({"text": "\n" * (2 - min(2, len(end) - len(end.rstrip("\n")))), "ai": False})
        block["parts"][0]["text"] = "\n"
        blocks.append(block)
    return block


def put_in(parts, issue, text):
    """The section's parts with `text` (AI text) put in by the issue's mode."""
    quote = issue.get("quote") or ""
    if issue["mode"] == "replace" and quote:
        for i, part in enumerate(parts):
            if not part["ai"] and quote in part["text"]:
                before, after = part["text"].split(quote, 1)
                return parts[:i] + [
                    {"text": before, "ai": False},
                    {"text": text, "ai": True},
                    {"text": after, "ai": False},
                ] + parts[i + 1:]
    body = "".join(part["text"] for part in parts)
    content = body.rstrip()
    tail = body[len(content):] or "\n"
    if content.strip() in ("", "-") or (issue["mode"] == "replace" and not quote):
        return [{"text": text, "ai": True}, {"text": tail, "ai": False}]
    # append (or a replace whose quote is gone): after the section's text
    last = parts[-1]
    return parts[:-1] + [
        {"text": last["text"].rstrip() + "\n", "ai": last["ai"]},
        {"text": text, "ai": True},
        {"text": tail, "ai": False},
    ]


def apply(plan_text, issues, decisions):
    blocks = split_blocks(plan_text)
    for issue in issues:
        decision = decisions.get(issue["id"], {})
        text = decision.get("text") or issue.get("draft")
        if decision.get("action") in DECIDED and text:
            block = find_block(blocks, issue["section"])
            block["parts"] = put_in(block["parts"], issue, text)
    parts = []
    for block in blocks:
        parts.append({"text": block["head"], "ai": False})
        parts.extend(part for part in block["parts"] if part["text"])
    return {"text": "".join(part["text"] for part in parts), "parts": [part for part in parts if part["text"]]}
