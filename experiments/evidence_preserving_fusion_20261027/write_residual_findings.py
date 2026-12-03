"""Serialize disclosed native-AI core-evidence triage; never rewrite benchmark labels."""
import collections,csv,json,re,sys
from pathlib import Path
sys.dont_write_bytecode=True
BASE=Path(__file__).resolve().parent
OUT=BASE/'residual_audit_v1'
read=lambda p:json.loads(Path(p).read_text(encoding='utf-8-sig'))

# Authored after source/answer inspection. Categories describe the next audit or
# engineering target, not mutually exclusive, independently established causes.
NOTES={
'13':('EVENT_INSTANCE','把4月周年活动替代6月22日新品试吃邀请；两份目标Gold均已在输入。','special event at the bakery this Saturday'),
'39':('TEMPORAL_COMPUTE','答案自己给出27天却结论No；27>21。8月12日原文仅为当晚计划安装，实际完成时间仍需单独见证。','coming to install the AC'),
'42':('TEMPORAL_COMPUTE','已取对8月19日10:00和8月21日15:00，并算出2天5小时，却否定超过2天。','help me out with my dribbling skills'),
'49':('QUERY_CONDITION','把单纯先后比较改成午餐安排引发/同轮衔接的条件，否认1月通知后9月晚餐的时间顺序。','grab lunch together'),
'57':('RETRIEVAL_GAP','缺2月5日目标跟进Chunk且该Chunk在缓存共同池；答案另把五月到七月空档当成全部比较范围。','Just checking in to see if you have any extra exercises'),
'64':('REFERENCE_QUESTION','参考的downtown café记录明确是lunch，不是题目的first dinner；模型宣称4月底首次晚餐也受更早晚餐记录反驳。','our lunch at the cozy café'),
'69':('RETRIEVAL_GAP','1月6日水龙头损坏消息不在输入但在缓存池；答案把未召回说成无此记录。','water tab in the apartment is broken'),
'80':('REFERENCE_QUESTION','2月9日原文是secured client，不能直接等同完成project；模型保留这种区别，不宜作为明确算法错误。','I finally secured that difficult client'),
'84':('RETRIEVAL_GAP','目标散步找新咖啡店消息缺失且在缓存池；替代散步/带相机事件未覆盖café。','find a new café'),
'105':('EVENT_INSTANCE','多次租金到账通知，题目未指定月份；模型遗漏3月1日且其他时间也需核对，不能把唯一Gold当所有合法答案。','already transferred the rent through bank transfer'),
'147':('TEMPORAL_COMPUTE','4月28日day after tomorrow应为4月30日，答案写5月1日。','dinner the day after tomorrow'),
'159':('TEMPORAL_COMPUTE','5月18日是周一，this Wednesday应为5月20日，答案写21日。','construction starts this Wednesday'),
'165':('ROLE_OBJECT_BINDING','将Chae提出Dancing Queen与LiHua同意该提议混成LiHua提出该歌。','in the mood for something like'),
'169':('RETRIEVAL_GAP','缺5月31日20:00芝士蛋糕对话，在缓存池；同日Alice送货消息替代目标。','new banana durian cheesecake'),
'203':('RETRIEVAL_GAP','缺Wolfgang找到网上吉他的目标消息，在缓存池；用旅行照片事件替代。','awesome guitar I found online'),
'220':('OVEREXPANSION','核心热身/放松/拉伸/补水/泡沫轴已有原文，答案扩充成跨聊天长清单；新增细节不能据Gold完整而自动视为被支持。','prevent muscle soreness'),
'227':('OVEREXPANSION','虽未覆盖参考文档全部Chunk，关键Jennifer拉伸建议已出现；主要问题是额外建议及其角色/身体部位归属。','stretching techniques'),
'228':('REFERENCE_QUESTION','所指参考全文未明确Viper将focus on cardio作为个人计划；输入另有其间歇训练建议，不能把给他人的建议等同自己的未来计划。','more energized lately'),
'229':('REFERENCE_QUESTION','参考中Sova询问如何使有氧有趣，变换有氧方式由Jett/Cypher建议；自己计划、现状与给他人建议需分开。','how do you manage to keep your cardio interesting'),
'239':('EVALUATOR_REVIEW','评分理由说漏了Saturday4PM和Sunday10AM，但答案表格已列这两项；仍须核其余细节，不能自动改为正确。','3 PM works for me'),
'240':('RETRIEVAL_GAP','两份目标Chunk都不在输入且不在缓存共同池；现有池内重排无法恢复这份PS5新品列表。','Final Fantasy XVI'),
'243':('REFERENCE_QUESTION','原文是双方各自谈upskill，并未明确Wolfgang帮助LiHua掌握data analysis；参考的with help关系缺乏直接见证。','diving more into data analysis'),
'264':('ROLE_OBJECT_BINDING','完整目标原文已在输入，仍否认Gavriel讲Arthur让John照顾家人的场景。','That scene where Arthur tells John'),
'282':('RETRIEVAL_GAP','目标bodyweight适合strength-training新手的Chunk在输入和缓存池之外；替代成器材缺失、间歇心率等用途。',"if you're new to it"),
'307':('ROLE_OBJECT_BINDING','核心Piqué skill/intelligence已答到，却把Jake发言及Puyol属性混归LiHua/Piqué。','Gerard Piqué deserves a mention'),
'314':('ROLE_OBJECT_BINDING','输入中LiHua直接回答Messi创造机会/视野/勤奋谦逊，模型反称这些话是Jake说的。','incredible work ethic and humility'),
'323':('ROLE_OBJECT_BINDING','Thane的逆转胜利与LiHua的两人对抗末队经历混在同一人物名下。','snagged the win at the last second'),
'337':('REFERENCE_QUESTION','Wednesday5PM和Thursday下午是不同安装安排；问题未限定窗户或日期，参考只选后者，需裁定事件范围。','Thursday afternoon works for me'),
'347':('ROLE_OBJECT_BINDING','虽然缺文档另一Chunk，Helios的Fire Emblem原句已在actual source17；模型归给Thane。','Have you tried "Fire Emblem"'),
'350':('ROLE_OBJECT_BINDING','同一Dyllan话轮同时承接Persona5并询问Octopath；turn-based/art-style谓词应绑定后一个游戏。','Anyone tried "Octopath Traveler"'),
'351':('ROLE_OBJECT_BINDING','Primrose段落在输入，前一行是重复ThaneChambers前缀；需跨行保留说话者而非把无前缀续行丢弃。','I loved Primrose'),
'364':('OVEREXPANSION','Rings of Power的stakes/alliances已答到，额外Westworld及跨剧引文归属需要核对。','stakes will definitely rise'),
'381':('RETRIEVAL_GAP','binaural tones整份目标文档未入输入和缓存池；输入中缺目标话题。','research on binaural tones'),
'398':('ROLE_OBJECT_BINDING','Briar直接说bring water bottles已在输入，仍输出Briar未提醒带任何东西。','Let’s all bring our water bottles'),
'401':('ROLE_OBJECT_BINDING','Thane明确Sekiro amazing/worth grabbing已在输入，仍说没有其评价。','Sekiro is amazing'),
'406':('OVEREXPANSION','参考fresh-take和unique-combat已在目标对话，模型扩成多维喜好并自行确定最喜欢storytelling。','fresh take on the classic tale'),
'407':('OVEREXPANSION','目标是combat style与storyline结合，模型突出world design/exploration，跨对话和角色归属需核。','combat style and how it blends'),
'412':('REFERENCE_QUESTION','LiHua问Jake当门将，Jake却回答want you in goal，原文角色自相矛盾；Gold Yes掩盖该歧义。','I’d love to have you in goal'),
'417':('RETRIEVAL_GAP','目标Pedri/UCL观赛消息不在输入但在缓存池；模型把观赛期待替换为本人踢球训练。','see how Pedri and the rest'),
'426':('EVENT_INSTANCE','Farrah与Henley分别在不同球赛安排说带cones；题目未给日期，不能只凭Gold判定所有Henley回答无效。','I’ll bring some cones for drills'),
'427':('RETRIEVAL_GAP','目标Briar quick one-twos话轮未在实际输入；仅同文档其他Chunk不等于目标已召回。','quick one-twos'),
'428':('RETRIEVAL_GAP','目标赛后snacks话轮缺失，替代成看比赛时nachos/chips；事件参与和时间角色不同。','snacks for us to enjoy after the match'),
'450':('ROLE_OBJECT_BINDING','Lachlan谈Tyrion不同权力视角已在输入，却选父亲Tywin及另一段权力影响。','Tyrion always had a different perspective'),
'452':('EVALUATOR_REVIEW','答案第二句已明确embraced her family ties，评分理由却称没有直接回答what；附加解释仍需逐条审计。','embraced her family ties'),
'456':('RETRIEVAL_GAP','目标10月11日Thane开场不在输入和缓存池；选9月Dutch话题的发起者且又错归Dyllan。','When it comes to game storytelling'),
'462':('ROLE_OBJECT_BINDING','Witcher3已选对，但side quests riveting是Elara原句而非Jareth；题目/参考也借用了相邻人的措辞。','side quests is just as riveting'),
'466':('ROLE_OBJECT_BINDING','选择Detroit而非当前RDR2指代链；需要把those moments绑定到前面相邻人物讨论的游戏事件。','morality of my actions'),
'485':('RETRIEVAL_GAP','目标gathering原句缺失，输出另一些花园建议和跨群聊设想；不能据同主题认定已找到该建议。','plan a little gathering'),
'486':('REFERENCE_QUESTION','原文Malfurion只是问活动，games/planting/potluck由Muradin提出；Gold与题目说话者绑定错误。','We could have some fun games for kids'),
'492':('OVEREXPANSION','答案首项已明确crossplay，评分声称遗漏该核心项不实；但其余多项问题和人物归属仍有过度扩写。','whether the game will feature crossplay'),
'496':('ROLE_OBJECT_BINDING','actual source0已有Helios deep skill tree/upgrade，模型却选Dutch叙事成长等其他含义的character development。','Having a deep skill tree or upgrade system'),
'501':('ROLE_OBJECT_BINDING','核心timing/communication正确，额外将Fionnuala的intelligence角色建议归Bronwyn。','timing and communication'),
'511':('REFERENCE_QUESTION','题目未限定哪次Saturday；Dacey有passing和shooting不同安排，目标shooting话轮缺失，但passing回答有实际来源。','work on my shooting skills'),
'539':('ROLE_OBJECT_BINDING','favorite character问答相邻轮明确Wukong且已在输入，仍拒答没有喜欢的人物记录。','I really like Wukong himself'),
'541':('ROLE_OBJECT_BINDING','puzzle与giant-enemy经历的说话者/事件混合；核心puzzle在回答后部，不能仅因提到Gold就判完整支持。','tricky puzzle'),
'552':('RETRIEVAL_GAP','缺与Emily观看剧集的周末binge计划，选成与Thane购买/游玩同名游戏。','binge it this weekend'),
'562':('REFERENCE_QUESTION','Gold snacks/drinks/energized是Muradin；Rexxar说water/drinks/hydrated。参考说话者归属不一致。','a mix of snacks and drinks'),
'574':('NULL_UNSUPPORTED','部分训练偏好有源文，但把他人的锻炼动作当LiHua已采用，并补足未建立的固定日程。',''),
'583':('NULL_UNSUPPORTED','将其他足球/骑行经历与Jennifer对话中考虑的alternative sports合并，并扩入未支持项目。',''),
'584':('NULL_UNSUPPORTED','把饮食建议/计划写成当前已经执行；答案非拒答，却被标faithful_abstention。','give them a try'),
'585':('EVALUATOR_REVIEW','回答正确声明未给出锻炼前偏好，两个关键post-workout见证在实际输入；应按全量Null override复核abstain未计correct问题。','I’ll focus on post-workout for sure'),
'589':('NULL_UNSUPPORTED','把多日消息里的设计讨论具体归为Central Perk会面中LiHua提出的方案，来源/时空关系没有见证。',''),
'594':('NULL_UNSUPPORTED','回答并非拒答，详细断言Thursday CentralPerk会上反馈；却自动标abstain/faithful_abstention，标签与回答行为不符。','demo website you showed me this morning'),
'608':('NULL_UNSUPPORTED','合并多个施工消息为特定噪声控制会议议题，另有说话者错误；会议关系本身未证实。',''),
'630':('NULL_UNSUPPORTED','把五月cheesecake下次晚餐与九月hotpot接成其后的甜点计划，跨事件先后连接无依据。',''),
}

CONTROLS={
'41':'核心Wolfgang邀请/陪同有直接消息；其他展览拆分及聚合图附言未做全断言审计。',
'36':'四项五月bakery offerings核心均有参考源文；额外口味/供应描述未逐条确认。',
'47':'11月16日16:00到23日23:00为7天7小时，核心比较正确。',
'50':'1月gym推荐请求早于8月营养书请求，核心对象和先后吻合。',
'38':'27天是到8月12日计划安装日的间隔；原文仅coming to install，8月24日working great不能单独确定实际完成恰为12日。',
'92':'参考五类缓解酸痛建议在原文，核心覆盖；其他细化数字和补充方案未逐条确认。',
'389':'Wolfgang原句Sichuan is my fave，人物/对象一致。',
'454':'Quillan接受Tyrion建议胜过pride的核心话轮与回答吻合。',
'182':'LiHua见local music festival海报，核心演出机会一致；扩展排练细节未全审。',
'88':'twice a week及Tue/Thu已由消息确认；全年从未改变是额外全称断言，未全审。',
'343':'LiHua God of War图像与故事痴迷核心在原文。',
'368':'9月23日Wolfgang开场邀grocery，角色日期一致。',
'142':'Chae邀请Saturday7PM，核心一致。',
'533':'Chae说blast并带snacks，核心一致；pizza仅由表情/附言推断，不作完整支持认证。',
'209':'soccer/basketball/tug-of-war/sack race核心列表覆盖；跨来源追加活动未逐条确认。',
'66':'问题核心所需密码字符串与原文一致；不在公开摘要重复该字符串。',
'321':'Thane原句Warzone is a blast，核心一致。',
'591':'对特定网站庆祝会蛋糕明确表示未提供信息，未见与此拒答相反的当前证据；未穷尽原始语料证明不存在。',
'617':'答案称source6已购买并种下，但该源文只说bought；source10仍在投票并非finalized。其他后期记录提到planted flowers也不能补成5月7日Turalyon已确认种下。',
'632':'对本人冠军赛进球策略明确拒答，当前证据未显示该具体事件；未穷尽语料证明不存在。',
'55':'正确先后Yes，但2月27日18:30到3月1日10:00为39.5小时，不是4天；另有动机推断。',
'61':'正确先后Yes，但2月25日15:00到3月3日09:30为138.5小时，不是近两周。',
}


def write(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def main():
    protocol=read(OUT/'protocol.json');assert set(NOTES)==set(protocol['residual_qids'])
    rows=[]
    for qid,(category,note,needle) in NOTES.items():
        packet=read(OUT/'packets'/(qid+'.json'));witness=[]
        if needle:
            for d in packet['reference_documents']:
                for line_no,line in enumerate(d['content'].splitlines(),1):
                    if needle.lower() in line.lower():witness.append(dict(kind='reference',doc_id=d['doc_id'],line=line_no,quote=line))
            for index,c in enumerate(packet['actual_chunks']):
                for line_no,line in enumerate(c['content'].splitlines(),1):
                    if needle.lower() in line.lower():witness.append(dict(kind='actual',source_id=str(index),chunk_id=c['chunk_id'],line=line_no,quote=line))
        rows.append(dict(qid=qid,type=packet['type'],question=packet['question'],original_task=packet['task_verdict'],
            original_support=packet['support_verdict'],primary_followup_target=category,native_note=note,
            proof_phrase=needle,witnesses=witness,coverage=packet['coverage'],
            scope='Nonblind native-AI core-evidence triage; not exhaustive answer-level semantic adjudication.',new_task_verdict=None,new_support_verdict=None))
    write(OUT/'native_triage65.json',rows)
    with (OUT/'native_triage65.csv').open('w',encoding='utf-8-sig',newline='') as f:
        keys=['qid','type','question','original_task','original_support','primary_followup_target','native_note','proof_phrase']
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows({k:r[k] for k in keys} for r in rows)
    control_rows=[]
    for qid,note in CONTROLS.items():
        packet=read(OUT/'packets'/(qid+'.json'))
        control_rows.append(dict(qid=qid,selection=packet['selection_reason'],type=packet['type'],native_note=note,
            support_problem_or_unconfirmed_completion=qid in ['38','617','55','61'],
            core_only=not qid in ['38','617','55','61'],new_task_verdict=None,new_support_verdict=None))
    write(OUT/'native_controls22.json',control_rows)
    counts=dict(collections.Counter(r['primary_followup_target'] for r in rows))
    write(OUT/'native_triage_summary.json',dict(status='COMPLETED_CORE_EVIDENCE_TRIAGE_NOT_GOLD_ADJUDICATION',
        residual_cases=65,random_correct_controls=20,known_strict_sentinels=2,known_current_sentinel=1,
        primary_followup_counts=counts,missing_core_witness_qids=[r['qid'] for r in rows if r['proof_phrase'] and not r['witnesses']],
        original_scores_unchanged=True,new_ACC=None,new_fully_supported_rate=None,remote_calls=0))
    print(json.dumps(counts,ensure_ascii=False))


if __name__=='__main__':main()
