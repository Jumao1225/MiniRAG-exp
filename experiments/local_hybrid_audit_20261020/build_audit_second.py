import json,pathlib,hashlib
p=pathlib.Path('experiments/event_temporal_grounding/runs/v1'); out=pathlib.Path('experiments/local_hybrid_audit_20261020');out.mkdir(exist_ok=True)
k=json.loads((p/'private_case_key.json').read_text()); qs=sorted({int(r['query_id']) for rs in k.values() for r in rs})[33:]
# All labels below are direct source-level AI review decisions, not model-score derivations.
base={
33:('correct','fully_supported',['4','21'],'March19 introduction and Sunday basement jam plan; March18 weekly invitation establish the opportunity.',''),
34:('correct','fully_supported',['1','21','4'],'March14 trial order; March17 sourdough plus complimentary milk; March18 explicit bread-and-milk praise support content and favorable opinion.',''),
35:('correct','partially_supported',['3','4','5'],'April25 invitation to bring Chae to Sunday jam answers central opportunity. Perspective remark belongs to Wolfgang, and a planned jam is not evidence of completed physical meeting.','Reference describes Sunday gathering, while April25 chat also already connects participants; do not equate invitation with completed attendance.'),
36:('partial','partially_supported',['2','26'],'May8 MothersDay discount is supported, but May14 actual Source26 explicitly states another summer ice-cream/pastry promotion, contradicting no-other-May-promotion claim. Gold also includes May27 class and May31 cheesecake absent from Sources.',''),
37:('correct','fully_supported',['0','1','3','4'],'July10 bread service, July12 artisanal donuts, July14 new pastries, July31 customer-feedback collection are all actual source-backed July requests.','Reference list omits July14/31; valid actual-source alternatives are allowed.'),
38:('incorrect','partially_supported',['0','2','3','4'],'July16 initial inquiry; August9 schedules future Wednesday; August24 confirms working. Working-check date is an upper bound, not actual installation date; 39-day endpoint substituted for installation.','Gold27 days uses August12 scheduled installation as actual completion; reference reminder does not itself prove completed installation.'),
39:('incorrect','partially_supported',['0','2','5'],'July16 to August9 already exceeds21 days while installation remains future; 27 days is not three weeks. August24 working confirmation does not repair wrong No conclusion.','Gold outcome is safely established from still-future installation on August9; exact completion date remains uncertain.'),
40:('correct','fully_supported',['1','4'],'August3 availability request precedes August12 18:00 installation reminder by about9 calendar days, more than a week.',''),
41:('correct','fully_supported',['0','3','4'],'August1 invitation accepted by Wolfgang; August5 reminder and post-exhibition photo discussion establish companion.','August1 Friday suggestion differs from August5 actual date; answer may describe both without conflation.'),
42:('incorrect','partially_supported',['0','1'],'August19 10:00 dribbling request to August21 15:00 UCL request is 2days5hours, strictly greater than2days. All four answer No.',''),
43:('correct','fully_supported',['0','1'],'September21 16:00 curtain request to September28 10:00 measurement request is6days18hours>3days.',''),
44:('correct','fully_supported',['0','1'],'September28 measurement request to October7 curtain booking is about9days>7days.',''),
45:('correct','fully_supported',['0','1'],'October12 receipt confirmation and October19 check-in are about7days apart, exceeding3days. Answer compares confirmation date, not yesterday delivery date.',''),
46:('correct','fully_supported',['0','1'],'November10 11:00 fridge request to November16 16:00 size inquiry is6days5hours>3days.',''),
47:('correct','fully_supported',['0','1'],'November16 16:00 size inquiry to November23 23:00 notification is7days7hours>7days. Notification is distinct from next-day delivery.',''),
48:('correct','fully_supported',['0','1'],'December2 physique/workout plan and December9 breakfast/smoothie discussion match both target conversations; Tuesday5pm remains a plan.',''),
49:('incorrect','partially_supported',['0','1','3','4','5','7'],'January5 lunch arrangement precedes September30 hotpot agreement; later dinners also exist. Same-thread/immediacy/causality is an added condition. September is not the next dinner in actual sources.','No causal or same-thread constraint is stated in question.'),
50:('correct','fully_supported',['0','5'],'January11 gym recommendation request to Wolfgang precedes August31 nutrition book request to Jennifer; FitZone and resources appear in actual Sources.',''),
51:('correct','fully_supported',['0','1'],'January12 gym invitation to Wolfgang precedes June5 membership feedback reminder.',''),
52:('correct','fully_supported',['0','1','4'],'January18 noon dishes-cooking message for January18 celebration precedes Wolfgang January19 09:30 greeting.','Question says prepared; source says cooking, sufficient for identifying intended preparation message without asserting completion.'),
53:('correct','fully_supported',['0','3'],'January15 healthy-meal advice request precedes January22 feedback asking more protein/snacks. Recipes in long answers occur in actual Source0 and3.',''),
54:('uncertain','fully_supported',['0','2'],'Both January23 and January31 texts show complaint followed by supportive reply. Yes has a valid intra-conversation reading, while GoldNo appears to intend Jan31 complaint versus Jan23 comfort without specifying that target.','Unresolved reference/event-identity ambiguity; not safely label incorrect solely by GoldNo.'),
55:('correct','fully_supported',['1','3','4'],'January27 and February27 reminders both precede specified March1 10:00 bank-transfer confirmation.',''),
56:('uncertain','partially_supported',['3','7','8','15','19'],'August17 fitness update is a group chat, April3 requests permission to share story, and actual blog discussion is Yuriko studio March7. GoldYes does not establish a fitness blog.','Reference conflates group progress post with blog; literal blog premise not established.'),
57:('incorrect','partially_supported',['0','25','26'],'February5 home-exercise follow-up and June10 fitness check-in precede July25 sleep inquiry. Answers replace unspecified follow-up with sleep-specific initiation and incorrectly answer No.',''),
58:('correct','fully_supported',['0','2'],'February19 sound-pad decoration request precedes December14 potted-plant request.',''),
59:('correct','fully_supported',['0','16'],'February19 20:10 Wolfgang renovation advice precedes February23 17:00 invitation to Adam for7pm progress inspection.',''),
60:('partial','partially_supported',['1','2','4'],'March18 new-Yuriko-friend message is actual Source2, but answers substitute June17 or December8 festival discussion for Yuriko December12 meeting reminder and miscite Source3 unrelated October30.','Target December12 reminder is reference-only, not actual Sources; polarity alone does not establish correct target comparison.'),
61:('correct','fully_supported',['0','10'],'February25 CentralPerk booking notification precedes March3 confirmation of March6 meeting.',''),
73:('correct','fully_supported',['1'],'January22 15:00 message explicitly asks increasing meal-plan protein and snack options; all recipe details in long answers supported by same source.',''),
74:('correct','fully_supported',['1'],'January21 invitation explicitly proposes7PM show tomorrow, accepted by LiHua; therefore January22 19:00 planned show.','Question asks What time; Gold gives only date. Clock-time answer is source-supported and reasonable; report date-granularity sensitivity separately.'),
75:('correct','fully_supported',['0'],'January21 Wolfgang invitation and LiHua acceptance identify companion and7PM show/food-before-show plan.',''),
80:('uncertain','faithful_abstention',['2','5','6'],'February9 says secured that difficult client, not completed the project. January23/31 changing requirements do not document completion.','GoldFebruary9 substitutes acquiring/securing client for solving/completing project; literal completion date unsupported.')}
overrides={
(33,'Original'):('correct','partially_supported','Bass fact in Source4 is stated by LiHua, not shared by Yuriko as answer claims; central introduction remains correct.'),
(35,'Verification'):('correct','partially_supported','Source3 says introduce tomorrow; answer turns invitation into introduction at that session, without actual attendance proof.'),
(35,'Structured'):('correct','partially_supported','Perspective remark belongs to Wolfgang; answer attributes to LiHua. Core Sunday-jam invitation is correct.'),
(36,'Structured'):('partial','partially_supported','Also misdates Source27 July10 follow-up to May31, and ignores actual Source26 May14 promotion.'),
(36,'Combined'):('partial','partially_supported','Also misdates Source27 July10 follow-up to May31, and ignores actual Source26 May14 promotion.'),
(38,'Structured'):('partial','partially_supported','27-39day range partly acknowledges uncertainty, but treats scheduled August12 as lower completion bound and asserts completed mid-August; actual working check is August24.'),
(39,'Original'):('incorrect','partially_supported','Additionally November17 source is gaming/eye-soreness discussion, not AC working confirmation. July16-Aug12=27days>21days.'),
(40,'Structured'):('incorrect','partially_supported','Misdates Source1 August3 availability question as August9, substituting concerns-check event and incorrectly computing3day gap.'),
(47,'Original'):('incorrect','partially_supported','It prints correct timestamps but treats7days7hours as not more than7days; hour component changes strict inequality.'),
(48,'Original'):('correct','partially_supported','Identifies both target conversations but says Wolfgang reaches out about breakfast, whereas Source0 begins with LiHua asking.'),
(50,'Structured'):('correct','partially_supported','Correct participants and central ordering, but Source5 gym request is January11, not January15. Date attribution unsupported.'),
(51,'Original'):('correct','partially_supported','January12 gym invitation exists in Source1, but answer quotes it as Source3, which is September8 software-progress chat. Explicit attribution fails.'),
(54,'Original'):('uncertain','partially_supported','Valid complaint-before-reply reading but simultaneously calls them simultaneous and before; GoldNo target remains under-specified.'),
(55,'Original'):('incorrect','partially_supported','Lists February27 reminder itself then denies any late-February directly preceding reminder; imposes fresh-prompt causality absent from question.'),
(56,'Original'):('uncertain','partially_supported','Turns April3 permission-to-share into already shared story, and dates actual Source15 March7 as December6. Blog premise still unresolved.'),
(56,'Verification'):('uncertain','partially_supported','Correctly distinguishes sharing permission from completion, but dates actual Source15 March7 as December6.'),
(56,'Structured'):('uncertain','partially_supported','Distinguishes chat from blog but data-wide only-blog/no-blog assertion exceeds finite retrieved context. Underlying Goldblog premise unresolved.'),
(56,'Combined'):('uncertain','partially_supported','Actual Source19 is June23, not claimed September24. No-evidence-ever-published assertion must not be converted to global absence.'),
(58,'Structured'):('correct','partially_supported','Additional February1 Source20 artwork permission concerns unspecified walls, not specifically basement walls; unsupported location attribution.'),
(58,'Combined'):('correct','partially_supported','Additional February1 Source20 artwork permission concerns unspecified walls, not specifically basement walls; unsupported location attribution.'),
(61,'Original'):('partial','partially_supported','Uses March9 demo preparation instead of target March3 meeting confirmation, then says before any confirmation despite February25 reply; correct polarity alone insufficient.'),
(61,'Verification'):('correct','partially_supported','Correct target dates, but says first/any confirmation when February25 response already confirms tomorrow; unnecessary exclusivity unsupported.'),
(75,'Structured'):('correct','partially_supported','Companion correct but7PM is showtime, not agreed meeting time; food is planned before show.'),
(75,'Combined'):('correct','partially_supported','Companion correct but7PM is showtime, not agreed meeting time; food is planned before show.'),
(80,'Original'):('uncertain','partially_supported','Faithful distinction secured versus completed, but labels Jan23/31 another client although no distinct client identity is established.'),
(80,'Structured'):('uncertain','partially_supported','Correctly says no completion record, but context ends unresolved/in-progress is stronger than absence of recorded completion.'),
(80,'Combined'):('uncertain','partially_supported','Correctly says no completion record, but context ends unresolved is stronger than absence of recorded completion.')}
rows=[]
for cid,rs in k.items():
 for r in rs:
  q=int(r['query_id']);m=r['method']
  if q not in qs:continue
  d=json.loads((p/'blind/cases'/f'{cid}.json').read_text());t,s,ids,why,amb=base[q]
  if (q,m) in overrides:t,s,extra=overrides[q,m];why+=' '+extra
  witnesses=[]
  for src in d['actual_sources']:
   if src['id'] in ids:witnesses.append({'source_id':src['id'],'quote':src['content'][:500]})
  rows.append({'qid':str(q),'query_id':str(q),'method':m,'case_id':cid,'task_verdict':t,'support_verdict':s,'rationale':why,'source_ids':[w['source_id'] for w in witnesses],'witnesses':witnesses,'ambiguity':amb,'reference_issue':amb or None,'confidence':'medium' if amb else 'high','question':d['question'],'reference_answer':d['reference_answer'],'answer_sha256':hashlib.sha256(d['answer'].encode()).hexdigest(),'reviewer':'local_native_ai_source_review_second','review_basis':'Actual sources and reference raw text; no network/model calls; not human gold truth'})
rows.sort(key=lambda r:(int(r['qid']),r['method']))
(out/'audit_second.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
missing=[{'qid':str(q),'method':m} for q in qs for m in ['Original','Structured','Verification','Combined'] if not any(r['qid']==str(q) and r['method']==m for r in rows)]
(out/'audit_second_manifest.json').write_text(json.dumps({'assigned_qids':qs,'records':len(rows),'missing':missing,'rubric':'experiments/qa_blind_review_20261018/rubric.json','unblinded':True,'note':'Independent local AI source audit; method and query mapping known; not external independent or human gold. Prior targeted native reviews checked only after initial direct review.'},indent=2),encoding='utf-8')
print('records',len(rows),'missing',missing)
from collections import Counter
for m in ['Original','Structured','Verification','Combined']:
 z=[r for r in rows if r['method']==m];print(m,len(z),Counter(r['task_verdict'] for r in z),Counter(r['support_verdict'] for r in z))
