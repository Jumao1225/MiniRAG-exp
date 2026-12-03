# 圖上證據選擇：來源核查記錄

核查日：2026-10-17。角色：ARS deep-research / source_verification，僅核查，不作方向推薦。窗口：2023-10 至 2026-10（Beam 的正式發表在窗口內，首個預印本 2023-08 在窗口外）。未傳送本地資料、未跑模型、未修改算法。以下是搜尋界限內的原文核查，不是窮盡性新穎性證明；各文效果不能橫比。

## G-Retriever

**真實性**：[NeurIPS 2024 正式收錄](https://proceedings.neurips.cc/paper_files/paper/2024/hash/efaf1c9726648c8ba363a5c927440529-Abstract-Conference.html)。本輪閱讀的是 [arXiv v3 正文](https://arxiv.org/html/2402.07630)，節號以下依此版。

**已核實方法與實驗**：§5.2–5.4：查詢相似度產生節點／邊獎勵，PCST 選連通子圖、扣每邊成本，再以圖編碼和文字交給 Reader。§4、§6：ExplaGraphs、SceneGraphs、WebQSP；§6.3 報告平均文字量下降，並非硬性等 token 比較。§6.5 移除圖編碼／文字圖／檢索；附錄 D.2 比較 k=3/5/10/20，D.4 用答案出現在子圖判檢索成功。§6.4／F 人工核查100回答引用的圖元素是否存在，沒有測定證據集合的邏輯充分性。§7 明言檢索靜態。

**對本地19例的機制邊界（推論，非重跑）**：低排但位於高獎勵節點間的橋接證據可能被帶回，故「低排即PCST無法處理」不成立；非橋接、零獎勵證據仍可能被丟棄。它不能恢復已不在輸入圖的材料。連通性不保證比較前提、時間／指代消歧或全部必要證據；Reader 錯也不能由選子圖保證修復。這些是目標函數邊界，不是本地勝負證據。

## MORSE

**真實性已核實**：[出版社頁](https://link.springer.com/article/10.1007/s40747-026-02520-z)：Ye、Wang、Chen，2026-09-21，Complex & Intelligent Systems；接受並可引用的早期稿，出版社聲明尚待最終 Version of Record。作者聲明無利益衝突；未獨立查驗作者履歷或撤稿庫。

**摘要支持的直接重合**：固定上下文預算、query-adaptive候選域、core/support、互補性與效率多目標、NSGA-II及保守替換門控。摘要列 SQuAD v1.1、HotpotQA、TriviaQA，Top-5／CE／MMR／submodular／DPP，兩種 Reader（Qwen2.5:7B、Llama3.1:8B），Top-100消融。

**正文核查未完成**：[指定PDF](https://link.springer.com/content/pdf/10.1007/s40747-026-02520-z_reference.pdf)與普通PDF URL均被 web 回報不可存取；PowerShell 公開PDF下載遇網路套接字權限錯誤。HTML只有摘要與出版資訊。因此，舊 LITERATURE_AUDIT.md 的§3、§4.5段號僅作待核線索，本輪沒有把它們升格為已讀正文。不能據此認定其未測某項、代理打分的確切形式或消融因果。摘要已足以否定「預算下由排序轉集合、互補證據」這一寬泛表述的全新性；更細差異仍待PDF。

## End-to-End Beam Retrieval

**真實性**：[NAACL 2024 正式論文](https://aclanthology.org/2024.naacl-long.96/)，[已讀PDF](https://aclanthology.org/2024.naacl-long.96.pdf)。§3.1–3.4將問題及已選段落序列共同編碼，以兩個分類頭跨跳訓練，保留多條部分假設並學習停止；不只是單項相似度排序。

**實驗**：§4.1 的 MuSiQue-Ans／HotpotQA distractor／2Wiki 每題候選數20／10／10，後兩者不是開放全集檢索；§4.2 最大編碼長512，Reader1024。§5／Table1 探索beam大小（1、2及更大），同時報檢索集合EM/F1、答案和支持證據；LLM子實驗每資料集500題。§5／Table6消融比較訓練／推論beam一致性與1／2／4分類頭；同節Table7亦在Fullwiki以MDR的100條候選鏈作reranking，故不能稱其完全未測開放域。這支持條件化證據序列有用，沒有直接建立聊天事件對齊可靠性或固定token下充分集合保證；也不能把閱讀理解候選設定的收益當作本地開放檢索收益。

## EventRAG

**真實性**：[ACL 2025 正式論文](https://aclanthology.org/2025.acl-long.830/)，[已讀PDF](https://aclanthology.org/2025.acl-long.830.pdf)。§2.1–2.3構建事件知識圖、融合等價事件／實體並擴充關係，agent迭代查詢，利用時間標記及邏輯關係作多事件推理與修正。

**實驗**：§3.1／A.3：UltraDomain三域加bioprotocol，各125個LLM生成問題，LLM成對評審六項品質；§3.2／A.1：MultiHopRAG前100題，包括比較、時間、推理及Null，以RAGAS答案指標評估。§3.3移除Expand Knowledge／Multi-event Reasoning。共用GPT-4o與chunk1200；尚不能由此視為已控制等檢索／推理token和工具步數。結果支持事件時間邏輯表示的實際研究重合；沒有提供本地19例的充分集合／Reader失敗歸因，不能把成對Logic偏好當成邏輯正確證明。

## 本地證據使用邊界與核查裁決

本輪只讀現有 `runs/v1/selection_loss_audit.json` 的scope與counts：19是共同任務未成功問題，下面數量是問題×方法×文檔單位，不能加總為互斥題數。其原生排序診斷明寫「未證明低語義相關性」；故不能把19例統稱成低語義相關性難題。只有一次fixed30保留而token cap丟失的單位，也不能推出所有失敗都由硬預算造成。

直接重合風險已獲原文支持：G-Retriever的query-aware連通子圖成本優化；Beam的依據已有證據條件化後續選擇；EventRAG的跨事件時間／邏輯推理。MORSE的預算集合優化重合至少有出版社摘要支持，但其正文驗證仍為明示缺口。未進行PCST本地重跑，無可報告的19例可修復數、優於PCST數或不可覆蓋比例。沒有因基線差或文中未見某測試就宣稱領域空白。

