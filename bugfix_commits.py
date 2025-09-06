from pydriller import Repository
import csv

keywords = ["fix", "bug", "issue", "error", "defect", "patch", "resolve"]

with open("bugfix_commits.csv", "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(["hash", "message", "parents", "is_merge", "modified_files"])

    for commit in Repository("react-data-grid").traverse_commits():
        msg = commit.msg.lower()
        if any(k in msg for k in keywords):
            writer.writerow([
                commit.hash,
                commit.msg.strip().replace("\n", " "),
                [p for p in commit.parents],
                commit.merge,
                [m.new_path for m in commit.modified_files if m.new_path]
            ])
