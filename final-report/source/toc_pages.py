"""Read the rendered PDF and write the printed page number where each chapter starts (Introduction = page 1)."""
import json, re, subprocess, sys
pdf, out = sys.argv[1], sys.argv[2]
n = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout).group(1))
text = [subprocess.run(["pdftotext", "-f", str(i), "-l", str(i), "-layout", pdf, "-"], capture_output=True, text=True).stdout
        for i in range(1, n + 1)]
pats = {"Introduction": r"^\s*1\.?\s+Introduction\s*$", "Problem Statement": r"^\s*2\.?\s+Problem Statement\s*$",
        "Literature Review": r"^\s*3\.?\s+Literature Review\s*$", "Requirements for MAS": r"^\s*4\.?\s+Requirements for MAS\s*$",
        "Methodology": r"^\s*5\.?\s+Methodology\s*$", "Technology Stack": r"^\s*6\.?\s+Technology Stack\s*$",
        "Experimental Results": r"^\s*7\.?\s+Experimental Results\s*$", "Team Responsibility": r"^\s*8\.?\s+Team Responsibility",
        "Conclusions": r"^\s*9\.?\s+Conclusions\s*$", "References": r"^\s*References\s*$", "Appendix": r"^\s*Appendix\s*$"}
phys = {}
for k, pat in pats.items():
    for i, t in enumerate(text, 1):
        if "Page No." in t:
            continue
        if re.search(pat, t, re.M):
            phys[k] = i; break
base = phys["Introduction"] - 1
m = {k: v - base for k, v in phys.items()}
m["_last"] = n - base
json.dump(m, open(out, "w"), indent=1)
print(m, "missing:", set(pats) - set(phys))
