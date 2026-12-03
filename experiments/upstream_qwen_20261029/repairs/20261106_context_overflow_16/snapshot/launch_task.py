"""Windowless scheduled-task entry; redirect output before running the pipeline."""
import os
from pathlib import Path
import runpy
import sys
import traceback

HERE = Path(__file__).resolve().parent
os.chdir(HERE.parents[1])
with (HERE/'logs/pipeline.log').open('a', encoding='utf-8', buffering=1) as out, \
     (HERE/'logs/pipeline.stderr.log').open('a', encoding='utf-8', buffering=1) as err:
    sys.stdout, sys.stderr = out, err
    try:
        runpy.run_path(str(HERE/'run.py'), run_name='__main__')
    except BaseException:
        traceback.print_exc(file=err)
        raise
