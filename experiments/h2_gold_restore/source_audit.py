"""Pre-answer source-based minimal-witness audit; never reads generated answers."""
import csv
import io
from pathlib import Path
import experiment as e

WITNESSES={
 '0':[['20260121_10:00','20260701_10:00']],
 '2':[['20260123_17:00','20260930_16:00']],
 '3':[['20260204_16:00','20260211_19:00']],
 '4':[['20260811_11:00','20261211_11:00']],
 '7':[],
 '8':[['20260211_19:00','20260309_12:00']],
 '9':[['20260318_15:10','20260416_21:00'],['20260319_16:00','20260416_21:00']],
 '11':[['20260428_18:30']],
 '12':[['20260526_15:40','20260527_10:00']],
 '15':[['20260713_19:30','20260831_19:00']],
 '16':[['20260804_14:00','20261001_18:00']],
 '18':[['20260919_10:00','20261101_11:00']],
 '19':[['20261001_20:00','20261228_14:00']],
 '29':[['20261228_10:00']],
 '30':[['20261219_19:00','20261221_12:00']],
 '33':[['20260318_15:10','20260319_16:00']],
 '35':[['20260425_21:00','20260425_23:30']],
 '36':[['20260508_08:00','20260514_14:00','20260527_16:00','20260531_20:00']],
 '37':[['20260710_08:30','20260712_16:00']],
 '45':[['20261012_10:00','20261019_20:00']],
 '48':[['20261202_14:00','20261209_19:00']],
 '50':[['20260111_08:00','20260831_19:00']],
 '52':[['20260118_12:00','20260119_09:30']],
 '53':[['20260115_16:45','20260122_15:00']],
 '55':[['20260227_18:30','20260301_10:00'],['20260127_20:30','20260301_10:00']],
 '56':[],
 '57':[['20260205_13:00','20260725_10:00']],
 '58':[['20260219_20:00','20261214_14:00']],
 '59':[['20260219_20:10','20260223_17:00']],
 '73':[['20260122_15:00']],
}
FLAGS={
 '2':'Jan23 is Wolfgang invitation declined; Sep30 is LiHua invitation accepted by Wolfgang. Gold supports later dinner plans but not literally LiHua accepting Wolfgang first invitation.',
 '7':'No explicit blog occurrence in any mapped Gold source. Progress/achievement chats do not by themselves prove the requested blog-sharing event.',
 '11':'Apr28 contains promotion plus invitation for Apr30; invitation date versus dinner date is ambiguous. Sep30 Gold is an unrelated later LiHua hot-pot invitation.',
 '35':'Apr25 texts establish planned next-night jam and a group introduction; Gold describes a completed Sunday gathering. Plan versus completed meeting is not equivalent.',
 '56':'No explicit blog occurrence in mapped Gold sources; motivational messages and achievement announcements are not an explicit blog post.',
}
NOTES={
 '0':'Jan21 maintenance notice precedes Jul1 weather postponement.',
 '3':'Feb4 16:00 thanks precedes Feb11 Thursday rescheduling; Feb4 15:00 initial adjustment is supplementary.',
 '4':'Aug11 preventive advice precedes Dec11 same-week arm soreness; other soreness chats may be redundant or refer to different events.',
 '8':'Feb11 request concerning next-day Thursday precedes Mar9 Thursday-to-Friday request.',
 '9':'Mar18 Sunday-jam invitation precedes Apr16 pause; Mar19 non-Gold introduction/jam plan is a possible alternative and is protected.',
 '12':'May26 noise complaint precedes May27 construction/noise arrangements. May28 LiHua/Yuriko coping chat is not needed to establish this order.',
 '15':'Jul13 guest announcement precedes Aug31 nutrition-book request, so before is No. Aug17 achievement chat is not required.',
 '16':'Aug4 Jennifer nutrition/hydration reminder precedes Oct1 Jake before/during-match hydration advice; Oct23 post-match recovery is a different event.',
 '18':'Sep19 protein reminder precedes Nov1 group mistakes/recovery tips.',
 '19':'Oct1 Sekiro consultation precedes Dec28 Last of Us consultation, so asked-before is No.',
 '29':'Dec28 pictures taken in Hong Kong provide past-visit evidence; Dec19/20/21 plans alone do not prove the trip occurred.',
 '30':'LiHua direct notice and Dec21 group discussion establish LiHua, Yuriko and Chae awareness; extra named people require separate support.',
 '33':'Mar18 invitation to Sunday sessions and Mar19 introduction establish the music/jam connection.',
 '36':'Four May offerings must be covered: Mothers Day promotion, summer ice cream/pastries, free baking class, banana durian cheesecake.',
 '37':'July10 delivery feedback plus July12 artisanal-donut feedback are both required.',
 '45':'Oct12 confirmation versus Oct19 check exceeds3days; receiving yesterday is Oct11, distinct from the confirmation date.',
 '48':'Dec2 body-shape/exercise discussion and Dec9 breakfast/healthy-food discussion are the two target conversations.',
 '50':'Jan11 gym advice precedes Aug31 nutrition-book request.',
 '52':'Jan18 cooking message precedes Wolfgang Jan19 09:30 greeting; Adam/Jennifer greetings are not substitutes for Wolfgang.',
 '53':'Jan15 meal-plan advice precedes Jan22 feedback/adjustment, so feedback-before is No.',
 '55':'Feb27 (or Jan27) rent reminder precedes Mar1 transfer; Mar30/31 and Apr29 references are not necessary for the specified Mar1 target.',
 '57':'Feb5 home-exercise follow-up precedes Jul25 sleep query.',
 '58':'Feb19 decorating request precedes Dec14 potted plants, so plants-before is No.',
 '59':'Feb19 20:10 Wolfgang advice precedes Feb23 Adam inspection invitation; Jul7 post-rain basement check is not the target inspection.',
 '73':'Jan22 15:00 protein-adjustment request; duplicate raw Gold timestamp counts as one document reference.',
}


def main():
    sources=e.read(e.RUN/'evaluation_only.json');specs={r['query_id']:r for r in e.read(e.RUN/'contexts.json')}
    rows=[]
    for s in sources:
        qid=s['query_id'];spec=specs[qid];sets=WITNESSES[qid]
        sources_seen={}
        for unit in s['gold_evidence_units']:
            for path in unit['raw_paths']:
                text=(e.ROOT/path).read_text(encoding='utf-8-sig')
                sources_seen[unit['timestamp']]=dict(path=path,sha256=e.sha(e.ROOT/path),
                    excerpt=' '.join(text.split())[:850])
        if qid in ['7','56']:
            assert not any('blog' in c['content'].lower() for c in s['all_gold_sources'])
        visibility={}
        for arm,context in spec['contexts'].items():
            section=context.split('-----Sources-----\n```csv\n',1)[1].rsplit('\n```',1)[0]
            texts=[r[1] for r in list(csv.reader(io.StringIO(section)))[1:]]
            joined='\n'.join(texts)
            visibility[arm]=any(all('Time: '+timestamp in joined for timestamp in group) for group in sets) if sets else None
        rows.append(dict(query_id=qid,question=s['question'],gold_answer=s['gold_answer'],
            minimal_source_timestamp_sets=sets,source_status='ambiguous_or_insufficient' if qid in FLAGS else 'source_witnesses_identified',
            annotation_issue=FLAGS.get(qid),rationale=NOTES.get(qid,FLAGS.get(qid)),
            timestamp_witness_visibility_proxy=visibility,source_receipts=sources_seen,
            review_type='single-assistant pre-answer source audit; timestamp visibility is not entailment or human gold'))
    e.write(e.RUN/'source_audit.json',rows)
    print('Source audit saved:',len(rows),'questions;',len(FLAGS),'predeclared ambiguity/insufficiency flags')


if __name__=='__main__':main()
