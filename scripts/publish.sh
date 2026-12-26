#!/usr/bin/env bash
# publish.sh "message" path...   Commits what an agent wrote and pushes it.
# Agents may finish together, so on a collision both activity logs are joined and the push is tried again.
set -euo pipefail
message=$1; shift
git config user.name "signal-agent"
git config user.email "signal-agent@users.noreply.github.com"
git add -A -- "$@"
if git diff --cached --quiet; then echo "Nothing new to publish"; exit 0; fi
git commit -qm "$message"
for try in 1 2 3 4 5; do
  git push -q origin HEAD:main && exit 0
  sleep $((try * 3))
  cp web/data/activity.json /tmp/ours.json
  git fetch -q origin main
  git show origin/main:web/data/activity.json > /tmp/theirs.json
  git rebase -q -X theirs origin/main   # "theirs" is this agent's own commit
  python - <<'PY'
import json
seen, rows = set(), []
for name in ("ours", "theirs"):
    for e in json.load(open(f"/tmp/{name}.json")):
        key = (e["at"], e["layer"], e["title"], e["detail"])
        if key not in seen:
            seen.add(key)
            rows.append(e)
rows.sort(key=lambda e: e["at"], reverse=True)
open("web/data/activity.json", "w").write(json.dumps(rows[:300], indent=1, ensure_ascii=False) + "\n")
PY
  git add web/data/activity.json
  git diff --cached --quiet || git commit -q --amend --no-edit
done
echo "::error::Could not publish after five tries"; exit 1
