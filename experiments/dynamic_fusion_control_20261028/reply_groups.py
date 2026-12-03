"""Exact adjacent-turn candidate witnesses; no semantic identity assertions."""
import re


def eligible(previous, reply):
    return bool(previous and previous['speaker_status']=='confirmed_raw_header'
        and reply['speaker_status']=='confirmed_raw_header'
        and previous['speaker_key']!=reply['speaker_key']
        and previous['doc_id']==reply['doc_id']
        and previous['end']==reply['start']
        and '?' in previous['body']
        and len(previous['body'])<=900 and len(reply['body'])<=900)


def relation_terms(graph, question, parsed):
    from grounded_turn_graph import words
    terms=set(parsed['terms'])
    for title in re.findall(r'["“]([^"”\n]{2,100})["”]',question):terms-=set(words(title))
    terms-=set('game conversation according share shares say says think thinks does did about from as'.split())
    return sorted(terms)


def score_pair(graph,previous,reply,terms):
    return graph.bm25(previous['body'],terms)+.35*graph.bm25(reply['body'],terms)
