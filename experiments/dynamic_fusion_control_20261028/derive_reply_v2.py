"""Create a separate inspectable version; never edit a sealed or running script."""
from pathlib import Path
BASE=Path(__file__).resolve().parent
text=(BASE/'run_reply.py').read_text('utf-8')
text=text.replace('from reply_groups import eligible,relation_terms,score_pair','from reply_groups import eligible,relation_terms,score_pair\nfrom topic_anchor import locate')
text=text.replace("out=BASE/'runs/replyv1'","out=BASE/'runs/replyv2'")
text=text.replace("BASE/'REPLY_PROTOCOL.md']", "BASE/'REPLY_PROTOCOL.md',BASE/'REPLY_PROTOCOL_V2.md',BASE/'topic_anchor.py']")
text=text.replace("                    score=score_pair(graph,prev,reply,terms)","                    topic=locate(graph,prev,reply,q['question'],ids)\n                    if topic is None:continue\n                    required=list(dict.fromkeys(required+topic['required_chunks']))\n                    score=score_pair(graph,prev,reply,terms)")
text=text.replace("required_chunks=required,score=score,status=", "topic_witness=topic,required_chunks=required,score=score,status=")
old="    for g in groups:w.writerow([g['id'],g['question_speaker'],g['question_quote'],g['reply_speaker'],g['reply_quote'],','.join(str(ids.index(c)) for c in g['required_chunks'])])"
new="    for g in groups:\n        for anchor in g['topic_witness']['anchors']:\n            w.writerow([g['id']+'-object-anchor',anchor['speaker'],anchor['quote'],'','',','.join(str(ids.index(c)) for c in g['required_chunks'])])\n        w.writerow([g['id'],g['question_speaker'],g['question_quote'],g['reply_speaker'],g['reply_quote'],','.join(str(ids.index(c)) for c in g['required_chunks'])])"
assert old in text;text=text.replace(old,new)
target=BASE/'run_reply_v2.py';assert not target.exists();target.write_text(text,'utf-8')
text=(BASE/'verify_reply.py').read_text('utf-8').replace("out=BASE/'runs/replyv1'","out=BASE/'runs/replyv2'")
text=text.replace("            assert '?' in g['question_quote']", "            for anchor in g['topic_witness']['anchors']:\n                assert doc[slice(*anchor['span'])]==anchor['quote'] and anchor['literal'].casefold() in anchor['quote'].casefold()\n            assert '?' in g['question_quote']")
target=BASE/'verify_reply_v2.py';assert not target.exists();target.write_text(text,'utf-8')
