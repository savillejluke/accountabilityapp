# Notes

## Limits check (Dec 20 2026, repo block slop session)
- His ask, Dec 19 2026: "How can we make up a new hard coded system that bans Claude or like flags lesser things". His rule, same day: "do not write blocks like specifically stuff that limits the app behind the user's back."
- `tools/limits/limitscan.py` is the same plain-Python scanner as Daybook's. It splits text into sentences and marks each RED or YELLOW. `python3 tools/limits/limitscan.py rules` prints every word list and rule it uses.
- RED: a ban or a "can't / isn't offered / doesn't" premise that shuts off a site, app, feature or approach; any limit that cites terms, policy, law or bot limits; any line telling Claude to write guards, rules, hooks or bans on its own. YELLOW: any other limit word, the how-to kind. GREEN: the line quotes him with "his words" or "Opie said" and a date.
- `.claude/settings.json` runs `limitscan.py hook` before every Write, Edit, MultiEdit, NotebookEdit and Bash in Claude Code. RED is denied and Claude is told to tell him instead. YELLOW goes through, is logged in `.claude/limits-queue/`, and Claude must push-notify him before it can finish (`limitscan.py stop`). Writes to the check's own files ask him first.
- `.github/workflows/limits.yml` runs the scanner tests and `limitscan.py ci` on every push and pull request; it fails on a RED line the push adds. It runs only on branches that contain the file, so it covers other branches once this one is merged.
- Speed: the hook adds about 75 ms to each Write, Edit and Bash call in Claude Code. The app is unchanged.
- Nothing found in this repo was changed. Every limit found is on his review page and in REVIEW-limits.md on Daybook's `claude/repo-block-slop` branch, for his call.
