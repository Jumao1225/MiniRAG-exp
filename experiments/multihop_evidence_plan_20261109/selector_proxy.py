"""Question-only lexical candidate mapping. Matches are proxies, never evidence verdicts."""
import re
from unicodedata import normalize


def normalized(text):
    return ' '.join(normalize('NFKC', text).casefold().split())


def pattern(alternatives):
    return re.compile(r'(?<!\w)(?:' + '|'.join(re.escape(normalized(w))
                                              for w in alternatives) + r')(?!\w)')


def map_candidates(conditions, pool, chunks):
    compiled = [(normalized(source), [pattern(group) for group in groups])
                for source, _, *groups in conditions]
    result = {}
    for cid in pool:
        chunk = chunks[cid]
        metadata = chunk['text'][:-len(chunk['body'])]
        source = next(line.removeprefix('Source: ') for line in metadata.splitlines()
                      if line.startswith('Source: '))
        body = chunk['body']
        matches = {}
        for index, (required_source, groups) in enumerate(compiled):
            if required_source and required_source != normalized(source):
                continue
            # Keep matches local. A shared entity or a source title alone cannot trigger a match.
            boundaries = [0, *[m.end() for m in re.finditer(r'[.!?]\s+|\n+', body)], len(body)]
            for left, right in zip(boundaries, boundaries[2:] + [boundaries[-1]]):
                snippet = body[left:right]
                text = normalized(snippet)
                if all(group.search(text) for group in groups):
                    matches[index] = dict(source=source, excerpt=snippet,
                                          start=chunk['start']+left, end=chunk['start']+right)
                    break
        result[cid] = matches
    return result
