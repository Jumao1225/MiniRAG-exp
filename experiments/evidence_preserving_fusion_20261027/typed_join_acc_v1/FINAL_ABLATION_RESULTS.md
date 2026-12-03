# Typed source/argument join：全637最终结果与消融

## Material Passport

- 范围：每组637题；Multi66、Single506、Null65。五个冻结选择器全部有真实回答与已解决评分。
- 仅5个新输入补生成；其余按问题、Context、Prompt及参数完全相同复用，所有评分从实际源文A/B及仲裁回执重新核验。
- 同源自动评分；已知开发失败后的事后版本，不是独立测试或人工金标准。

|方法|正确/N|ACC|完整支持/N|完整支持率|正确且完整支持/N|联合率|
|---|---:|---:|---:|---:|---:|---:|
|Hybrid|567/637|89.01%|536/637|84.14%|519/637|81.48%|
|EventBinding|568/637|89.17%|537/637|84.30%|521/637|81.79%|
|ArgumentOnly|569/637|89.32%|538/637|84.46%|522/637|81.95%|
|SourceOnly|568/637|89.17%|537/637|84.30%|521/637|81.79%|
|Combined|569/637|89.32%|538/637|84.46%|522/637|81.95%|

|子集|原Hybrid正确/N|上一版EventBinding正确/N|完整组合正确/N|完整组合ACC|
|---|---:|---:|---:|---:|
|Multi|58/66|59/66|60/66|90.91%|
|Single|452/506|452/506|452/506|89.33%|
|Null|57/65|57/65|57/65|87.69%|

相对Hybrid：净增+2题；胜题['0', '61', '146', '219']；负题['150', '254']；精确配对p=0.687500。

相对EventBinding：净增+1题；胜题['20', '146', '219']；负题['150', '254']；精确配对p=1.000000。

相对ArgumentOnly：净增+0题；胜题['146', '219']；负题['150', '254']；精确配对p=1.000000。

相对SourceOnly：净增+1题；胜题['20']；负题[]；精确配对p=1.000000。

## 新增5份回答的源文核查

单个原生Codex AI对5份新增回答进行了非盲源文检查；不把该检查伪装为全637人工金标准，也不改写原始自动标签。
|qid|核查发现|自动任务/支持标签|
|---|---|---|
|146|Breathing/squats, message date/time, named participants and warmup/recovery topics checked against the complete addressed document.|correct / fully_supported|
|150|New answer attributes the target May7 conversation to July2. Saturday10AM matches the short reference but does not repair the false source-date assertion.|partial / partially_supported|
|197|Jennifer explicitly requests progress reports to offer personalized advice; stamina, mini-goals, intervals and playlists occur in the addressed document.|correct / fully_supported|
|219|Warranty follow-up is correct, but review-before-scheduling condition is not established; Aug9 already states the installation is set for Wednesday.|correct / fully_supported|
|254|The answer attributes Cyberpunk/Horizon discussion to the Sept1 conversation; those titles occur in a different retrieved Dec7 conversation, not the complete target source.|partial / partially_supported|

Q150上一版回答也有同一日期错误，不能仅因本次查到问题就把它全部归因于新模块。Q219的安装前附加条件、Q254把12月7日游戏话题混入9月1日讨论，说明找齐目标文档后仍会发生生成阶段的来源错配。
自动完整支持率若仍将这些案例判为fully_supported，应按暂定自动指标解释；源文可追溯、引文合法与整段回答语义忠实是三个不同条件。

## 原始改进边界

对象门控不写qid分支，但本数据中只影响已知开发案例Q20；它恢复原Hybrid输入，不能证明广泛泛化。来源时间连接实际改变5题，其中2题整份目标对话缺失、3题只命中对话的一部分。
来源时间连接允许扩充原候选池；收益不能归因于图本身优于同信息的强文本/元数据检索。索引与完整扫描等价。
精确输入复用是可追溯的开发消融，不是五组同期独立重跑；新增5题生成及评审存在服务后端/时间漂移风险。
上一版Q55/Q61的时间间隔错误仍在相同回答中，自动评审曾漏判。引文匹配通过不等于完整语义蕴含；不将自动支持率宣称为人工确证支持率。

## 文件

- `full637_ablation.json`：精确计数、子集与配对胜负。
- `ablation_predictions.csv/.json`：五组共3185份真实预测及回执来源。
- `full637_verification.json`：主比较的独立回执重算。
- `request_ledger_summary.json`：本轮记录的请求次数与token用量；服务价格未知。
