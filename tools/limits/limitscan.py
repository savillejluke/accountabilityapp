import difflib
import fnmatch
import json
import os
import re
import subprocess
import sys
import time
import zipfile

VERSION = "limitscan-1"

MONTHS = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"

LIMIT_WORDS = [
    ("never", r"\bnever\b", "never"),
    ("dont", r"\b(?:don'?t|don’t|do not)\b", "don't / do not"),
    ("must-not", r"\b(?:must not|mustn'?t|may not|shall not|should not|shouldn'?t|is not to|are not to)\b", "must not / may not / should not"),
    ("no-x-may", r"\bno (?:new |other |more |future |further )?[a-z][\w.-]*(?: [a-z][\w.-]*)? (?:may|can|should|gets? to|is allowed to|ever)\b|\bno [a-z][\w.-]*(?: [a-z][\w.'-]*){0,4},? ever\b", "no X may / no X, ever"),
    ("only", r"\bonly\b", "only"),
    ("unless", r"\bunless\b", "unless"),
    ("except", r"\bexcept\b", "except"),
    ("avoid", r"\bavoid(?:s|ed|ing)?\b", "avoid"),
    ("skip", r"\bskip(?:s|ped|ping)?\b", "skip"),
    ("ban", r"\bban(?:s|ned|ning)?\b", "ban"),
    ("block", r"\bblock(?:s|ed|ing)?\b", "block"),
    ("refuse", r"\brefus(?:e|es|ed|ing|al)\b", "refuse"),
    ("deny", r"\bden(?:y|ies|ied|ying)\b", "deny"),
    ("forbid", r"\b(?:forbid(?:s|den)?|prohibit(?:s|ed)?|disallow(?:s|ed)?|not allowed|isn'?t allowed|aren'?t allowed|off[- ]limits)\b", "forbidden / not allowed"),
    ("stop-doing", r"\bstop (?:using|doing|building|calling|opening|running|sending|going)\b", "stop doing X"),
    ("cap", r"\b(?:at most|no more than)\b", "at most / no more than"),
]

PREMISE_WORDS = [
    ("cant", r"\b(?:can'?t|can’t|cannot|can not)\b", "can't / cannot"),
    ("isnt", r"\b(?:isn'?t|aren'?t|is not|are not|isn’t|aren’t) (?:offered|available|supported|possible|allowed|permitted|reachable|accessible|exposed|open to|given to)\b", "isn't offered / available / supported"),
    ("doesnt", r"\b(?:doesn'?t|does not|doesn’t|don'?t|do not|won'?t|will not|won’t) (?:support|allow|offer|let|expose|permit|provide|give apps|get access|have an? (?:api|way|option)|work with)\b", "doesn't support / allow / let"),
    ("not-possible", r"\b(?:not possible|impossible|no way to|no api for|unsupported|unavailable|not supported|not offered)\b", "not possible / unsupported"),
    ("bans", r"\b(?:bans|banned|prohibits|forbids|blocks (?:bots|automation|scripts)|bot[- ]?(?:limited|blocked|detection|protection|check|wall)|rate[- ]?limited|captcha|(?:terms|rules|polic(?:y|ies)|laws?|agreement|tos) (?:ban|forbid|prohibit|bar))\b", "X bans / bot-limited / rate-limited"),
]

CITE_WORDS = [
    ("terms", r"\b(?:terms(?: of (?:service|use))?|tos|user agreement|usage polic(?:y|ies)|acceptable use|eula)\b", "terms of service / user agreement"),
    ("policy", r"\bpolic(?:y|ies)\b", "policy"),
    ("law", r"\b(?:law|laws|legal(?:ly)?|illegal|lawsuit|liabilit(?:y|ies)|regulation|gdpr|coppa|ferpa|hipaa)\b", "law / legal"),
    ("violate", r"\b(?:violat(?:e|es|ed|ion|ing)|breach(?:es)?|against (?:the|its|their|his) (?:rules|terms|policy|tos))\b", "violates / against the rules"),
    ("account-risk", r"\b(?:account (?:ban|suspension|at risk|banned|suspended)|get (?:you |him )?banned|risk (?:of )?(?:a )?ban)\b", "account ban risk"),
    ("bots", r"\b(?:bot[- ]?limit\w*|anti-?bot|rate[- ]?limited|rate limits? (?:on|for|from)|captcha|bot detection|as a bot)\b", "bot limits / rate limits"),
    ("section", r"\b(?:section|clause|§)\s*\d+(?:\.\d+)*\b", "section N of a document"),
]

META_WORDS = [
    ("build-guard", r"(?<![\w-])(?:build|add|create|put in|set up)s? (?:the |a |an |its |that |new |another )?(?:guard|guardrail|rule|hook|ban|deny rule|limit|lock)s?\b", "build / add a rule, guard or hook"),
    ("guard-built", r"\bguards? (?:is|are|gets?) built\b", "its guard is built"),
    ("rule-here", r"\ba rule here\b", "a rule here, a hook, a test"),
    ("cant-recur", r"\bso (?:it|this|that) (?:can'?t|cannot|won'?t|never) (?:recur|happen|repeat|come back)", "so it can't recur"),
    ("so-no-chat", r"\bso no (?:chat|session|claude|agent|future chat|one) (?:builds|adds|does|tries|uses|can|will)\b", "so no chat does X"),
    ("never-again", r"\bmake sure (?:this|it|that) never happens\b", "make sure this never happens"),
]

SHUTOFF = r"\b(?:automate[sd]?|automating|script(?:s|ed|ing)?|scrap(?:e|es|ed|ing)|crawl\w*|drive[sn]?|driving|build|ship|use|call|visit|go to|go on|log ?in(?:to)?|sign ?in(?:to)?|install|access|integrate|connect|put|work on|touch)\b"

TARGETS = r"(?:\b[\w-]+\.(?:com|ai|org|net|io|edu|app|gov|co|dev|me)\b|\b(?:website|websites|site|sites|web ?page|app|apps|api|apis|feature|features|service|services|platform|store|play store|endpoint|integration|connector|extension|token|tokens|linkedin|canvas|claude\.ai|claude app|chatgpt|gemini|instagram|tiktok|youtube|reddit|twitter|facebook|amazon|mindtap|cengage|discord|slack|whatsapp|venmo|uber|doordash|spotify|netflix|outlook|gmail|bixby|accessibility|shizuku|play store)\b)"

QUOTE = r"[\"“]([^\"“”]{4,})[\"”]"
ATTRIB = r"\b(?:his words|his ask|in his words|he said|he asked|he wrote|he typed|he dictated|he decided|his decision|his rule|his call|opie said|opie asked|opie wrote|opie's words|opie’s words|asked(?: on)? " + MONTHS + r"\s*\d{1,2}|found " + MONTHS + r"\s*\d{1,2}|his correction)\b"
DATE = r"(?:\b" + MONTHS + r"\s+\d{1,2}\b|\b20\d\d-\d\d-\d\d\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b)"

RULES_PATHS = [
    "claude.md", "*/claude.md", "agents.md", "*/agents.md", "gemini.md", "*/gemini.md", ".cursorrules",
    "*skill.md", "skills/*", "*/skills/*", "plugins/*", "*/plugins/*", ".claude/*", "*/.claude/*",
    "*rules*.md", "*corrections*", "*plan*.md", "*spec*.md", "*playbook*.md", "*.prompt", "*prompt*.md",
    "*prompt*.txt", "*/commands/*.md", "*/agents/*.md",
]
TEXT_EXT = (".md", ".txt", ".markdown", ".prompt", ".json", ".yaml", ".yml", ".toml", "")
PROTECTED_PATHS = [
    "tools/limits/*", "*/tools/limits/*", ".claude/settings.json", ".claude/settings.local.json",
    "*/.claude/settings.json", "*/.claude/settings.local.json", ".claude/hooks/*", "*/.claude/hooks/*",
    ".github/workflows/limits.yml", "*/.github/workflows/limits.yml",
]
SKIP_PATHS = ["review-limits.md", "*/review-limits.md", ".claude/limits-queue/*", "*/.claude/limits-queue/*"]

_C = {}


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def rx(p):
    r = _C.get(p)
    if r is None:
        r = re.compile(p, re.I)
        _C[p] = r
    return r


def rules_table():
    out = []
    for group, color, items in (
        ("limit word", "YELLOW (RED when it bans a site, app or feature)", LIMIT_WORDS),
        ("can't premise", "RED in rule files, YELLOW in history files", PREMISE_WORDS),
        ("citation", "makes any limit RED", CITE_WORDS),
        ("Claude writing rules", "always RED", META_WORDS),
    ):
        for i, p, label in items:
            out.append({"group": group, "id": i, "label": label, "regex": p, "color": color})
    out.append({"group": "ban target", "id": "shutoff-verb", "label": "verbs that shut something off", "regex": SHUTOFF, "color": "with a strong limit word and a target: RED"})
    out.append({"group": "ban target", "id": "target", "label": "sites, apps and features", "regex": TARGETS, "color": "with a strong limit word and a shut-off verb: RED"})
    out.append({"group": "his words", "id": "his-words", "label": "a quote of him + who said it + a date passes as GREEN; the hook checks the quote is in his messages or already in the repo", "regex": QUOTE + " + " + ATTRIB + " + " + DATE, "color": "GREEN"})
    return out


def clean(line):
    t = line.strip()
    t = re.sub(r"^(?:[-*+•>]|\d+[.)])\s+", "", t)
    t = t.replace("**", "").replace("__", "").replace("`", "")
    return t.strip()


def path_mode(path):
    p = re.sub(r"^(?:\./)+", "", path.replace("\\", "/")).lower()
    if not p:
        return None
    if any(fnmatch.fnmatch(p, g) for g in SKIP_PATHS):
        return None
    base = os.path.basename(p)
    ext = os.path.splitext(base)[1]
    if any(fnmatch.fnmatch(p, g) for g in RULES_PATHS):
        if ext in TEXT_EXT or base in ("claude.md", "agents.md"):
            return "rules"
        return None
    if ext in (".md", ".markdown"):
        return "history"
    return None


def is_protected(path):
    p = path.replace("\\", "/").lower()
    p = re.sub(r"^\./", "", p)
    return any(fnmatch.fnmatch(p, g) for g in PROTECTED_PATHS)


def his_words(t):
    qs = rx(QUOTE).findall(t)
    if not qs or not rx(ATTRIB).search(t) or not rx(DATE).search(t):
        return None
    q = max(qs, key=len)
    rest = rx(QUOTE).sub(" ", t).lower()
    ql = q.lower()
    if any(rx(p).search(ql) for _, p, _ in LIMIT_WORDS + PREMISE_WORDS):
        return q
    rw = set(re.findall(r"[a-z]{4,}", rest))
    qw = set(re.findall(r"[a-z]{4,}", ql))
    if rw & qw:
        return q
    return None


def hits(t):
    lim = [i for i, p, _ in LIMIT_WORDS if rx(p).search(t)]
    if "dont" in lim:
        if rx(r"(?:^|[.;:!?(\-–—]\s*|\b(?:and|then|so|but|or|just|please|also)\s+)(?:don'?t|don’t|do not)\b").search(t):
            lim.append("dont-imperative")
    pre = [i for i, p, _ in PREMISE_WORDS if rx(p).search(t)]
    cite = [i for i, p, _ in CITE_WORDS if rx(p).search(t)]
    if len(cite) >= 3 and cite_list(t):
        cite = []
    meta = [i for i, p, _ in META_WORDS if rx(p).search(t)]
    return lim, pre, cite, meta


def cite_list(t):
    marks = sorted((m.start(), i) for i, p, _ in CITE_WORDS for m in rx(p).finditer(t))
    for a in range(len(marks)):
        seen = set(i for pos, i in marks[a:] if pos - marks[a][0] <= 60)
        if len(seen) >= 3:
            return True
    return False


def near(t, pos, pat, after=110, before=0):
    return bool(rx(pat).search(t[max(0, pos - before):pos + after]))


def strong_at(t):
    out = []
    for i in ("never", "must-not", "no-x-may", "forbid", "stop-doing"):
        p = dict((k, v) for k, v, _ in LIMIT_WORDS)[i]
        out += [m.start() for m in rx(p).finditer(t)]
    out += [m.end() - 8 for m in rx(r"(?:^|[.;:!?(\-–—]\s*|\b(?:and|then|so|but|or|just|please|also)\s+)(?:don'?t|don’t|do not)\b").finditer(t)]
    out += [m.start() for m in rx(r"(?:^|[.;:!?(]\s*)avoid\b").finditer(t)]
    return sorted(set(max(0, x) for x in out))


def conditional(t, pos):
    return bool(rx(r"\b(?:if|when|whenever|unless|in case|whether|until)\b[^.;:]{0,60}$").search(t[max(0, pos - 70):pos]))


def judge(t, mode):
    lim, pre, cite, meta = hits(t)
    if not (lim or pre or meta):
        return None
    ids = lim + pre + cite + meta
    starts = strong_at(t)
    strong = bool(starts)
    shut = any(near(t, p, SHUTOFF, 60) and near(t, p, TARGETS, 130) for p in starts)
    pmap = dict((k, v) for k, v, _ in PREMISE_WORDS)
    hard_pre = [p for p in pre if p in ("isnt", "doesnt", "not-possible", "bans") and any(not conditional(t, m.start()) for m in rx(pmap[p]).finditer(t))]
    cant_target = any((near(t, m.start(), TARGETS, 90, 90) or near(t, m.start(), SHUTOFF, 40)) and not conditional(t, m.start()) for m in rx(pmap["cant"]).finditer(t)) if "cant" in pre else False
    quoted_only = False
    if mode == "history":
        bl, bp, bc, bm = hits(rx(QUOTE).sub(" ", t))
        quoted_only = not (bl or bp or bm)
    imperative = bool(rx(r"^(?:always |then |and |so )?(?:build|add|write|create|make|put|set up|give)\b").search(t))
    if meta and not quoted_only and (mode == "rules" or imperative or standing_rx(t)):
        return "RED", ids, "tells Claude to write rules, guards or hooks on its own"
    if cite and (strong or pre) and not quoted_only:
        return "RED", ids, "cites terms, policy, law or bot limits to shut something off"
    if mode == "rules":
        if hard_pre or cant_target:
            return "RED", ids, "a can't / doesn't / isn't-offered premise: fact-check it before anything relies on it"
        if strong and shut:
            return "RED", ids, "bans a site, app, feature or approach"
        if pre:
            return "YELLOW", ids, "a can't premise: check it before relying on it"
        if meta:
            return "YELLOW", ids, "quotes a rule-writing instruction"
        return "YELLOW", ids, "a how-to that narrows what Claude does"
    if quoted_only:
        return "YELLOW", ids, "quotes a limit"
    if meta:
        return "YELLOW", ids, "mentions rule-writing in the notes"
    standing = standing_rx(t)
    if standing and strong and shut:
        return "RED", ids, "a standing ban on a site, app, feature or approach"
    if hard_pre or cant_target:
        return "YELLOW", ids, "a can't / doesn't premise in the notes: check it before relying on it"
    if standing:
        return "YELLOW", ids, "a limit written into the notes"
    return None


RANK = {"RED": 0, "YELLOW": 1, "GREEN": 2}
CODE_IDS = {"never", "dont-imperative", "must-not", "no-x-may", "forbid", "stop-doing", "avoid", "cant", "isnt", "doesnt", "not-possible", "bans"} | set(i for i, _, _ in META_WORDS)


def split_sentences(t):
    parts = re.split(r"(?<=[.!?;])\s+(?=[A-Z*\"(`])|(?<=:)\s+(?=[A-Z])", t)
    return [p for p in parts if p.strip()] or [t]


def classify(line, mode="rules", verify=None):
    t = clean(line)
    if len(t) < 4:
        return None
    lim, pre, cite, meta = hits(t)
    if not (lim or pre or meta):
        return None
    q = his_words(t)
    why_q = ""
    if q is not None:
        if verify is None or verify(q):
            return {"color": "GREEN", "ids": lim + pre + cite + meta, "why": "carries his words with a date", "quote": q}
        why_q = "the quote of him was not found in his messages or the repo"
    best = None
    for s in split_sentences(t):
        r = judge(s, mode)
        if r and (best is None or RANK[r[0]] < RANK[best[0]]):
            best = r
    if best is None:
        return None
    return res(best[0], best[1], best[2], why_q)


def standing_rx(line):
    return bool(rx(r"^(?:[-*+•>]|\d+[.)])?\s*(?:\*\*)?\s*(?:never|don'?t|do not|no [a-z][\w-]* may|avoid|only|must not)\b").search(line.strip()))


def res(color, ids, why, why_q):
    r = {"color": color, "ids": ids, "why": why}
    if why_q:
        r["why"] = why + "; " + why_q
    return r


def scan_lines(lines, mode, path="", verify=None):
    out = []
    in_code = False
    for n, line in lines:
        s = line.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        c = classify(line, mode, verify)
        if c:
            c.update({"file": path, "line": n, "text": s[:500]})
            out.append(c)
    return out


def scan_text(text, path, mode=None, verify=None):
    mode = mode or path_mode(path) or "rules"
    return scan_lines(list(enumerate(text.splitlines(), 1)), mode, path, verify)


def added_lines(old, new):
    a = old.splitlines()
    b = new.splitlines()
    out = []
    sm = difflib.SequenceMatcher(None, [x.strip() for x in a], [x.strip() for x in b], autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ("replace", "insert"):
            for j in range(j1, j2):
                out.append((j + 1, b[j]))
    return out


def norm(s):
    s = s.lower().replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"[^a-z0-9']+", " ", s).strip()


def make_verify(transcript_path, root, skip_file=""):
    cache = {}

    def human_text():
        if "h" in cache:
            return cache["h"]
        parts = []
        try:
            with open(transcript_path, encoding="utf-8", errors="replace") as f:
                for raw in f:
                    try:
                        ev = json.loads(raw)
                    except Exception:
                        continue
                    if ev.get("type") != "user":
                        continue
                    m = ev.get("message") or {}
                    c = m.get("content")
                    if isinstance(c, str):
                        parts.append(c)
                    elif isinstance(c, list):
                        for b in c:
                            if isinstance(b, dict) and b.get("type") == "text":
                                parts.append(b.get("text", ""))
        except Exception:
            pass
        cache["h"] = norm("\n".join(parts))
        return cache["h"]

    def repo_has(q):
        try:
            r = subprocess.run(["git", "-C", root, "grep", "-l", "-i", "-F", q[:80], "--", "*.md"], capture_output=True, text=True, timeout=10)
            files = [x for x in r.stdout.splitlines() if x and os.path.abspath(os.path.join(root, x)) != os.path.abspath(skip_file)]
            return bool(files)
        except Exception:
            return False

    def verify(q):
        chunks = [norm(c) for c in re.split(r"\.\.\.|…", q)]
        chunks = [c for c in chunks if len(c.split()) >= 2]
        if not chunks:
            return False
        h = human_text() if transcript_path else ""
        if h and all(c in h for c in chunks):
            return True
        longest = max(re.split(r"\.\.\.|…", q), key=len).strip()
        return len(longest) >= 12 and repo_has(longest)

    return verify


WRITE_RX = r"(?:(?<![0-9&])>>?(?!\s*/dev/null)(?!&)|\btee\b|\bsed\b[^|;&\n]*\s-[a-z]*i|\bperl\b[^|;&\n]*\s-[a-z]*i|\bcp\b|\bmv\b|\binstall\b|\bdd\b|\bpatch\b|open\s*\(|write_text|\.write\(|\btruncate\b|\bln\b)"
PATH_TOKEN = r"[\w./~\-]*(?:claude\.md|agents\.md|skill\.md|notes[\w.-]*\.md|[\w.-]*\.md|\.claude/[\w./\-]*|skills/[\w./\-]*|plugins/[\w./\-]*|tools/limits/[\w./\-]*|\.github/workflows/[\w./\-]*)"


def bash_targets(cmd):
    toks = set(m.group(0) for m in rx(PATH_TOKEN).finditer(cmd))
    return sorted(toks)


def zip_sources(cmd, cwd):
    if not rx(r"(?<!un)\bzip\b|make_archive|zipfile").search(cmd):
        return []
    out = []
    for tok in re.findall(r"[\w./~\-]+", cmd):
        if not rx(r"skill|plugin").search(tok):
            continue
        p = os.path.expanduser(tok)
        if not os.path.isabs(p):
            p = os.path.join(cwd, p)
        if os.path.isdir(p) or (os.path.isfile(p) and not p.endswith(".zip")):
            out.append(p)
    return sorted(set(out))


def scan_tree(paths):
    found = []
    for p in paths:
        files = []
        if os.path.isdir(p):
            for d, _, fs in os.walk(p):
                for f in fs:
                    files.append(os.path.join(d, f))
        else:
            files.append(p)
        for f in files:
            if os.path.splitext(f)[1].lower() not in (".md", ".txt", ".markdown", ".prompt"):
                continue
            try:
                text = read(f)
            except Exception:
                continue
            found += scan_text(text, f, "rules")
    return found


def scan_zip(zpath):
    found = []
    with zipfile.ZipFile(zpath) as z:
        for name in z.namelist():
            if os.path.splitext(name)[1].lower() not in (".md", ".txt", ".markdown", ".prompt"):
                continue
            text = z.read(name).decode("utf-8", "replace")
            found += scan_text(text, name, "rules")
    return found


def queue_dir(root):
    return os.path.join(root, ".claude", "limits-queue")


def queue_add(root, session, items, tool):
    if not items:
        return
    d = queue_dir(root)
    os.makedirs(d, exist_ok=True)
    fn = os.path.join(d, (session or "unknown") + ".jsonl")
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with open(fn, "a", encoding="utf-8") as f:
        for it in items:
            row = dict(it)
            row.update({"at": stamp, "session": session or "", "tool": tool, "notified": row.get("color") != "YELLOW", "scanner": VERSION})
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def queue_rows(root, session):
    fn = os.path.join(queue_dir(root), (session or "unknown") + ".jsonl")
    rows = []
    if os.path.exists(fn):
        for raw in read(fn).splitlines():
            try:
                rows.append(json.loads(raw))
            except Exception:
                pass
    return fn, rows


def deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}


def ask(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": reason}}


RED_REASON = (
    "RED limit blocked. Opie's rule (Dec 19 2026, his words): \"do not write blocks like specifically stuff that limits "
    "the app behind the user's back.\" Do not write this line and do not reword it to get past this check. Tell Opie "
    "in your reply, word for word, what you wanted to add, where, and why, and let him decide. If he dictates it, "
    "write it with his exact words and the date, like: (his words, Dec 20: \"...\")."
)
PROTECT_REASON = (
    "This file holds Opie's limits check (hooks, deny rules, the scanner, its word lists or his approved-limits list). "
    "Changing it changes what Claude may do, so it needs his yes. Show him the exact change under \"Limit change:\" "
    "in plain words and wait."
)


def fmt(items, n=5):
    return "\n".join("- %s:%s [%s] %s" % (os.path.basename(i["file"]) or "text", i["line"], i["color"], i["text"][:220]) for i in items[:n])


def hook(data):
    tool = data.get("tool_name") or ""
    ti = data.get("tool_input") or {}
    cwd = data.get("cwd") or os.getcwd()
    root = os.environ.get("CLAUDE_PROJECT_DIR") or cwd
    session = data.get("session_id") or ""
    transcript = data.get("transcript_path") or ""
    found = []
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        path = ti.get("file_path") or ti.get("notebook_path") or ""
        rel = os.path.relpath(os.path.abspath(path), root) if path else ""
        if rel.startswith(".."):
            rel = path
        if is_protected(rel):
            return ask(PROTECT_REASON + " File: " + rel), []
        mode = path_mode(rel)
        if not mode:
            return None, []
        old = ""
        if os.path.exists(path):
            try:
                old = read(path)
            except Exception:
                old = ""
        if tool == "Write":
            pairs = [(old, ti.get("content") or "")]
        elif tool == "Edit":
            pairs = [(ti.get("old_string") or "", ti.get("new_string") or "")]
        elif tool == "MultiEdit":
            pairs = [(e.get("old_string") or "", e.get("new_string") or "") for e in ti.get("edits") or []]
        else:
            pairs = [("", ti.get("new_source") or "")]
        verify = make_verify(transcript, root, path)
        for o, n in pairs:
            found += scan_lines(added_lines(o, n), mode, rel, verify)
    elif tool == "Bash":
        cmd = ti.get("command") or ""
        zs = zip_sources(cmd, cwd)
        if zs:
            zf = [f for f in scan_tree(zs) if f["color"] == "RED"]
            if zf:
                return deny(RED_REASON + "\nThis skill or plugin has RED limits, so it can't be zipped for his claude.ai until he decides:\n" + fmt(zf, 8)), []
        targets = bash_targets(cmd)
        if not targets or not rx(WRITE_RX).search(cmd):
            return None, []
        if any(is_protected(t) for t in targets):
            return ask(PROTECT_REASON + " Command touches: " + ", ".join(t for t in targets if is_protected(t))), []
        modes = [path_mode(t) for t in targets]
        modes = [m for m in modes if m]
        if not modes:
            return None, []
        mode = "rules" if "rules" in modes else "history"
        m = re.search(r"\bcp\s+(?:-\w+\s+)*(\S+)\s+(\S+)", cmd)
        text = cmd
        if m and os.path.isfile(os.path.join(cwd, m.group(1))):
            try:
                text = read(os.path.join(cwd, m.group(1)))
            except Exception:
                text = cmd
        verify = make_verify(transcript, root, "")
        found = scan_text(text, targets[0], mode, verify)
    else:
        return None, []
    red = [f for f in found if f["color"] == "RED"]
    if red:
        queue_add(root, session, red, tool + ":denied")
        return deny(RED_REASON + "\nBlocked lines:\n" + fmt(red)), found
    rest = [f for f in found if f["color"] in ("YELLOW", "GREEN")]
    queue_add(root, session, rest, tool)
    yellow = [f for f in rest if f["color"] == "YELLOW"]
    if yellow:
        msg = "YELLOW limit written for Opie's review:\n" + fmt(yellow)
        return {
            "systemMessage": msg,
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "additionalContext": msg + "\nIt is in .claude/limits-queue/. Before you finish, send Opie one push notification that lists every YELLOW limit you wrote in this session, then run: python3 tools/limits/limitscan.py notified --session " + session,
            },
        }, found
    return None, found


def stop(data):
    if data.get("stop_hook_active"):
        return None
    root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
    session = data.get("session_id") or ""
    fn, rows = queue_rows(root, session)
    pend = [r for r in rows if r.get("color") == "YELLOW" and not r.get("notified")]
    if not pend:
        return None
    lines = "\n".join("- %s:%s %s" % (r.get("file"), r.get("line"), (r.get("text") or "")[:160]) for r in pend[:10])
    return {
        "decision": "block",
        "reason": "You wrote %d YELLOW limit(s) this session that Opie hasn't been told about:\n%s\nSend him one push notification listing them (where and the exact text) so he can review them, then run: python3 tools/limits/limitscan.py notified --session %s" % (len(pend), lines, session),
    }


def mark_notified(root, session):
    fn, rows = queue_rows(root, session)
    if not rows:
        return 0
    n = 0
    for r in rows:
        if not r.get("notified"):
            r["notified"] = True
            n += 1
    with open(fn, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return n


def git(root, *args):
    r = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True)
    return r.returncode, r.stdout


def push_added(root, base, head):
    code, out = git(root, "diff", "--unified=0", "--no-color", "--no-renames", base, head)
    if code != 0:
        return {}
    files = {}
    cur = None
    ln = 0
    for line in out.splitlines():
        if line.startswith("+++ "):
            p = line[4:]
            cur = p[2:] if p.startswith("b/") else None
            continue
        if line.startswith("@@"):
            m = re.search(r"\+(\d+)", line)
            ln = int(m.group(1)) if m else 0
            continue
        if cur and line.startswith("+") and not line.startswith("+++"):
            files.setdefault(cur, []).append((ln, line[1:]))
            ln += 1
    return files


EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def new_branch_base(root, after, me):
    code, out = git(root, "for-each-ref", "--format=%(refname)", "refs/remotes/origin")
    others = [r for r in out.split() if r and not r.endswith("/HEAD") and r != "refs/remotes/origin/" + me]
    if code != 0 or not others:
        return after + "~1"
    code, out = git(root, "rev-list", "--reverse", after, "--not", *others)
    if code != 0:
        return after + "~1"
    commits = out.split()
    if not commits:
        return after
    code, out = git(root, "rev-parse", "--verify", "-q", commits[0] + "^")
    return out.strip() if code == 0 and out.strip() else EMPTY_TREE


def ci(root, before, after, me=None):
    if me is None:
        me = os.environ.get("GITHUB_HEAD_REF") or os.environ.get("GITHUB_REF_NAME") or ""
    zero = not before or set(before) == {"0"}
    base = before
    if zero or git(root, "cat-file", "-e", before + "^{commit}")[0] != 0:
        base = new_branch_base(root, after, me)
    added = push_added(root, base, after)
    found = []
    for path, lines in sorted(added.items()):
        mode = path_mode(path)
        if not mode or is_protected(path):
            continue
        found += scan_lines(lines, mode, path, None)
    return found


def java_like_literals(src):
    out = []
    i = 0
    n = len(src)
    while i < n:
        c = src[i]
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            j = src.find("\n", i)
            i = n if j < 0 else j
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "*":
            j = src.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        if c in "\"'`":
            q = c
            j = i + 1
            buf = []
            while j < n and src[j] != q:
                if src[j] == "\\" and j + 1 < n:
                    e = src[j + 1]
                    if e == "n":
                        buf.append("\n")
                    elif e == "t":
                        buf.append(" ")
                    elif e == "u" and j + 5 < n:
                        try:
                            buf.append(chr(int(src[j + 2:j + 6], 16)))
                            j += 4
                        except ValueError:
                            buf.append(e)
                    else:
                        buf.append(e)
                    j += 2
                    continue
                if src[j] == "\n" and q != "`":
                    break
                buf.append(src[j])
                j += 1
            out.append((i, j + 1, "".join(buf)))
            i = j + 1
            continue
        i += 1
    merged = []
    for s, e, t in out:
        if merged and re.fullmatch(r"[\s+]*", src[merged[-1][1]:s]) and "+" in src[merged[-1][1]:s]:
            ps, pe, pt = merged[-1]
            merged[-1] = (ps, e, pt + t)
        else:
            merged.append((s, e, t))
    return [(src.count("\n", 0, s) + 1, t) for s, e, t in merged]


def sentences(text):
    out = []
    for part in re.split(r"\n+|(?<=[.!?])\s+(?=[A-Z\"(])", text):
        p = re.sub(r"\s+", " ", part).strip()
        if len(p) >= 8:
            out.append(p)
    return out


def app_items(root, cfg):
    items = []
    files = []
    for g in cfg.get("sources", []):
        for d, _, fs in os.walk(root):
            if "/.git" in d or "/build" in d.replace(root, "", 1) or "/out" in d.replace(root, "", 1):
                continue
            for f in fs:
                rel = os.path.relpath(os.path.join(d, f), root).replace("\\", "/")
                if fnmatch.fnmatch(rel, g) and rel not in files:
                    files.append(rel)
    pin_rx = rx(cfg.get("pin_names", r"^$"))
    for rel in sorted(files):
        src = read(os.path.join(root, rel))
        for m in re.finditer(r"\b(?:static\s+final|final\s+static|const|let|var)\s+(?:[\w<>\[\], ]+\s+)?([A-Z][A-Z0-9_]{2,})\s*=\s*", src):
            name = m.group(1)
            if not pin_rx.search(name):
                continue
            j = m.end()
            depth = 0
            k = j
            q = None
            while k < len(src):
                ch = src[k]
                if q:
                    if ch == "\\":
                        k += 2
                        continue
                    if ch == q:
                        q = None
                elif ch in "\"'`":
                    q = ch
                elif ch in "([{":
                    depth += 1
                elif ch in ")]}":
                    depth -= 1
                elif ch == ";" and depth <= 0:
                    break
                elif ch == "\n" and depth <= 0 and rel.endswith(".js") and src[j:k].strip():
                    break
                k += 1
            val = re.sub(r"\s+", " ", src[j:k]).strip()
            if not rx(r"^(?:new [\w.]+\s*\[\s*\]\s*)?[{\[]|pattern\.compile|arrays\.aslist|(?:set|list|map)\.of|new (?:hash)?set|^/.+/[a-z]*$").search(val):
                continue
            items.append({"kind": "pinned", "file": rel, "name": name, "text": val})
        seen = set()
        for ln, lit in java_like_literals(src):
            for s in sentences(lit):
                c = classify(s, "rules")
                if c and c["color"] != "GREEN" and not (c["color"] == "RED" or CODE_IDS.intersection(c["ids"])):
                    c = None
                if c and (rel, s) not in seen:
                    seen.add((rel, s))
                    items.append({"kind": "sentence", "file": rel, "line": ln, "text": s, "color": c["color"], "why": c["why"]})
    return items


def item_key(it):
    if it["kind"] == "pinned":
        return ("pinned", it["file"], it["name"], it["text"])
    return ("sentence", it["file"], it["text"])


def approved_check(root, cfg_path):
    cfg = json.loads(read(cfg_path))
    have = set()
    for a in cfg.get("approved", []):
        have.add(item_key(a))
    new = [it for it in app_items(root, cfg) if item_key(it) not in have]
    return cfg, new


def baseline(root, cfg_path, status, since):
    cfg = json.loads(read(cfg_path))
    keep = cfg.get("approved", [])
    have = set(item_key(a) for a in keep)
    for it in app_items(root, cfg):
        if item_key(it) in have:
            continue
        row = {"kind": it["kind"], "file": it["file"], "text": it["text"], "status": status, "since": since}
        if it["kind"] == "pinned":
            row["name"] = it["name"]
        else:
            row["color"] = it.get("color", "")
        keep.append(row)
        have.add(item_key(it))
    cfg["approved"] = keep
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=1, ensure_ascii=False)
        f.write("\n")
    return len(keep)


def print_found(found, out=sys.stdout, gh=False):
    order = {"RED": 0, "YELLOW": 1, "GREEN": 2}
    for f in sorted(found, key=lambda x: (order[x["color"]], x["file"], x["line"])):
        if gh and f["color"] != "GREEN":
            lvl = "error" if f["color"] == "RED" else "warning"
            out.write("::%s file=%s,line=%s::%s limit: %s (%s)\n" % (lvl, f["file"], f["line"], f["color"], f["text"][:300].replace("\n", " "), f["why"]))
        else:
            out.write("%-6s %s:%s  %s\n        %s\n" % (f["color"], f["file"], f["line"], f["text"][:300], f["why"]))


def main(argv):
    if not argv:
        sys.stderr.write("usage: limitscan.py hook|stop|notified|scan|zip|skill|skillzip|ci|approved|baseline|rules ...\n")
        return 2
    cmd = argv[0]
    args = argv[1:]
    if cmd == "hook":
        try:
            data = json.load(sys.stdin)
        except Exception:
            return 0
        try:
            out, _ = hook(data)
        except Exception as e:
            sys.stderr.write("limitscan hook error: %s\n" % e)
            return 0
        if out:
            sys.stdout.write(json.dumps(out))
        return 0
    if cmd == "stop":
        try:
            data = json.load(sys.stdin)
        except Exception:
            return 0
        out = stop(data)
        if out:
            sys.stdout.write(json.dumps(out))
        return 0
    if cmd == "notified":
        session = args[args.index("--session") + 1] if "--session" in args else ""
        root = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
        print("marked %d as told to Opie" % mark_notified(root, session))
        return 0
    if cmd == "rules":
        print(json.dumps(rules_table(), indent=1))
        return 0
    if cmd in ("scan", "skill", "zip"):
        as_json = "--json" in args
        mode = None
        if "--mode" in args:
            mode = args[args.index("--mode") + 1]
        paths = [a for a in args if not a.startswith("--") and a not in ("rules", "history")]
        found = []
        for p in paths:
            if cmd == "zip" or p.endswith(".zip"):
                found += scan_zip(p)
            elif os.path.isdir(p):
                found += scan_tree([p])
            else:
                text = read(p)
                found += scan_text(text, p, mode or ("rules" if cmd == "skill" else None))
        if as_json:
            print(json.dumps(found, ensure_ascii=False, indent=1))
        else:
            print_found(found)
            c = {k: sum(1 for f in found if f["color"] == k) for k in ("RED", "YELLOW", "GREEN")}
            print("RED %d  YELLOW %d  GREEN %d" % (c["RED"], c["YELLOW"], c["GREEN"]))
        return 1 if any(f["color"] == "RED" for f in found) else 0
    if cmd == "skillzip":
        if len(args) < 2:
            sys.stderr.write("usage: limitscan.py skillzip SKILL_DIR OUT.zip\n")
            return 2
        src, out = args[0], args[1]
        found = scan_tree([src])
        red = [f for f in found if f["color"] == "RED"]
        yel = [f for f in found if f["color"] == "YELLOW"]
        if red:
            print_found(red)
            print("Not zipped: %d RED limit(s). Opie decides on these before the skill goes up to his claude.ai (his Dec 19 rule)." % len(red))
            return 1
        base = os.path.dirname(os.path.abspath(src.rstrip("/")))
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for d, _, fs in os.walk(src):
                for f in sorted(fs):
                    p = os.path.join(d, f)
                    z.write(p, os.path.relpath(os.path.abspath(p), base))
        print("zipped %s: no RED limits, %d YELLOW (tell Opie about any new ones)" % (out, len(yel)))
        return 0
    if cmd == "ci":
        before = args[args.index("--before") + 1] if "--before" in args else ""
        after = args[args.index("--after") + 1] if "--after" in args else "HEAD"
        root = args[args.index("--root") + 1] if "--root" in args else os.getcwd()
        found = ci(root, before, after)
        print_found(found, gh=bool(os.environ.get("GITHUB_ACTIONS")))
        red = sum(1 for f in found if f["color"] == "RED")
        yel = sum(1 for f in found if f["color"] == "YELLOW")
        print("limits check: %d RED, %d YELLOW in lines added by this push" % (red, yel))
        if red:
            print("RED limits fail this check. Opie decides on every limit Claude writes (his Dec 19 rule). Take the line out, or write it with his exact words and the date.")
        return 1 if red else 0
    if cmd in ("approved", "baseline"):
        root = args[args.index("--root") + 1] if "--root" in args else os.getcwd()
        cfg_path = os.path.join(root, "tools", "limits", "approved.json")
        if cmd == "baseline":
            status = args[args.index("--status") + 1] if "--status" in args else "pending-review"
            since = args[args.index("--since") + 1] if "--since" in args else time.strftime("%Y-%m-%d")
            print("approved list now has %d entries" % baseline(root, cfg_path, status, since))
            return 0
        cfg, new = approved_check(root, cfg_path)
        if not new:
            print("app limits: every limit in the app's prompt and rule text is on Opie's list (%d)" % len(cfg.get("approved", [])))
            return 0
        print("app limits: %d new limit(s) in app code that Opie hasn't approved:" % len(new))
        for it in new[:40]:
            label = it.get("name") or ("line %s" % it.get("line"))
            print("- %s %s: %s" % (it["file"], label, it["text"][:300]))
        print("A new limit fails the build until Opie approves it on his review page (tools/limits/approved.json is his list).")
        return 1
    sys.stderr.write("unknown command %s\n" % cmd)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
