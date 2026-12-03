# TinyBERT 最终问答验证协议

## Material Passport

2026-10-18。对象：已有冻结TinyBERT（非月份优先版本）与Original，66题/64种问题文本。探索性后续验证，先前已观察Gold Recall，不是独立测试集或算法泛化证明。此协议在新TinyBERT答案及新盲评完成前固定。

## 生成与授权

用户明确要求全部66题生成TinyBERT Context回答并复用Original。使用原配置服务 `https://apihub.agnes-ai.com/v1`，请求模型 `agnes-2.5-flash`，与H3相同的完整Prompt模板、temperature=0、max_tokens=4096。逐题输入不超过同题Original的o200k完整Prompt Token上限，最多30个完整Chunk；上限一致不等于实际长度或位置相同。

计划包含66逻辑项、65唯一新payload（精确重复复用）。原65种唯一Original响应覆盖66题，从H3完整回执复用，不重新请求。新生成输入仅包含问题、既有Sources与Entities及原模板，不包含Gold、参考答案、排名分数或评审标签。封存排序、payload及源文件SHA256。每份请求保存started与完整响应/usage/finish_reason/reported model，串行20秒启动间隔，180秒超时。成功不重发；失败保留，无自动重试。最大初次新尝试65次；如服务故障则真实报告未完成范围，不伪造答案。

Original为历史生成、TinyBERT为新生成。固定命名模型无法确认服务端权重或路由未变化，作为限制披露。输出被length截断单列。

## 盲化双评

两组回答一起重新评审，Original旧评分仅作事后敏感性对照。完整payload相同者共享答案及评审。随机case_id和顺序，输入仅含问题、回答、实际Sources/Entities、参考答案和参考原文；不含方法名、qid、召回指标、既有评分、分组或总体结果。

两位相互隔离的原生AI评审，各对全部唯一case独立判断，不读取私钥或彼此输出；实际模型可见性与执行方式在最终报告披露，不称人类评审或完全双盲。内容仍可能暗示检索方式。分歧在保持方法盲化的情况下由独立第三上下文裁定；保留两份原始判定、裁定和理由。若无法获得完整独立双评，明确标记未完成，不冒称完成。

任务标签：correct / incorrect / partial / abstain / uncertain。correct要求主体、目标事件、时间比较或列表覆盖正确；Yes/No碰巧一致不足够。支持标签：fully_supported / partially_supported / unsupported / faithful_abstention / uncertain。完整支持要求实际Context支持全部实质事实断言；参考文档不等于实际Context，计划不当作已完成，无证据不等于未发生。允许有效替代证据；问题或参考有歧义时保留uncertain，不强迫跟随Gold。每项保存实际源ID、日期/事实见证与理由。

## 指标与统计

主队列66题；保留完全相同问题文本的64簇敏感性分析。Answer EM/F1复用 `reproduce/evaluate_results.py` 对完整答案的原评分函数，不改为首词或Yes/No提取。长回答与极短参考可能使F1很低，原样报告。

主检验族3项：任务正确率、Answer F1、完整受支持率，TinyBERT减Original，Holm校正。二值差使用精确双侧McNemar（discordant pairs符号检验），F1使用100000次配对符号置换；差值95%CI使用20000次按问题配对bootstrap，seed=20261018，区间不做多重校正。EM、correct_and_supported、弃答率、uncertain率及分组检验为探索性。报告uncertain按未正确的主口径及可能正确的上下界；不事后改标签以求显著。按同文本整簇bootstrap/符号置换保留66题加权差值作为敏感性分析。

独立报告两评审的标签一致率、Cohen kappa、二元一致率、分歧及裁定数；另用两位评审各自评分重复主比较，检查结论敏感性。Gold完整仍不等于推理充分。

## 预定义分组与机制

基于生成前已冻结的文档覆盖：恢复24题、退化7题、仍不齐6题、稳定齐全29题。报告各组正确/完整支持变化及逐题配对。重点检查7题中的重复文本（Q27/Q74、Q28/Q75），不把它们当作7个独立机制。

失败分开：候选/排序排除目标原子事实；实际Context已有事实而Reader错误；事件指称/实体/月份/时间约束问题；参考标签或问题前提未确定。没有经过原文核实的依赖不当作Gold链。最终A/B/C允许明确限定范围；不显著不等于等效，不能因小样本负结果证明独立排序的普遍不可能。
