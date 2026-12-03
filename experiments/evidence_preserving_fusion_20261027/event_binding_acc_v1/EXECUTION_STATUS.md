# 全637事件绑定答案对照：执行准备与外发授权

**最终状态：已完成。两组各637题均有有效答案与已解决评分，独立进程回执复算通过。最终表见FINAL_RESULTS.md，当前状态见monitor_state.json；offline_readiness.json保留发送前历史状态。**

## Material Passport

- 日期：2026-10-27。
- 模式：academic-research-suite / experiment-agent run。
- 范围：LiHua-World全部637题，Hybrid与EventBinding两组。
- 冻结候选：event_binding_v2，未叠加v3/v4答案后处理。
- 全部输出位于本独立目录；原实验、业务代码与旧评分不变。

## 已完成

- 核对637份Context及逐题Prompt token预算，冻结完整1274个逻辑生成任务。
- 637份Hybrid答案和598份相同输入的候选答案逐字复用有效原回执。
- 待补39份候选答案，均使用原模型、Prompt模板、temperature=0、max_tokens=4096。
- 四项离线完整性测试通过：防止覆盖异内容回执、缺题不可发布最终分数、未完成评分不可发布最终分数、Context篡改立即停止。
- 离线评审准备已完成：637份原Hybrid有效答案与评分逐题准确复现，598份候选有效答案与评分可复用；已恢复1,865份评审及格式恢复回执。见offline_readiness.json。

## 当前执行边界

**更新：用户已在上述明确外发范围询问之后回复“是”，本轮授权现已明确。已通过正式权限升级工具启动冻结执行器。详见EXTERNAL_API_AUTHORIZATION.md；以下保留首次被拒绝的历史记录，最终状态以monitor_state.json为准。**

首次尝试时，正式权限升级工具拒绝了`run_event_binding_acc.py --send`，没有启动该命令；在该次拒绝发生时，本轮新远程请求为0。之后用户明确授权，远程执行已正式开始。

审批理由：历史消息明确要求不调用远程付费API，审批器认为本轮尚未充分明确授权将本地对话内容外发。

待明确授权的数据发送：39题问题与检索Context，以及生成答案、实际证据和标准参考证据，发送至既有配置端点`https://apihub.agnes-ai.com/v1`，模型`agnes-2.5-flash`。初始39次答案生成与78次评审；另有按冻结协议有界的仲裁和无效格式恢复。服务价格未知。不会因拒绝而改换端点、间接执行或绕过审批。

授权后续跑命令：

```powershell
& 'D:/Anaconda3/python.exe' -B 'D:/Assey/MiniRAG/experiments/evidence_preserving_fusion_20261027/run_event_binding_acc.py' --send
```

## 成绩状态

39题新答案与新增评审、恢复、仲裁已全部完成。原Hybrid为567/637（89.01%），EventBinding为568/637（89.17%）；任务胜题Q0/Q61、负题Q20，净增1题。完整支持率分别84.14%与84.30%，正确且完整支持率分别81.48%与81.79%。这些是完整的暂定自动评分，不是独立人工真值。

评分仍是同源自动评审的暂定测量，并非独立人工真值。相同包复用既有有效评分；新包采用同一流程。新增生成发生于较晚批次，应披露后端/时间漂移。G1与G2的Context相同，本轮不能证明提前融合的独立优势。
