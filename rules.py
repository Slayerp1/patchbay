"""Spot contribution rules that decide whether a pull request can be accepted.

This is pattern matching, so every badge carries the sentence it came from for a person to check.
"""
import re

FILES = ["CONTRIBUTING.md", ".github/CONTRIBUTING.md", "docs/CONTRIBUTING.md", "AI_POLICY.md",
         ".github/PULL_REQUEST_TEMPLATE.md", ".github/pull_request_template.md"]
AI = re.compile(r"\b(?:AI|LLMs?)\b|\b(?:[Cc]opilot|[Cc]hat[Gg][Pp][Tt]|[Cc]laude|[Gg]enerative)\b")
AI_WORK = re.compile(
    r"\b(?:AI|LLMs?)[- ](?:generated|assisted|written|authored|tools?\b|policy|usage|use\b|contributions?|code|slop|assistance|assistants?)"
    r"|(?:use|usage|using|help|assistance) (?:of |from |with )?(?:an? |any )?(?:generative )?(?:AI|LLMs?|[Cc]opilot|[Cc]hat[Gg][Pp][Tt]|[Cc]laude)\b"
    r"|(?:generated|written|produced|created|assisted) (?:\w+ )?(?:by|with|using) (?:an? )?(?:AI|LLMs?|[Cc]opilot|[Cc]hat[Gg][Pp][Tt]|[Cc]laude)\b"
    r"|\b(?:AI|LLMs?)\b[^.]{0,60}\b(?:allowed|disclos|to be used|permitted|contributions)")
NO_CREDIT = re.compile(
    r"(?:\bno\b|\bwithout\b|\bremove\b|\bstrip\b|\bnever\b|\bnot\b|n't\b|reject|prohibit|forbid)[^.]{0,70}"
    r"(?:co-?authored-by|\b(?:AI|LLM|[Cc]laude)[- ](?:attribution|credit|trailer|co-?author|byline)|mention of AI|generated (?:with|by) \W?(?:AI|[Cc]laude))", re.I)
MEDIA = re.compile(r"\b(?:media|images?|art|artwork|videos?|audio|icons?|assets?)\b", re.I)
REFUSED = re.compile(
    r"(?:not|never|don't|won't|doesn't|cannot|can't)\b[^.]{0,30}\b(?:accept|allow|permit|welcome|merge|submit|use|open|send|contribut)"
    r"|\bno (?:AI|LLM|generative)|reject|prohibit|forbid|\bban(?:ned)?\b|disallow|declin|will be closed", re.I)
# "Do not submit AI code you have not reviewed" sets a condition; it is not a ban.
CONDITION = re.compile(r"unless|without|\bif\b|you (?:don't|do not|haven't|have not|can't|cannot)|understand|review|disclos|test(?:ed|ing)|unreviewed|low[- ]effort|slop|blindly|purely|entirely|fully|solely", re.I)
ASK = re.compile(
    r"\b(?:comment|ask|claim|assign|open an issue|discuss\b|say so|let us know)[^.]{0,80}\b(?:before|first|prior to)\b"
    r"|\bbefore\b[^.]{0,60}\b(?:comment|ask|claim|assigned|open an issue|discuss\b)"
    r"|\bwait\b[^.]{0,60}\bassign|(?:must|until|once|only)\b[^.]{0,40}\bassigned", re.I)
SIGN = re.compile(r"\bDCO\b|\bCLA\b|contributor licen[sc]e agreement|developer certificate|commit (?:-s|--signoff)\b|signed-off-by|sign[- ]?off (?:on |all |each |every |your )", re.I)
# A full stop on outside pull requests. What follows must end the thought: "we do not accept pull
# requests that add icons" or "for translations" only limits what may be sent.
_WORK = r"(?:pull[- ]requests?|PRs?|(?:code )?contributions?|patches)"
_WHO = r"(?:any |outside |external |public |community |third[- ]party |code |more |new )*"
CLOSED = re.compile(
    r"(?:\bnot|n't|\bnever|\bcannot|\bno longer) (?:currently |presently |be )?(?:accept(?:ing)?|tak(?:e|ing)|open to|merg(?:e|ing)) " + _WHO + _WORK +
    r"(?: \(PRs\)| (?:or|and) (?:pull requests|PRs|issues|other contributions)| in the form of PRs"
    r"| (?:to|for|in|on) (?:this|the|our) (?:repo(?:sitory)?|project|codebase|mirror)"
    r"| from (?:the public|the community|(?:outside|external|non-)[ ]?(?:collaborators|contributors)|outsiders)"
    r"| at this time| at the moment| at present| right now| for now| currently| yet| any ?more| today)*"
    r"(?=\s*(?:$|[.,;:!()\u2013\u2014]| - | and\b| but\b| because\b| as\b| since\b))"
    r"|(?:^|[,;:] |\b(?:all|outside|external|public) )(?:pull requests|PRs)(?: (?:to|for|in|on) (?:this|the|our) (?:repo(?:sitory)?|project))? are "
    r"(?:currently )?(?:not (?:being )?accepted(?=\s*(?:$|[.,;:!]| at this| right now| yet| in this| to this))|turned off|disabled|(?:limited|restricted) to (?:\w+ )?(?:collaborators|maintainers|members))", re.I)
CLOSED_LIMIT = re.compile(r"\b(?:if|unless|until|without|before|separate|instead of)\b", re.I)
AGENT_FILES = ["AGENTS.md", "CLAUDE.md"]
BADGES = {"no-prs": "No outside pull requests", "no-ai": "AI not allowed", "no-ai-credit": "No AI credit in commits", "ai-rules": "Has AI rules",
          "ask-first": "Ask first", "sign-off": "Sign-off or CLA"}


def sentences(text: str):
    text = re.sub(r"<!--|-->|\r", "", text)
    for block in re.split(r"\n\s*\n|\n(?=\s*(?:[-*+|>#]|\d+\.)\s*)", text):
        block = " ".join(block.split())
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z`*\[])", block):
            if s:
                yield s.strip(" -*#>|")


def classify(text: str, agent_text: str = "") -> list[dict]:
    """Return the badges that apply, each with the first sentence that triggered it.

    agent_text is AGENTS.md or CLAUDE.md. Those are full of instructions for tools working in the
    repository, so only a rule about AI credit in commits is taken from them.
    """
    found = {}
    for s in sentences(text):
        plain = re.sub(r"[*_`]", "", re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)).replace("\u2019", "'")
        stop = CLOSED.search(plain)
        if stop and not CLOSED_LIMIT.search(plain[:stop.end()]) and not AI.search(s):
            found.setdefault("no-prs", s)
        if NO_CREDIT.search(s):
            found.setdefault("no-ai-credit", s)
        elif AI.search(s) and AI_WORK.search(s):
            banned = REFUSED.search(s) and not CONDITION.search(s) and not MEDIA.search(s)
            found.setdefault("no-ai" if banned else "ai-rules", s)
        if ASK.search(s) and not re.search(r"not (?:already )?(?:be )?assigned|no need to|(?:don't|do not) (?:need|have) to", s, re.I):
            found.setdefault("ask-first", s)
        if SIGN.search(s) and not re.search(r"\bno (?:CLA|DCO|contributor)", s, re.I):
            found.setdefault("sign-off", s)
    for s in sentences(agent_text):
        if NO_CREDIT.search(s):
            found.setdefault("no-ai-credit", s)
    if "no-ai" in found:
        found.pop("ai-rules", None)
    return [{"rule": k, "badge": BADGES[k], "quote": found[k][:300]} for k in BADGES if k in found]
