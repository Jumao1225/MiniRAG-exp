# from huggingface_hub import login
# your_token = "INPUT YOUR TOKEN HERE"
# login(your_token)

import sys
import os
import json
from pathlib import Path

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


from minirag import MiniRAG
from model_config import create_rag, model_settings, embedding_settings, default_working_dir, validate_embedding_index
from minirag.utils import clean_text, compute_mdhash_id

import argparse


def get_args():
    parser = argparse.ArgumentParser(description="MiniRAG")
    parser.add_argument("--outputpath", type=str, default="./logs/Default_output.csv")
    parser.add_argument("--workingdir", type=str, default=default_working_dir())
    parser.add_argument("--datapath", type=str, default="./dataset/LiHua-World/data/")
    parser.add_argument(
        "--querypath", type=str, default="./dataset/LiHua-World/qa/query_set.csv"
    )
    args = parser.parse_args()
    return args


args = get_args()


WORKING_DIR = args.workingdir
DATA_PATH = args.datapath
QUERY_PATH = args.querypath
OUTPUT_PATH = args.outputpath
print("USING LLM:", model_settings()["MODEL_NAME"])
print("USING WORKING DIR:", WORKING_DIR)
print("USING EMBEDDING:", embedding_settings())
validate_embedding_index(WORKING_DIR)


if not os.path.exists(WORKING_DIR):
    os.mkdir(WORKING_DIR)

# A completed insertion persists full_docs after entity extraction. Status is
# written earlier, so reset status records missing from the persisted index.
storage_dir = Path(WORKING_DIR)
full_docs_path = storage_dir / "kv_store_full_docs.json"
completed_docs = json.loads(full_docs_path.read_text(encoding="utf-8")) if full_docs_path.exists() else {}
status_path = storage_dir / "kv_store_doc_status.json"
if status_path.exists():
    statuses = json.loads(status_path.read_text(encoding="utf-8"))
    for doc_id, status in statuses.items():
        if doc_id not in completed_docs:
            status["status"] = "pending"
    status_path.write_text(json.dumps(statuses, ensure_ascii=False, indent=2), encoding="utf-8")

rag = create_rag(WORKING_DIR)


# Now indexing
def find_txt_files(root_path):
    txt_files = []
    for root, dirs, files in os.walk(root_path):
        for file in files:
            if file.endswith(".txt"):
                txt_files.append(os.path.join(root, file))
    return txt_files


WEEK_LIST = find_txt_files(DATA_PATH)
for WEEK in WEEK_LIST:
    id = WEEK_LIST.index(WEEK)
    print(f"{id}/{len(WEEK_LIST)}")
    with open(WEEK, encoding="utf-8") as f:
        content = f.read()
    doc_id = compute_mdhash_id(clean_text(content), prefix="doc-")
    if doc_id in completed_docs:
        print("Already indexed; skipping.")
        continue
    rag.insert(content)
