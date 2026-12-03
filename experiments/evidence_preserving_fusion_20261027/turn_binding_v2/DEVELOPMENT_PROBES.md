# 17题开发性来源事实显式呈现检查

每个probe要求同一绑定记录呈现指定核心原句；不表示回答正确或新召回。所有原始Sources原本就保留。规则封存后才做此检查；数据已用于开发，不是独立测试。

|qid|目标事实片段|显式呈现|位置|原因|
|---|---|---|---|---|
|165|['I Will Survive', 'Sweet Caroline']|False|[]|grounded_view_fits_original_budget|
|264|['Arthur tells John', 'take care of his family']|True|[1]|grounded_view_fits_original_budget|
|307|['skill', 'intelligence']|True|[1]|grounded_view_fits_original_budget|
|314|['create chances', 'vision', 'work ethic', 'humility']|False|[]|grounded_view_fits_original_budget|
|323|['came back from a tough spot', 'snagged the win']|False|[]|binding_view_exceeds_budget_keep_original|
|347|['Fire Emblem', 'great story', 'character development']|True|[1]|grounded_view_fits_original_budget|
|350|['Octopath Traveler', 'turn-based', 'art style']|True|[1]|grounded_view_fits_original_budget|
|351|['Primrose']|True|[1]|grounded_view_fits_original_budget|
|398|['bring our water bottles']|False|[]|grounded_view_fits_original_budget|
|401|['Sekiro is amazing']|True|[1]|grounded_view_fits_original_budget|
|450|['Tyrion', 'different perspective on power']|True|[1]|grounded_view_fits_original_budget|
|462|['storytelling weaves', 'every corner']|False|[]|binding_view_exceeds_budget_keep_original|
|466|['morality of my actions']|False|[]|binding_view_exceeds_budget_keep_original|
|496|['deep skill tree', 'upgrade system']|False|[]|grounded_view_fits_original_budget|
|501|['timing and communication']|False|[]|binding_view_exceeds_budget_keep_original|
|539|['I really like Wukong himself']|False|[]|grounded_view_fits_original_budget|
|541|['tricky puzzle']|False|[]|grounded_view_fits_original_budget|
