# 全637五组Reader运行

用户已在聊天明确授权具体目的地和费用未知的有界请求；destination_authorization.json记录该授权。正式权限启动后运行，禁止重复启动。启动时需检查真实PID/create_time、execution_guard.json及worker_lock.json。

运行器：`D:/Anaconda3/python.exe -B experiments/dynamic_fusion_control_20261028/execute_unified.py --send`

新run：`experiments/dynamic_fusion_control_20261028/runs/unified_acc_v1`。五组B/SourceOnly/DirectOnly/ReplyOnly/Unified，每组全部637题；3185逻辑输入、1996个实际去重生成payload，初始盲评最多3992次。模型agnes-2.5-flash，temperature=0，max_tokens=4096；此前五组输入及生成计划均已冻结核验。单价未知，不推断金额。

runtime adapter在execution_protocol.json登记额外源码和参考源哈希，复用原有严格解码器；确定截断的评审可按注册边界仅提高输出上限，不改问题/证据/评分标准。鉴权、额度或持续限流停止；不得无限自动重试，也不得把未完成结果当全量ACC。

过程：generation_plan -> 新namespace的indexed_initial_plan -> 分歧仲裁/有界格式恢复 -> 全量表。所有答案、失败回执及评分原件保留。五组同payload共享结果，不读取历史分数挑答案。

完成后独立新进程执行：`D:/Anaconda3/python.exe -B experiments/dynamic_fusion_control_20261028/verify_unified_acc.py`。核对full637_verification.json、independent_full637_verification.json和FINAL_RESULTS.md后再报告全量ACC、完整支持率和正确且完整支持率。所有自动标签均为暂定结果，不是人工金标准。

状态与日志：monitor_state.json、worker_stdout.log、worker_stderr.log。心跳检查仅在真实进展、修复、完成或需用户介入时通知。
