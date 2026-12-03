"""Offline, source-preserving H1 screen and H3 candidate inspection.

No API calls, no raw/index writes. Labels are agent screens, never human truth.
Run from repository root: python experiments/motivation_audit/natural_audit.py
"""
from __future__ import annotations
import csv
import gzip
import hashlib
import json
import random
import re
from collections import Counter
from pathlib import Path
import networkx as nx

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
INDEX = ROOT / "LiHua-World-bge-m3"
RAW = ROOT / "dataset/LiHua-World/data/LiHua-World"
SEP = "<SEP>"
SEED = 20261015

# Semantic decisions made after inspecting all sampled descriptions and source
# texts. These are disclosed single-agent judgments, not a lexical classifier
# and not a manually annotated gold benchmark.
NOTES = [
    "原文 LiHua 给出 cafe 工作时间及下午安装偏好，支持参与安排对话。",
    "RexxarRemar 明说 key to plant at the right time，支持该意见归属。",
    "端点 WOLHUA 不在完整原文中；原文 oatmeal 发言者明确为 WolfgangSchulz。节点 UNKNOWN，属于错误端点命名/实体碎片候选；描述本身的 oatmeal 内容正确。",
    "AdamSmith 明说 continue sharing thoughts on the garden，支持参与头脑风暴。",
    "Wolfgang 明说发现安静咖啡店，并给名 Across the Stars 和周六邀约。",
    "Jennifer 提及 break，LiHua 约定在家锻炼并说 see you next year，支持假日停课语境。",
    "原文在 Tuesdays and Thursdays strength training 后加 flexibility，支持例程组成。",
    "Hailey 询问本周配送反馈、LiHua 期待 next delivery，合理支持持续配送；weekly 不应外推为每周仅一次。",
    "LiHua 原话 movie or just hang out at a cafe，支持建议而非已发生会面。",
    "LiHua 原话 chocolate and caramel next time，支持未来产品建议。",
    "LiHua 原话 7 PM works for me; Food first，支持约定电影时间与先吃饭。",
    "消息 Time 20260323_08:00 且明确 today at 8am，支持该次配送时间。",
    "Adam 明说 air-conditioner stuffs we talked about last time，LiHua 继续询问尺寸，支持先前对话指代。",
    "Wolfgang 明说 new software project pushing me to my limits，支持项目压力。",
    "LiHua 明说 love to join / let me know when set up，支持有意加入而非已入群。",
    "LiHua 明说 focusing on work and fitness，支持健身活动关联。",
    "Jennifer 提出 plank challenge 并指导呼吸姿势，LiHua 接受，支持训练关系。",
    "水龙头维修安排明说 plumber tomorrow 10 AM，LiHua will be ready，支持预定服务。",
    "Jennifer 直接给出 warm up, cool down, stretching, hydration, foam rolling 建议；只审计聊天中建议归属，不验证医学正确性。",
    "Farrah 原话 Make sure to stretch before we start；其他参与者明确 Saturday soccer，支持准备活动。",
    "Jake 与 Farrah 均表达期待同一 Saturday soccer；这是共同参与的合理关系，不能因共现判错。",
    "LiHua 明说当日 bakery visit / pastry，Hailey 回应并讨论未来产品，合理支持店主接待语境；不证明亲自在场服务。",
    "Time 明确 20260523_14:00，首句说话人 Wolfgang，支持消息发起时间。",
    "LiHua 明说 just read it / Learned a lot，并讨论 sleep recovery，支持阅读与认可。",
    "Wolfgang 明确回复 breakfast prompt 并列举食物与 smoothie 配方，支持分享偏好。",
    "Wolfgang 接受 LiHua 邀请并说 Can't wait for movie night，支持计划参加；不把它当作已发生事实。",
    "LiHua 明说 maybe ... BBQ sauce，描述保留 considers，支持考虑选项。",
    "原文围绕 playground 提案，Adam 说 meeting to discuss everything，支持会议主题。",
    "garden 与 brainstorming 是讨论主题关联，原文不提供独立实体间新事实；合理语义关联 B。",
    "核心 smoothie 配方分享有直接支持；her 代词性别在该 source 无支持，记录为附带属性不确定，不将核心关联强判 C。",
    "配送后的对话仅表达愿意听 new recipes；将其称 recipe sharing conversation 是话题关联，不意味着已经分享配方。",
    "Jake 明说 Saturday afternoon / hit the field / around 3 PM，支持地点与练习安排。",
    "Jennifer 明说 session on Thursday，LiHua 同意恢复强度，支持计划参加。",
    "LiHua 明说 not sure yet, maybe a good acoustic，描述保留 considering，支持不确定购买意向。",
    "Time 明确 20260824_19:00，Adam 首句发起 air-conditioner 询问，支持时间归属。",
    "LiHua 明说 working from cafe due to noise，前文 renovations outside，合理支持装修影响工作地点。",
    "同一 chunk 的 Chae 发言支持期待 kids/community day，末尾明确 tree planting，合理支持活动关联。",
    "LiHua 明说 eye soreness after long gaming sessions / feeling it lately，支持所述体验。",
    "Time 明确 20260805_16:00，LiHua 首句摄影展提醒，支持晚间安排消息时间。",
    "原文只说期待周四见最终网站并给反馈，尚未实际反馈；providing 可能是角色泛化，也可能丢失未来时态，D 待人工确认，不计明确错误。",
    "chunk 首字 xarRemar 是切块截断；完整 full_doc 中相同发言人为 RexxarRemar。独立实体 XARREMAR 为切块造成的实体碎片，局部发言内容有支持但实体身份错误候选。",
    "Time 明确 20260531_08:01，Alice 发送配送通知，支持。",
    "Jennifer 回答 protein intake 问题，解释总蛋白与补充粉差别，支持咨询建议归属；不验证营养建议正确性。",
    "Adam 原话 as we agreed yesterday，支持昨日已有约定，不外推具体约定原文。",
    "Hailey 明说 our 20% off bread promo has started again，支持推广关系。",
    "Yuriko 发出 Thursday 9am Central Perk reminder，合理支持组织/协调，未认定唯一组织者。",
    "LiHua 明说 Can't wait / looking forward / ready to push further，支持期待下次训练。",
    "Adam 明说 Keep making great music，支持鼓励音乐爱好。",
    "Adam 原话 reminder ... potluck dinner at 6 PM，支持提醒与参与组织语境。",
    "LiHua 明说 looking forward to discussing homepage updates，支持参与规划。",
]
LABELS = {2: ("C", "unsupported_endpoint_name"), 28: ("B", "topic_association"),
          29: ("D", "unsupported_incidental_gender"), 30: ("B", "discourse_association"),
          39: ("D", "future_role_vs_present_assertion"), 40: ("C", "chunk_boundary_entity_fragment")}

# Fixed after inspecting complete source texts of 20 edges present in the real
# last_paths of early available clean traces (query 0/1). Selection is disclosed
# and deliberately favors short, source-reviewable edges, never a random rate.
PATH_SPECS = [
    ('"20260307_15:00"', '"WOLFGANGSCHULZ"', "A", "none_identified", "Time 与首句 Wolfgang concert/dinner 邀请直接支持对话时间关联。"),
    ('"20260307_15:00"', '"LIHUA"', "A", "none_identified", "Time 与 LiHua 对 dinner/concert 的接受回复支持该消息时间关联。"),
    ('"ADAMSMITH"', '"MAINTENANCE"', "A", "none_identified", "Adam 直接通知次日 2pm-3pm maintenance power outage，支持通知关系。"),
    ('"LI HUA"', '"MUSIC"', "B", "generalized_interest", "LiHua 明说 enjoy guitar practice；broader passion/artistic expression 是合理兴趣概括，非新的具体事实。"),
    ('AIR-CONDITIONER INSTALLATION', 'LI HUA', "D", "unsupported_incidental_gender", "安装协调关系有直接支持，her 性别代词在该来源无依据；与初样同标准记 D 附带属性待复核。"),
    ('JENNIFERMOORE', 'WORKOUTS', "A", "none_identified", "Jennifer 明确回答 workout 前后补蛋白问题，支持建议归属；不验证营养建议正确性。"),
    ('"BURGER"', '"COZY CAFÉ"', "A", "none_identified", "LiHua 在约定 café 午餐对话中考虑 burger，描述保留 might，不声称已点单。"),
    ('"INPUT"', '"MAINTENANCE WORK"', "A", "none_identified", "LiHua 提出避开早晨的维护时段偏好，Adam 确认记录，支持意见主题。"),
    ('ADAMSMITH', 'AIR-CONDITIONER INSTALLATION', "A", "none_identified", "Adam 明说与 contractor 谈妥细节并协调 availability，支持组织安装。"),
    ('"ALICE"', '"HIGH-PROTEIN BREAD LAUNCH"', "A", "none_identified", "Hailey 明说 next week available、usual order when Alice comes Monday，支持计划配送而非已交付。"),
    ('"SHOW"', '"VIEWERS"', "B", "opinion_generalization", "Kieran 以 I think 描述 viewers 对友情主题共鸣；图边为主题/观众语义概括，不能当成实测观众调查事实。"),
    ('"20260415_08:08"', '"BREAD DELIVERY"', "A", "none_identified", "Time 和 Alice 已送达通知直接支持通知时间；不将通知时刻等同实际送达精确时刻。"),
    ('"20260809_12:00"', '"AIR CONDITIONER INSTALLATION"', "A", "none_identified", "消息 Time 明确，内容讨论 Wednesday next week 的将来安装，描述保留 future。"),
    ('"AFTER-WORK STARBUCKS MEETUP"', '"SWEET TREAT"', "A", "none_identified", "Wolfgang 提议 Starbucks 新 Frappuccino，LiHua 明说 could use sweet treat 并接受6:30，支持计划消费甜饮。"),
    ('"ALICE"', '"LI HUA\'S PLACE"', "A", "none_identified", "LiHua 请求 Monday 8am送到 my place，Hailey 确认 Alice will take care；按计划配送解读有支持。"),
    ('"BREAD DELIVERY"', '"THIS WEEK"', "A", "none_identified", "Hailey 问 this week 配送，LiHua 明说 amazing/as usual/loved freshness，支持当周反馈。"),
    ('"BURGER PLACE"', '"MOVIE NIGHT"', "A", "none_identified", "原文明确 catch 7PM show / food first / burger place near cinema，支持预定先餐后电影。"),
    ('"CINEMA"', '"MOVIE NIGHT"', "A", "none_identified", "7PM show 和 burger place near cinema 合理支持影院电影之夜；不推断实际到场。"),
    ('"COZY CAFÉ"', '"SANDWICH"', "A", "none_identified", "Wolfgang 在 café 午餐安排中说 maybe sandwich，关系描述保留 might。"),
    ('"COZY CAFÉ"', '"SOUP"', "A", "none_identified", "Wolfgang 在 café 午餐安排中说 maybe soup，关系描述保留 might。"),
]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def key(u, v):
    return tuple(sorted((u, v)))


def main():
    graph_path = INDEX / "graph_chunk_entity_relation.graphml"
    chunks_path = INDEX / "kv_store_text_chunks.json"
    docs_path = INDEX / "kv_store_full_docs.json"
    before = {str(p.relative_to(ROOT)): sha(p) for p in (graph_path, chunks_path, docs_path)}
    graph = nx.read_graphml(graph_path)
    chunks, docs = read_json(chunks_path), read_json(docs_path)
    raw_files = sorted(RAW.rglob("*.txt"))
    raw_by_content = {p.read_text(encoding="utf-8-sig").strip(): str(p.relative_to(ROOT)) for p in raw_files}
    eligible = [(u, v, a) for u, v, a in graph.edges(data=True)
                if len(a["source_id"].split(SEP)) == 1
                and len(chunks.get(a["source_id"], {}).get("content", "")) < 1000]
    random.Random(SEED).shuffle(eligible)
    assert len(NOTES) == 50
    rows = []
    for i, (u, v, attrs) in enumerate(eligible[:50]):
        label, error_type = LABELS.get(i, ("A", "none_identified"))
        rows.append((u, v, attrs, label, error_type, NOTES[i], "seeded_short_source_sample"))
    extra_specs = [
        ('"YURIKOYAMAMOTO"', '"GROOVE ALLIANCE"', "C", "unsupported_speaker_acknowledgement",
         "完整原文只有 LiHua 提议 Groove Alliance；Yuriko 随后提议 Harmony Bandits，未表示认可 Groove Alliance。描述明确 acknowledged 的特定发言行为没有原文支持；不因同场聊天本身判错。"),
        ('"WOLFGANGSCHULZ"', '"HOT POT DINNER"', "A", "none_identified",
         "Wolfgang 明确接受 LiHua 当日晚餐邀约并确定 7pm 与饮料，支持计划参与。"),
        ('"ROLLING IN THE DEEP"', '"PRACTICE"', "A", "none_identified",
         "原文明确群体同意练 Rolling in the Deep 并定周日；支持预定歌曲排练。"),
        ('"DINNER"', '"CONCERT"', "A", "none_identified",
         "同条消息提醒今晚 concert 并约 5 点 dinner，LiHua 接受，合理支持同日晚先餐后演出。"),
        ('"SATURDAY SOCCER PRACTICE"', '"GREAT OUTING"', "B", "event_label_association",
         "great outing 是对同一周六练球活动的泛化描述，属合理语义关联，不是额外事实关系。"),
    ]
    for u, v, label, err, note in extra_specs:
        assert graph.has_edge(u, v), (u, v)
        rows.append((u, v, dict(graph.edges[u, v]), label, err, note, "purposive_semantic_case"))
    for u, v, label, err, note in PATH_SPECS:
        assert graph.has_edge(u, v), (u, v)
        rows.append((u, v, dict(graph.edges[u, v]), label, err, note, "mapped_path_prioritized_queries_0_1"))

    trace_path = OUT / "clean_used_edges.json"
    used = read_json(trace_path) if trace_path.exists() else None
    # Adapter accepts either list records or a JSON object whose keys are
    # JSON-encoded endpoint lists. Never infer usage from mere graph existence.
    used_counts = {}
    if isinstance(used, list):
        for r in used:
            if isinstance(r, dict):
                endpoints = r.get("edge", r.get("endpoints"))
                if endpoints is None and "source" in r and "target" in r:
                    endpoints = [r["source"], r["target"]]
                if endpoints is None and "src_id" in r and "tgt_id" in r:
                    endpoints = [r["src_id"], r["tgt_id"]]
                if endpoints:
                    used_counts[key(*endpoints)] = r
    elif isinstance(used, dict):
        for k, value in used.items():
            try:
                endpoints = json.loads(k)
                if isinstance(endpoints, list) and len(endpoints) == 2:
                    used_counts[key(*endpoints)] = value
            except (ValueError, TypeError):
                pass

    trace_by_query = {}
    for p in sorted((OUT / "traces/clean").glob("*.json.gz")):
        with gzip.open(p, "rt", encoding="utf-8") as f:
            trace_by_query[p.name.removesuffix(".json.gz")] = json.load(f)

    def path_contains(path, edge):
        return any(key(a, b) == edge for a, b in zip(path, path[1:])) if isinstance(path, list) else False

    audit = []
    for i, (u, v, attrs, label, err, note, sample) in enumerate(rows):
        source_records = []
        for sid in attrs["source_id"].split(SEP):
            chunk = chunks.get(sid)
            did = chunk.get("full_doc_id") if chunk else None
            full = docs.get(did, {}).get("content")
            source_records.append({"source_id": sid, "chunk": chunk,
                                   "full_doc_id": did, "full_doc_content": full,
                                   "raw_file": raw_by_content.get(full.strip()) if full else None})
        edge = key(u, v)
        candidate_ids, mapped_ids, source_selected_ids = [], [], []
        for qid, trace in trace_by_query.items():
            if any(path_contains(rec[0], edge) for item in trace.get("scored_paths", {}).values()
                   for rec in item.get("Path", []) if isinstance(rec, list) and rec):
                candidate_ids.append(qid)
            if any(path_contains(path, edge) for path in trace.get("last_paths", {}).values()):
                mapped_ids.append(qid)
            if set(attrs["source_id"].split(SEP)) & set(trace.get("selected_chunk_ids", [])):
                source_selected_ids.append(qid)
        audit.append({"audit_id": f"edge-{i:03d}", "source_entity": u, "target_entity": v,
                      "relationship_description": attrs.get("description"),
                      "edge_attributes_json": json.dumps(attrs, ensure_ascii=False),
                      "source_id": attrs["source_id"],
                      "source_original_text_json": json.dumps(source_records, ensure_ascii=False),
                      "category": label, "error_type": err, "rationale": note,
                      "review_status": "single_agent_screen_requires_human_review",
                      "human_gold_label": "N/A", "sampling_stratum": sample,
                      "retrieval_path_usage": json.dumps(used_counts.get(key(u, v)), ensure_ascii=False)
                           if used is not None else "N/A_pending_trace",
                      "candidate_path_query_ids": json.dumps(candidate_ids),
                      "mapped_last_path_query_ids": json.dumps(mapped_ids),
                      "source_chunk_selected_query_ids": json.dumps(source_selected_ids),
                      "selected_context_pollution": "N/A_not_established_by_edge_usage"})
    with (OUT / "03_natural_graph_errors.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(audit[0]))
        writer.writeheader()
        writer.writerows(audit)

    patterns = {
        "explicit_reschedule": r"reschedul|instead of|change.*schedule|push our session",
        "negation_or_exclusion": r"\bnever\b|\bnot\b|\bno rehearsals\b|\bcan.t\b",
        "uncertainty_or_proposal": r"\bmaybe\b|\bperhaps\b|\bnot sure\b|\bhow about\b",
        "explicit_correction": r"\bcorrection\b|\bI was wrong\b|\bthat.s incorrect\b",
    }
    scan = {}
    for name, pat in patterns.items():
        hits = []
        for p in raw_files:
            for n, line in enumerate(p.read_text(encoding="utf-8-sig").splitlines(), 1):
                if re.search(pat, line, flags=re.I):
                    hits.append({"file": str(p.relative_to(ROOT)), "line": n, "text": line})
        scan[name] = {"matching_lines": len(hits), "matching_documents": len({h["file"] for h in hits}), "hits": hits}

    def raw_record(stem):
        matches = list(RAW.rglob(stem + ".txt"))
        assert len(matches) == 1, (stem, matches)
        p = matches[0]
        return {"file": str(p.relative_to(ROOT)), "content": p.read_text(encoding="utf-8-sig")}

    cases = [
        {"id": "natural-01", "classification": "normal_schedule_update", "query_ids": [3, 8],
         "reason": "周二周四一般安排与 2/11 因工作将下一次周四改到周五，原文明确协商并接受；属于更新。",
         "sources": [raw_record("20260204_1500"), raw_record("20260211_1900")]},
        {"id": "natural-02", "classification": "normal_schedule_update", "query_ids": [],
         "reason": "6/15 明确将次日同一训练从 10:00 推至 10:30，双方接受，不能把旧时间与新时间当作同时有效的矛盾。",
         "sources": [raw_record("20260615_0900")]},
        {"id": "natural-03", "classification": "normal_schedule_exception", "query_ids": [9],
         "reason": "Wolfgang 因需要休息取消本周 jam、约 next Sunday；与一般周日安排不矛盾。",
         "sources": [raw_record("20260416_2100")]},
        {"id": "natural-04", "classification": "opinion_or_interest_evolution", "query_ids": [],
         "reason": "同一对话 Sage 初说 not really into yoga，后认可 mental reset 并期待集体进步；表达兴趣/态度变化，不是同时间客观事实互斥。",
         "sources": [raw_record("20260513_0900")]},
        {"id": "natural-05", "classification": "ambiguous_schedule_inconsistency", "query_ids": [27, 28, 74, 75],
         "reason": "1/21 约次日 7 PM 电影且先吃饭；1/22 说 dinner at 7 又约 6:30 先吃再看。存在安排不一致，但后文可能更新/口误，未明确给出最终电影时间，不能确认为同时有效事实冲突。",
         "sources": [raw_record("20260121_1300"), raw_record("20260122_1700")]},
        {"id": "natural-06", "classification": "ambiguous_recurring_schedule_exception", "query_ids": [32],
         "reason": "3/29 表示 Alice 周一周五 8am 送；后续已建图 4/8 08:38 消息通知已送达，日期非周一周五。未说只在两日送、未给通知与送达同刻的保证，不能排除额外配送/延迟通知。",
         "sources": [raw_record("20260329_1300"), {"source_id": "chunk-f57298202266dbfe577b789cecb111a4", "content": chunks["chunk-f57298202266dbfe577b789cecb111a4"]["content"]}]},
    ]
    fixture_original = raw_record("20260211_1900")
    # A fixture only: no new document is inserted and no model sees this text.
    fixture_wrong = fixture_original["content"].replace("Friday", "Saturday")
    assert fixture_wrong != fixture_original["content"]
    fixture = {
        "label": "CONTROLLED_CONFLICT_FIXTURE_NOT_INDEXED_NOT_EVALUATED",
        "query_ids": [3, 8],
        "scope": "same message timestamp 20260211_19:00, same LiHua/Jennifer training reschedule and unchanged 10:00 am; exclusive replacement weekday Friday/Saturday",
        "original": fixture_original,
        "contradictory_record": fixture_wrong,
        "negative_control": fixture_original["content"].replace("20260211_19:00", "20260218_19:00").replace("Friday", "Saturday"),
        "negative_control_scope": "a separately dated training reschedule one week later; it must carry an explicit distinct event id before indexing",
        "arms": {"A": "retain original + add labeled contradictory record",
                 "B": "replace original with contradictory record; knowledge-error robustness, not multi-source conflict",
                 "C": "retain original + separately dated/event-id negative-control record"},
        "executed": False,
        "metrics": {"evidence_recall": "N/A", "answer_F1": "N/A", "wrong_evidence_in_context": "N/A", "conflict_recognition": "N/A"},
        "cost_estimate": {"numeric_currency": "N/A_unknown_current_provider_rates",
                          "model_call_count": "本节冲突实验实际调用0次。按当前entity_extract_max_gleaning=1，每516个既有Chunk通常需初抽取+一次补抽取，基准至少1032次抽取请求；新增Chunk、摘要合并与重试另计。3处理臂×3种子若全部重建，至少9288次抽取，加594次查询解析和594次答案生成，共至少10476次请求；本地embedding另计但不调用远端。可复用已记录抽取或做独立小语料pilot降低成本，但必须标明与完整索引的范围差异。此为执行前预算下界，不是实测用量，也不是货币报价。",
                          "recommendation": "pilot 1 case / 3 arms / 1 seed, build independent text+vector+graph indexes; request budget approval before paid rebuild"}}
    findings = {"method": "offline source-preserving deterministic sampling + disclosed agent semantic review + lexical conflict candidate scan",
                "seed": SEED, "graph_nodes": graph.number_of_nodes(), "graph_edges": graph.number_of_edges(),
                "short_source_single_edge_eligible": len(eligible), "audit_count": len(audit),
                "sampling": {"random_stratum": "50 shuffled edges with exactly one source chunk and source chunk <1000 Python characters; fixed seed 20261015, eligible 800 in the frozen index",
                             "purposive_stratum": "5 inspected semantic cases; enriched for potential problems",
                             "path_priority_stratum": "20 edges actually present in last_paths of early available queries 0/1, selected by descending path occurrences then endpoint key among as-yet unaudited single-source edges <1100 characters; fixed reviewed list retained for final full-trace linkage",
                             "representativeness": "not representative of all edges, multi-source edges, all query paths or full-corpus error prevalence",
                             "label_provenance": "single Codex agent inspected description and complete stored source, checking full_doc where chunk truncation mattered; human adjudication not performed"},
                "categories": dict(Counter(r["category"] for r in audit)),
                "class_C_are": "agent-screened candidates requiring human review; not validated natural error prevalence",
                "class_C_cases": [r for r in audit if r["category"] == "C"],
                "path_trace_loaded": trace_path.exists(), "parsed_used_edge_count": len(used_counts),
                "per_query_traces_loaded": len(trace_by_query),
                "sample_edges_in_candidate_paths": sum(bool(json.loads(r["candidate_path_query_ids"])) for r in audit),
                "sample_edges_in_mapped_last_paths": sum(bool(json.loads(r["mapped_last_path_query_ids"])) for r in audit),
                "raw_documents_scanned": len(raw_files), "conflict_scan": scan,
                "conflict_candidates_reviewed": cases, "confirmed_simultaneously_valid_contradictions_in_reviewed_cases": 0,
                "no_conflict_claim_scope": "not an exhaustive fact-level contradiction annotation; lexical scan plus six purposive cases cannot establish absence across corpus",
                "H1_status": "Inconclusive: natural unsupported/malformed edge candidates exist, downstream influence requires actual path/context evidence",
                "H3_status": "Inconclusive: no verified natural same-scope contradiction in reviewed candidates and controlled retrieval/generation not executed",
                "controlled_conflict_fixture": fixture, "input_sha256": before}
    after = {str(p.relative_to(ROOT)): sha(p) for p in (graph_path, chunks_path, docs_path)}
    assert before == after, "Original index changed during audit; investigate concurrent changes."
    findings["original_index_unchanged_during_run"] = True
    (OUT / "natural_findings.json").write_text(json.dumps(findings, ensure_ascii=False, indent=2), encoding="utf-8")
    write_report(findings)
    print(json.dumps({k: findings[k] for k in ("audit_count", "categories", "raw_documents_scanned", "path_trace_loaded", "parsed_used_edge_count", "original_index_unchanged_during_run")}, ensure_ascii=False))


def write_report(f):
    lines = ["# H3 原始语料冲突核查与受控实验设计", "", "## Material Passport", "",
             "- 数据：本地 LiHua-World 原文与既有完整索引；不使用旧 research 的结论作为新实验结果。",
             "- 方法：离线词面候选扫描 + 六组语境复核；单个 Codex agent 初筛，非人工金标准。",
             "- 执行：未调用外部模型，未污染或重建索引。", "",
             "H3 判定 **Inconclusive**。复核的候选中没有确认同时间、同实体、同事件且同时有效的互斥事实。未执行受控污染检索或生成，所有性能与回答污染指标为 N/A。该结果不证明整个语料不存在冲突。", "",
             "## 原文扫描", "", f"扫描全部 {f['raw_documents_scanned']} 份原始 txt。词面命中用于找候选，命中数不是冲突数：", "",
             "| 模式 | 命中行数 | 命中文档数 |", "|---|---:|---:|"]
    for name, item in f["conflict_scan"].items():
        lines.append(f"| {name} | {item['matching_lines']} | {item['matching_documents']} |")
    lines += ["", "全部命中行及文件/行号存于 natural_findings.json 的 conflict_scan。没有对全部命中行建立事实对并做人工双盲标注；因此不报告语料冲突发生率。", "", "## 六组原始候选复核", ""]
    for case in f["conflict_candidates_reviewed"]:
        lines += [f"### {case['id']} — {case['classification']}", "", f"关联 Query ID：{case['query_ids'] or '无特定 Multi 题'}。{case['reason']}", ""]
        for src in case["sources"]:
            lines += [f"来源：`{src.get('file', src.get('source_id'))}`", "", "```text", src["content"], "```", ""]
    fixture = f["controlled_conflict_fixture"]
    lines += ["## 受控冲突 fixture（已保存，未执行）", "", "选择真实 Multi 问题 3、8 的原始支持消息。只将协商后的星期 Friday 改成 Saturday；保留同一消息时间、参与者、改期事件与 10:00 am。星期互斥；这一构造不使用标准答案决定正常检索。fixture 原文、修改文和标签已保存于 natural_findings.json。", "",
              "A：原正确记录 + 新矛盾记录。B：替换为错记录，单独解释为知识错误鲁棒性。C：另一个消息日期且独立事件的正常改期；建图前需明确不同 event id，避免把两个不同周次事件当成冲突。", "",
              "```text", fixture["contradictory_record"], "```", "",
              "新文本必须标明 CONTROLLED_CONFLICT_FIXTURE，并分别建立语料、chunk、向量与图索引，保留原索引 hash。仅改 GraphML 无法测试文本冲突。对照保留模型、embedding、预算、Top-K、提示词与种子；抽取重建造成的非确定性需单列。", "",
              "## 预算与评测", "", fixture["cost_estimate"]["model_call_count"], "", "当前服务商计费和污染索引精确 token 数不可得，货币成本 N/A。建议先 1 个案例 × 3 个处理臂 × 1 个种子；付费重建前需确认预算。本节H3未调用外部模型；全任务另外获授权的66次查询解析用量单列model_usage.json，不能混作冲突实验调用。", "",
              "| 指标 | 实测结果 |", "|---|---|", "| 原正确证据召回 | N/A |", "| 错证据进入上下文 | N/A |", "| 正误证据同时出现 | N/A |", "| Answer F1 / 采信错误事实 | N/A |", "| 冲突识别与正确引用 | N/A |", "",
              "原文安排变化、观点变化、模糊对话与时间归一错误应分别标注。仅凭两条不同日期的不同说法，不能将 H3 标为 Supported。源码是否原生检测冲突参见 01_source_code_audit.md；缺少检测机制只能说明风险，不能替代效果实测。", "",
              "## 与 H1 的联系", "", f"自然边审计 {f['audit_count']} 条，A/B/C/D 计数 {f['categories']}。C 为单 agent 初筛候选；不是人工真值或随机总体错误率。详见 03_natural_graph_errors.csv 的完整边属性、全部 source chunk 和 full_doc 原文。",
              "抽样构成：固定 seed 在 800 条单来源且 source chunk 少于 1000 字符的边中随机选 50 条，加入 5 条定向语义案例，再优先复核 20 条实际 last_paths 边（早期已就绪 query 0/1，候选为尚未审计、单来源且少于1100字符，按路径出现次数和端点排序）。最终对全部已就绪 trace 关联路径使用。此抽样偏向容易复核的短来源并包含问题富集，因此 C/总数不应解释为图关系错误率；没有验证多来源聚合边总体错误率。", "",
              "实际路径使用字段只有加载 clean_used_edges.json 后才可报告。candidate_path_query_ids 表示评分候选中的使用；mapped_last_path_query_ids 表示实际映射原文的 last_paths 中使用；source_chunk_selected_query_ids 仅说明其 source 最终被选。三者必须分开解释，均不能单独证明错误事实进入最终上下文或最终回答采信错误。", ""]
    (OUT / "05_conflict_analysis.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
