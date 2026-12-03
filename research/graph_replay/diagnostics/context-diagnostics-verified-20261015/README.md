# 诊断案例标注

cases_for_review.json 包含金标、全部证据原文与映射问题，只供人工审计。
case_review.csv 的 task_kind 可填 link_same_event / distinguish_events /
joint_retrieval / other；annotation_status 可填 reviewed；label_issue 记录错标。
这些类别描述问题需求，不是事件对的同一性标签。事件对另用 export-context-pairs 导出。
抽样为探索性诊断；请勿把只含金标文档的案例包作为正式 RAG 检索库。
