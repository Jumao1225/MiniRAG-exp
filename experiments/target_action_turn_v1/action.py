"""Conservative first-person rent transfer assertions in complete source turns."""

import re

TASK = re.compile(r'^\s*When\s+(?:did|does)\s+Li\s*Hua\s+'
                  r'(?:inform\s+Adam(?:\s+Smith)?\s+that\s+the\s+rent\b.*\b(?:was|had been) transferred'
                  r'|confirm\s+the\s+rent transfer\s+to\s+Adam(?:\s+Smith)?)\s*\?', re.I)
PERIOD = re.compile(r"\b(?:last month|this month|next month|April|May)\b", re.I)
TRANSFER = re.compile(
    r"\bI(?:(?:['’]ve| have| had) (?:already )?(?P<perfect>transferred)"
    r"| (?P<past>transferred)"
    r"|(?:['’]ll| will) (?P<commit>transfer)"
    r"| (?:plan|intend) to (?P<plan>transfer)"
    r"|(?: haven['’]t| have not| didn['’]t| did not) (?P<negative>transferred|transfer))"
    r"\s+(?:the\s+|my\s+)?(?:(?:this|last|next) month['’]s\s+)?rent\b", re.I)
STATES = dict(perfect='completed', past='completed', commit='commitment',
              plan='planned', negative='negated')


def judge(question, body):
    hits = []
    for match in TRANSFER.finditer(body):
        # Abstain on clauses with unresolved scope or conditional/reported cues.
        left = re.split(r'[.!?;\n]', body[:match.start()])[-1]
        right = re.split(r'[.!?;\n]', body[match.end():])[0]
        if re.search(r'\b(?:if|whether|hope|think|maybe|said|assuming|unless|probably)\b',
                     left + ' ' + right, re.I) or re.search(r'["“”]', left + right):
            continue
        hits.append(dict(state=STATES[match.lastgroup], text=match[0], span=match.span()))
    states = {hit['state'] for hit in hits}
    state = next(iter(states)) if len(states) == 1 else 'unknown'
    # Do not equate "this month" with "last month" or resolve relative months.
    periods = {m[0].lower() for m in PERIOD.finditer(question)}
    raw_periods = {m[0].lower() for hit in hits for m in PERIOD.finditer(hit['text'])}
    period_ok = not periods or periods <= raw_periods
    return dict(state=state, matched=state == 'completed' and period_ok,
                period_status='unconstrained' if not periods else
                              'literal_match' if period_ok else 'unresolved',
                evidence=hits, event_time=None)
