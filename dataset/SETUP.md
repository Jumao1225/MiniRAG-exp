# 实验数据准备

已准备 LiHua-World 与 MultiHop-RAG。路径以仓库根目录为基准，详见 `dataset_config.json`；数据来源、数量、类型和原始文件 SHA256 见 `dataset_manifest.json`。

| 数据集 | 文档 | 问题 | 用途 |
|---|---:|---:|---|
| LiHua-World | 442 | 637 | 原版复现，包含 Single 506、Multi 66、Null 65 |
| MultiHop-RAG | 609 | 2556 | 跨文档检索，包含 inference 816、comparison 856、temporal 583、null 301 |

## 文件和转换

- `LiHua-World/data/LiHua-World/`：已解压的 UTF-8 原始聊天文本。
- `LiHua-World/qa/query_set.csv`、`query_set.json`：保留仓库原始问题文件。
- `MultiHop-RAG/raw/`：作者公开的 corpus.json、MultiHopRAG.json 和 README.md，未修改。
- `MultiHop-RAG/data/doc_XXXX.txt`：每篇文章转换为一份文本，包含标题、作者、来源、时间、分类、URL 和正文。没有将问题、标准答案或标注证据注入语料。
- `MultiHop-RAG/document_manifest.json`：TXT 文件与原始文档 URL 的映射。
- 每个数据集 `qa/prepared_queries.json`：保留原始问题类型及证据；MultiHop-RAG 额外提供 `evidence_doc_ids`，用于文档级证据召回评估。
- 每个数据集 `qa/smoke_10.csv`：原始顺序的前 10 道问题，仅用于流程连通性检查，不用于调参或论文效果汇报。

MultiHop-RAG 下载来源：
https://huggingface.co/datasets/yixuantt/MultiHopRAG

作者仓库：https://github.com/yixuantt/MultiHop-RAG
数据使用遵守作者标注的 ODC-BY 许可，并引用数据集论文。LiHua-World 使用和引用参见其原始 README 及 MiniRAG 仓库许可。

## 数据校验与重新准备

在项目根目录运行：

```powershell
python reproduce/prepare_datasets.py
```

仅使用 Python 标准库，无模型调用。脚本检查 ZIP 完整性、文本非空、数据数量、URL 唯一性和 MultiHop-RAG 标注证据是否存在于语料中，然后生成配置和清单。重新运行会重写派生数据，但保留原始 JSON 和已有完整问题 CSV。

## 后续运行所需路径

LiHua-World：
```text
--datapath ./dataset/LiHua-World/data/LiHua-World/
--querypath ./dataset/LiHua-World/qa/query_set.csv
--workingdir ./rag_storage/LiHua-World
--outputpath ./logs/LiHua-World_output.csv
```

MultiHop-RAG：
```text
--datapath ./dataset/MultiHop-RAG/data/
--querypath ./dataset/MultiHop-RAG/qa/query_set.csv
--workingdir ./rag_storage/MultiHop-RAG
--outputpath ./logs/MultiHop-RAG_output.csv
```

`dataset_config.json` 是路径清单，原版脚本不会自动加载它；运行时需传入相应参数。

## 当前边界

数据准备已完成，尚未建图、调用 API 或运行问答。原版 `Step_1_QA.py` 默认使用本地 Hugging Face 模型，两个复现脚本的 embedding 也使用本地模型；完整 API 实验仍需适配生成与 embedding 配置。

暂未创建开发集/测试集划分。正式实验前应固定划分、种子、模型和上下文预算，完整语料可作为检索库，问题答案及标注证据仅用于评估。
