import re
import csv
import pandas as pd
import matplotlib.pyplot as plt

test_extensions = (
    ".test.js",".test.jsx",".test.ts",".test.tsx",
    ".spec.js",".spec.jsx",".spec.ts",".spec.tsx"
)

def is_test_file(fn: str) -> bool:
    fn = (fn or "").replace("\\", "/").lower()
    base = fn.split("/")[-1]
    return ("/__tests__/" in fn) or ("/tests/" in fn) or ("/test/" in fn) or base.endswith(test_extensions)

def is_docs_file(fn: str) -> bool:
    return (fn or "").lower().endswith((".md",".mdx",".rst"))

def detect_fix_from_diff(diff: str, filename: str) -> str:
    d = (diff or "").lower()
    fn = (filename or "").lower()

    if is_docs_file(fn): return "docs update"
    if is_test_file(fn): return "test stabilization"

    if ("?. " in d) or ("?." in d) or ("??" in d) or re.search(r"==\s*null|===\s*null|typeof\s+\w+\s*===?\s*['\"]undefined['\"]", d):
        return "null/undefined check"
    if re.search(r"\btry\s*{", d) and re.search(r"\bcatch\s*\(", d):
        return "exception handling"
    if re.search(r"\.length\s*[<>]=?\s*\d+", d) or re.search(r"index\s*[<>]=?\s*\d+", d):
        return "bounds check"
    if re.search(r"[\+\-]\s*1", d) and re.search(r"\b(index|idx|i|j)\b", d):
        return "off-by-one fix"
    if re.search(r"\b<=\b.*\b<\b|\b<\b.*\b<=\b|\b>=\b.*\b>\b|\b>\b.*\b>=\b", d):
        return "comparison correction"
    if "===" in d or " == " in d or "==" in d:
        return "equality strictness"
    if re.search(r"\basync\s+function\b|\bawait\b|\.\s*catch\s*\(", d):
        return "async/promise handling"
    if re.search(r"^\+\s*import\s+", d, flags=re.MULTILINE) or re.search(r"^\+\s*export\s+", d, flags=re.MULTILINE):
        return "import/export fix"
    if fn.endswith((".ts",".tsx")) and (re.search(r"\binterface\b|\btype\b|\bimplements\b|<\w+>", d) or " as " in d):
        return "type fix"
    if "eslint-disable" in d or "prettier-ignore" in d:
        return "formatting"

    return "other"

def msg_mentions_scope(msg: str, filename: str) -> bool:
    if not msg: return False
    base = (filename or "").split("/")[-1]
    if not base: return True  # lenient when no filename
    stem = base.rsplit(".", 1)[0]
    m = msg.lower()
    return (base.lower() in m) or (stem.lower() in m)

def normalize_label(text: str) -> str:
    if not text: return ""
    t = text.lower()
    
    for key in [
        "null/undefined check","exception handling","bounds check","off-by-one fix",
        "comparison correction","equality strictness","async/promise handling",
        "import/export fix","type fix","test stabilization","docs update","formatting"
    ]:
        if key in t: return key
    
    if "null" in t or "undefined" in t: return "null/undefined check"
    if "try" in t and "catch" in t: return "exception handling"
    if "bound" in t: return "bounds check"
    if "off-by-one" in t: return "off-by-one fix"
    if "strict" in t or "===" in t: return "equality strictness"
    if "import" in t or "export" in t: return "import/export fix"
    if "type" in t or "interface" in t: return "type fix"
    if "test" in t: return "test stabilization"
    if "doc" in t or "readme" in t: return "docs update"
    if "format" in t or "prettier" in t or "eslint" in t or "whitespace" in t: return "formatting"
    return t.strip()

df = pd.read_csv("bugfix_files_rectified.csv", keep_default_na=False, na_filter=False)

df["gt_fix_type"] = df.apply(lambda r: detect_fix_from_diff(r.get("diff_text",""), r.get("filename","")), axis=1)

df["dev_msg"]  = df.get("message", "")
df["llm_msg"]  = df.get("llm_inference_fix_type", "")
df["rect_msg"] = df.get("rectified_message", "")

df["llm_norm"]  = df["llm_msg"].map(normalize_label)
df["rect_norm"] = df["rect_msg"].map(normalize_label)

df["dev_scope_ok"]  = df.apply(lambda r: msg_mentions_scope(r.get("dev_msg",""),  r.get("filename","")), axis=1)
df["rect_scope_ok"] = df.apply(lambda r: msg_mentions_scope(r.get("rect_msg",""), r.get("filename","")), axis=1)

df["dev_hit"]  = (df["dev_scope_ok"])  & (df["llm_norm"] != "")
df["llm_hit"]  = (df["llm_norm"] == df["gt_fix_type"])
df["rect_hit"] = (df["rect_scope_ok"]) & (df["rect_norm"] == df["gt_fix_type"])

summary = pd.DataFrame({
    "source": ["Developer","LLM","Rectifier"],
    "hit_count": [
        int(df["dev_hit"].sum()),
        int(df["llm_hit"].sum()),
        int(df["rect_hit"].sum())
    ],
    "total_rows": [len(df)]*3
})

summary["hit_rate_%"] = (summary["hit_count"] / summary["total_rows"] * 100).round(3)
summary.to_csv("evaluation_summary.csv", index=False, quoting=csv.QUOTE_ALL)

plt.figure()
plt.bar(summary["source"], summary["hit_rate_%"])
plt.title("File-level Precision (Hit Rate)")
plt.ylabel("Hit rate (%)")
plt.xlabel("Source")
plt.tight_layout()
plt.savefig("evaluation_bar.png", dpi=160)