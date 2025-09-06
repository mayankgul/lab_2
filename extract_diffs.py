import csv
import os
import sys
import pandas as pd
from pydriller import Repository
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM

bf = pd.read_csv("bugfix_commits.csv")
commit_hashes = bf["hash"].dropna().astype(str).unique().tolist()
commit_meta = {row["hash"]: (row["message"], row.get("parents", []), row.get("is_merge", False))
                for _, row in bf.iterrows()}

print("Loading LLM ...")
tokenizer = AutoTokenizer.from_pretrained("mamiksik/CommitPredictorT5")
model = AutoModelForSeq2SeqLM.from_pretrained("mamiksik/CommitPredictorT5")

out_cols = [
    "hash", "message", "filename",
    "source_before", "source_current",
    "diff_text",
    "llm_inference_fix_type",
    "rectified_message"
]

rows = []

print("Looping through commits and collecting data per file...")

for commit in Repository("react-data-grid", only_commits=commit_hashes).traverse_commits():
    print()
    print(f"Exploring commit {commit.hash}...")

    cmsg, _, _ = commit_meta.get(commit.hash, ("", "", False))

    for m in commit.modified_files:
        filename = m.new_path or m.old_path or ""
        src_before = "" if m.source_code_before is None else (m.source_code_before if len(m.source_code_before) <= 10000 else m.source_code_before[:10000])
        src_curr = "" if m.source_code is None else (m.source_code if len(m.source_code) <= 10000 else m.source_code[:10000])
        diff_txt = "" if m.diff is None else (m.diff if len(m.diff) <= 10000 else m.diff[:10000])

        print(f"Passing {filename} to LLM...")

        prompt = (
            "Summarize the bug-fix change type for this specific file.\n"
            "Commit message:\n"
            f"{cmsg}\n\n"
            "Unified diff for this file:\n"
            f"{diff_txt}\n\n"
            "Return a short label + one-line reason."
        )

        inputs = tokenizer(prompt, return_tensors="pt", truncation=True, max_length=1024)
        outputs = model.generate(**inputs, max_new_tokens=48)
        fix_type = tokenizer.decode(outputs[0], skip_special_tokens=True).strip()

        rectified = f"{fix_type}. ({os.path.basename(filename)})"
        print(f"Recieved response from LLM for {filename}")

        rows.append({
            "hash": commit.hash,
            "message": cmsg,
            "filename": filename,
            "source_before": src_before,
            "source_current": src_curr,
            "diff_text": diff_txt,
            "llm_inference_fix_type": fix_type,
            "rectified_message": rectified,
        })

        print(f"Added {filename} to list")

df = pd.DataFrame(rows)
df.to_csv("bugfix_files.csv", index=False, quoting=csv.QUOTE_ALL, quotechar='"', escapechar="\\", doublequote=True)
print(f"Wrote 'bugfix_files.csv'")
