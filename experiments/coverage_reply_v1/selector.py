"""Greedy literal object coverage over frozen, atomic ReplyOnly groups."""

import re

from topic_anchor import titles
from unified_units import pack


def question_objects(question):
    # Mirror the legacy delimiters to recover spans that titles() omits.
    spans = list(re.finditer(r'["“]([^"”\n]{2,100})["”]', question))
    extracted = titles(question)
    assert extracted == [match[1] for match in spans]
    objects = {}
    for literal, match in zip(extracted, spans):
        obj = objects.setdefault(literal.casefold(), dict(object=literal, mentions=[]))
        obj['mentions'].append(dict(text=literal, span=match.span(1)))
    return list(objects.values())


def candidate_matches(group, objects):
    matches = []
    # ReplyOnly always appends the two core turns after the optional anchors.
    for role, member in zip(('question', 'reply'), group['members'][-2:]):
        for obj in objects:
            for match in re.finditer(re.escape(obj['object']), member['quote'], re.IGNORECASE):
                matches.append(dict(object=obj['object'], role=role,
                                    turn_id=member['turn_id'], doc_id=member['doc_id'],
                                    span=[member['start'] + offset for offset in match.span()],
                                    text=match[0]))
    return matches


def select(groups, objects, coverage, render, count, budget, fallback):
    if len(objects) < 2 or not any(coverage.values()):
        return pack(groups, render, count, budget, fallback)

    selected, attempts = [], []
    covered, used = set(), set()
    while len(selected) < 3:
        feasible = []
        for group in groups:
            if group['answer_turn_id'] in used:
                continue
            group_id = group['id']
            gain = len(coverage[group_id] - covered)
            tokens = count(render(selected + [group]))
            attempts.append(dict(step=len(selected) + 1, id=group_id,
                                 tokens=tokens, fit=tokens <= budget, gain=gain))
            if tokens <= budget:
                feasible.append((-gain, group['rank'], group_id, group))
        if not feasible:
            break
        _, _, group_id, best = min(feasible, key=lambda trial: trial[:3])
        selected.append(best)
        covered.update(coverage[group_id])
        used.add(best['answer_turn_id'])
    return dict(selected=selected, context=render(selected) if selected else fallback,
                attempts=attempts)

