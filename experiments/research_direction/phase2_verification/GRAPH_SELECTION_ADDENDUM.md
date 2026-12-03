# 圖上證據選擇補充核查

2026-10-17；ARS Phase 2 source_verification。只核查公開primary正文，未跑本地模型。MORSE正文未取得的缺口維持原記錄。

## KG2RAG

[正式NAACL 2025全文](https://aclanthology.org/2025.naacl-long.449.pdf)，pp.8912–8924，Knowledge Graph-Guided Retrieval Augmented Generation；方法§2.1–2.3、實驗§3.1–3.3已讀。

- **方法**：語義seed → KG的m-hop BFS擴展 → 以chunk查詢相似度加權的無向圖 → 各連通分量最大生成樹 → DFS組織chunk、以三元組表示作CE重排，取至k。圖連到來源chunk。
- **資料／控制**：Hotpot distractor（10文件）和論文Full設定（66,581文件）；Shuffle版同步替換問題、圖與文件中的同類實體以減少記憶依賴。共用LLaMA3-8B、embedding及reranker；k=10、m=1，另測k=5/10/15、m=1/2/3。
- **消融**：Table3移除organization時，答案F1 0.663→0.660，平均chunk 8.11→16.76；移除expansion則0.626、4.41。因此組織模組收益不能全解讀成等預算純排序效果。另隨機刪5%／10%三元組，非注入錯邊試驗。
- **適用邊界（推論）**：已含必要證據的候選池可檢驗其過濾／組織部分；擴展收益不能直接移植。MST依語義相關性保留連接，沒有充分證據保證；不應由結果宣稱已解決錯誤關聯或來源可信度融合。這是「關係引導低排chunk選取與組織」的直接既有方法。

## What Breaks Knowledge Graph based RAG?／BRINK

[正式EACL 2026全文](https://aclanthology.org/2026.eacl-long.114.pdf)，pp.2522–2538；方法§3、協議§4、實驗§5與附錄F/H/J已讀。

- **設計**：AMIE3挖Horn規則，刪去head而保留其全部body及其他樣本所需body；在刪前完整圖建立答案集合。這是「直接證據缺失、替代推理材料仍在圖」評測，並非任意不完整圖。
- **資料／控制**：Family／FB15k-237／Wikidata5m共2,165／5,449／34,651題；8:1:1切分；complete/incomplete配對。提供topic entity，預設隨機ID，另測名稱；六種KG-RAG（含G-Retriever）。附錄F保留原模型backbone，不能視為統一Reader控制。
- **實驗邊界**：§5.5及J區分未找回替代路徑與已找回仍答錯；H直接給路徑+規則作可答性檢查，GPT-4o正確率0.91／0.94／0.90，並非100%形式證明。
- **本地適用性（推論）**：與「完整候選池→選取→Reader」的失敗分解重合，但圖中有替代路徑不等於本地凍結候選已含完整證據。案例討論虛假路徑不構成受控錯邊／假關聯干預；研究沒有做多來源真偽或可信融合評測。不能拿incomplete結果證明本地同因，也不能稱retrieval/Reader區分未被研究。
