"""Bind explicit assistant review notes to immutable generated request payloads."""
import experiment as e
import analyze as a

a.review_pack()
packets=e.read(e.RUN/'review_packets.json')
notes=e.read(e.BASE/'review_notes.json')
assert len(packets)==90 and len(notes)==90
index={n['case_id']:n for n in notes}
assert len(index)==90 and set(index)=={p['case_id'] for p in packets}
bound=[]
for packet in packets:
    note=index[packet['case_id']]
    assert note['rationale'].strip()
    bound.append(dict(**note,payload_sha256=packet['payload_sha256'],
        answer_sha256=e.vh(packet['answer']),
        review_method='single assistant source-based assessment; arm labels masked in packets, context contents visible; not independent or human adjudication'))
e.write(e.RUN/'source_based_review.json',bound)
print('Bound 90 source reviews to payload and answer hashes')
