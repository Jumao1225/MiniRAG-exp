# CoverageReply v1 离线协议

在既有 637 道 LiHua 开发题上，对比 ReplyOnly 与 CoverageReply。固定 ReplyV2 候选、候选排名、原子证据组、Sources、渲染、Prompt、o200k_base 计数口径和逐题预算。每题最多三组，每个回复话轮最多占一组。ReplyOnly 已经整组保留提问、回复和附加主题锚点。

- 对象沿用 topic_anchor.titles 的显式引号规则，按 casefold 去重，保留首次出现的拼写以及所有问题原文位置。偏移为零基 Unicode 字符区间，左闭右开。
- 只在候选自身提问和回复中做不区分大小写的字面子串匹配。匹配记录包括文档、话轮、角色、原文片段和文档绝对字符位置。附加锚点参与原渲染和预算，覆盖计算只看两个核心话轮。
- 至少两个不同对象且至少有一组命中时启用。每轮排除已用回复，以真实渲染和 tokenizer 试装所有剩余组。依次按新增对象数降序、冻结排名升序、组 ID 升序选择。零增益时仍按原排名填充。
- 未启用时调用旧 pack。无组可装入时保留旧 B 上下文。旧版与新版覆盖数均只统计选中组核心话轮命中的不同对象。
- 分开统计组集合变化、仅顺序变化和最终上下文变化。对象字面覆盖是选择特征。离线输出只记录选择行为。
- 输入限于无标签问题、源文档和 Chunk、源话轮图、ReplyV2 候选及 B 上下文，以及用于核对的历史 ReplyOnly 上下文和选择轨迹。使用本地 tokenizer 缓存，禁止网络连接。

## 复现

在本目录用已安装 tiktoken 的 Python 运行以下命令。保留断言，避免使用优化模式。v1 和 replay 输出各自写入新目录，防止覆盖已有结果。

```powershell
python -B -m unittest -v
python -B run_offline.py --baseline-only
python -B run_offline.py
python -B run_offline.py --run replay
```

每题 JSON 保留候选及其覆盖匹配、两法的选中顺序、试装检查、完整上下文及 token 数。summary.json 汇总结果，input_seal.json 记录读取的数据文件 SHA-256。比较两次运行的文件哈希可核对确定性。
