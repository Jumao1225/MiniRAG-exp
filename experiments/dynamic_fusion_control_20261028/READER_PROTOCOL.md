# Unified evidence-unit全量Reader实验 v1

## Material Passport

2026-10-28；academic-research-suite / experiment-agent；用户已授权继续进入答案生成与评测阶段。已有LiHua637用于开发，本实验非独立测试。模型评分为同源自动暂定标签，不是人工金标准。

五组：B、SourceOnly、DirectOnly、ReplyOnly、Unified；各637题。全部新批次生成，不拿历史基线与新方法作主因果比较。相同完整payload只发一次，各逻辑方法共享该回执；不按答案质量或评分选择缓存。图与强文本Unified输入相同，不为二者重复调用。

唯一变更为封存Context。逐题复制已完成source_scope_acc_v1的StrictScope生成payload，原位替换Context；model/provider/Prompt/temperature=0/max_tokens=4096与其一致。禁止生成中修改冻结选择器、输入或运行器。问题及类型与同一全量数据集核对。

主终点为Unified相对B的Correct & Fully Supported/637；同时报告ACC与Fully Supported/637。DirectOnly、ReplyOnly及SourceOnly为机制对照；列Multi66、Single506、Null65与answerable-only572。Null的忠实拒答可按固定Task标准计正确，但faithful_abstention不改为fully_supported。未完成时final_scores=null，不删除分母。

采用既有源文双审A/B、严格引文校验、分歧仲裁和indexed原文跨度格式。全题使用新盲评namespace，不复用旧评分；首个有效标签保留。无效格式最多3次indexed请求（含首次）及2次validation恢复，截断按已注册边界处理，不放宽语义或见证标准。字面见证通过不等于语义真值，已知评审失误仍需披露。

发送前写入实际生成计划、哈希与请求去重清单。价格未知，不虚构费用。临时失败有界重试并保留回执；鉴权/额度/持续429停止，不无限重试。所有网络请求仅到既有精确provider端点，不重定向、不输出密钥。

最终独立进程由原始回执重算全部637×5标签与指标；另列每个对照的胜负题、生成时间漂移风险和旧历史基线差异。不得把本轮效果写成动态融合优于强后处理。
