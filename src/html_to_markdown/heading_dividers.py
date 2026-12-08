"""Repair converter-generated heading dividers without changing document content."""
import re


def repair_heading_dividers(text, add_missing_h2=False, *, add_missing_second_level=False):
    lines = text.splitlines(keepends=True)
    nl = "\r\n" if "\r\n" in text else "\n"
    protected = set()
    if (len(lines) > 1 and lines[0].lstrip("\ufeff").strip() == "---"
            and any(re.match(r"^[A-Za-z_][\w-]*:", line) for line in lines[1:5])):
        for i in range(1, len(lines)):
            if lines[i].strip() in {"---", "..."}:
                protected.update(range(i + 1))
                break
    fence = None
    for i, line in enumerate(lines):
        if i in protected:
            continue
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if fence:
            protected.add(i)
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence):
                fence = None
        elif marker:
            fence = marker[1]
            protected.add(i)

    def spacer(i):
        value = lines[i].strip()
        return not value or bool(re.fullmatch(r'(?:<a\b[^>]*></a>\s*)+|<!--.*-->', value))

    def heading(i):
        return i not in protected and re.match(r"^#{1,6}\s+", lines[i])

    levels = sorted({len(lines[i]) - len(lines[i].lstrip("#"))
                     for i in range(len(lines)) if heading(i)})
    target_level = (levels[1] if len(levels) > 1 else None) if add_missing_second_level else (2 if add_missing_h2 else None)

    removals, insertions = set(), {}
    for i in range(len(lines)):
        if not heading(i):
            continue
        before = i - 1
        while before >= 0 and before not in protected and spacer(before):
            before -= 1
        misplaced = False
        if before >= 0 and before not in protected and lines[before].strip() == "---":
            previous = before - 1
            while previous >= 0 and previous not in protected and spacer(previous):
                previous -= 1
            if previous < 0 or not heading(previous):
                removals.add(before)
                misplaced = True
        after = i + 1
        while after < len(lines) and after not in protected and spacer(after):
            after += 1
        has_divider = after < len(lines) and after not in protected and lines[after].strip() == "---"
        level = len(lines[i]) - len(lines[i].lstrip("#"))
        if (misplaced or level == target_level) and not has_divider:
            prefix = "" if lines[i].endswith(("\n", "\r")) else nl
            insertions[i] = prefix + nl + "---" + nl + nl
    return "".join(line + insertions.get(i, "") for i, line in enumerate(lines) if i not in removals)
