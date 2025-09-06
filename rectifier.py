import re
import os
import csv
import pandas as pd

def file_basename(path: str) -> str:
    return os.path.basename(path or "") or "file"

def is_docs_file(fn: str) -> bool:
    fn = (fn or "").lower()
    return fn.endswith((".md", ".mdx", ".rst"))

def is_test_file(fn: str) -> bool:
    fn = (fn or "").lower()
    base = os.path.basename(fn)
    return (
        "/__tests__/" in fn
        or "/test/" in fn
        or "/tests/" in fn
        or base.endswith((".test.js", ".test.jsx", ".test.ts", ".test.tsx",
                          ".spec.js", ".spec.jsx", ".spec.ts", ".spec.tsx"))
        or base.startswith("test_")
    )

def is_code_file(fn: str) -> bool:
    fn = (fn or "").lower()
    return fn.endswith((".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"))

def only_whitespace_changes(diff_text: str) -> bool:
    lines = [ln for ln in (diff_text or "").splitlines() if ln and ln[0] in "+-"]

    if not lines:
        return False

    stripped = [re.sub(r"[ \t;]+", "", ln[1:]) for ln in lines]
    return all(s == "" for s in stripped)

def extract_symbol_from_diff(diff_text: str) -> str:
    dt = diff_text or ""

    m = re.search(
        r"@@.*?(?:function\s+([a-zA-Z_]\w*)\s*\(|class\s+([A-Z]\w*)\b|interface\s+([A-Z]\w*)\b|"
        r"export\s+(?:default\s+)?function\s+([a-zA-Z_]\w*)\s*\(|"
        r"const\s+([a-zA-Z_]\w*)\s*=\s*\()",
        dt
    )
    if m:
        for i in range(1,6):
            if m.group(i):
                return m.group(i)

    additions = "\n".join(ln[1:] for ln in dt.splitlines() if ln.startswith("+"))
    
    for pattern in [
        r"\bfunction\s+([a-zA-Z_]\w*)\s*\(",
        r"\bconst\s+([a-zA-Z_]\w*)\s*=\s*\(",
        r"\bconst\s+([a-zA-Z_]\w*)\s*=\s*async\s*\(",
        r"\bclass\s+([A-Z]\w*)\b",
        r"\binterface\s+([A-Z]\w*)\b",
        r"\bexport\s+(?:default\s+)?function\s+([a-zA-Z_]\w*)\s*\("
    ]:
        m = re.search(pattern, additions)
        if m:
            return m.group(1)

    ids = re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", additions)
    stop = {
        "return","import","from","class","function","const","let","var","if","else","for","while",
        "true","false","null","undefined","async","await","export","default","new","this"
    }

    cands = [t for t in ids if t not in stop]
    if not cands:
        return ""

    from collections import Counter
    return Counter(cands).most_common(1)[0][0]

def detect_fix_type(diff_text: str, llm_label: str, filename: str) -> str:
    llm = (llm_label or "").lower()
    fn = (filename or "").lower()
    diff = (diff_text or "").lower()

    # check file type
    if is_docs_file(fn):
        return "docs update"
    if is_test_file(fn):
        return "test stabilization"
    if not is_code_file(fn) and not is_docs_file(fn):
        if "eslint" in diff or "prettier" in diff:
            return "formatting"
        return llm_label.strip() or "configuration change"

    # heuristics for js and ts code
    if re.search(r"==\s*null|===\s*null|typeof\s+\w+\s*===?\s*['\"]undefined['\"]", diff) \
       or "?. " in diff or "?." in diff or "??" in diff:
        return "null/undefined check"

    if re.search(r"\btry\s*{", diff) and re.search(r"\bcatch\s*\(", diff):
        return "exception handling"

    if re.search(r"\.length\s*[<>]=?\s*\d+", diff) or re.search(r"index\s*[<>]=?\s*\d+", diff):
        return "bounds check"

    if re.search(r"[\+\-]\s*1", diff) and re.search(r"\b(index|idx|i|j)\b", diff):
        return "off-by-one fix"
    if re.search(r"\b<=\b.*\b<\b|\b<\b.*\b<=\b|\b>=\b.*\b>\b|\b>\b.*\b>=\b", diff):
        return "comparison correction"

    if "===" in diff or "==" in diff:
        return "equality strictness"

    if re.search(r"\basync\s+function\b|\bawait\b|\.\s*catch\s*\(", diff):
        return "async/promise handling"

    if re.search(r"^\+\s*import\s+", diff, flags=re.MULTILINE) or \
       re.search(r"^\+\s*export\s+", diff, flags=re.MULTILINE):
        return "import/export fix"

    if fn.endswith((".ts",".tsx")) and (
        re.search(r"\binterface\b|\btype\b|\bimplements\b|<\w+>", diff) or " as " in diff
    ):
        return "type fix"

    if "eslint-disable" in diff or "prettier-ignore" in diff or only_whitespace_changes(diff_text):
        return "formatting"

    if "null" in llm or "undefined" in llm:
        return "null/undefined check"
    if "off-by-one" in llm:
        return "off-by-one fix"
    if "bounds" in llm:
        return "bounds check"
    if "type" in llm:
        return "type fix"
    if "import" in llm or "export" in llm:
        return "import/export fix"
    if "test" in llm:
        return "test stabilization"
    if "format" in llm or "whitespace" in llm or "prettier" in llm or "eslint" in llm:
        return "formatting"

    return llm_label.strip() or "bug fix"

def build_rectified(filename: str, diff_text: str, llm_label: str) -> str:
    fbase = file_basename(filename)
    symbol = extract_symbol_from_diff(diff_text)
    fix_type = detect_fix_type(diff_text, llm_label, filename)

    target = f"`{symbol}`" if symbol else fbase
    return f"{fix_type.capitalize()} for {target}. ({fbase})"

def main():
    df = pd.read_csv("bugfix_files.csv", keep_default_na=False, na_filter=False)
    for col in ["filename","diff_text","llm_inference_fix_type","message"]:
        if col not in df.columns:
            df[col] = ""

    df["rectified_message"] = df.apply(
        lambda r: build_rectified(
            r.get("filename",""),
            r.get("diff_text",""),
            r.get("llm_inference_fix_type",""),
        ),
        axis=1
    )

    df.to_csv("bugfix_files_rectified.csv", index=False, quoting=csv.QUOTE_ALL, quotechar='"', escapechar='\\', doublequote=True)

if __name__ == "__main__":
    main()
