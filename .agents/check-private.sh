#!/usr/bin/env bash
# Pre-commit privacy check for a public repository (AGENTS.md [R-PRIVATE]). Exit 1 on any finding.
# 1) no tracked file matches .gitignore; 2) every sensitive path class is ignored; 3) no secret in the staged diff.
cd "$(git rev-parse --show-toplevel)" || exit 1
fail=0

tracked=$(git ls-files -ci --exclude-standard)
if [ -n "$tracked" ]; then
  echo "FAIL tracked files that .gitignore should exclude (git rm --cached them):"; echo "$tracked"; fail=1
fi

for p in .env .env.local key.pem private.key docker-compose.override.yml .claude/settings.local.json; do
  git check-ignore -q --no-index "$p" || { echo "FAIL not ignored: $p"; fail=1; }
done

# Secrets in what is about to be committed
if git diff --cached -U0 -- . ':!.agents/check-private.sh' | grep -nE '^\+.*(-----BEGIN [A-Z ]*PRIVATE KEY|eyJ[A-Za-z0-9_-]{20,}\.|(JWT_SECRET|PASSWORD|API_KEY|TOKEN)=[^<[:space:]]{8,}|postgres(ql)?://[^:]+:[^@<]{6,}@)'; then
  echo "FAIL secret in the staged diff (lines above)"; fail=1
fi

# Personal emails in what is about to be committed (fixtures use example.com; the README author line is allowed)
if git diff --cached -U0 -- . ':!.agents/check-private.sh' ':!README.md' | grep -nE '^\+.*[A-Za-z0-9._%+-]+@(gmail|outlook|hotmail|yahoo|icloud|live)\.[a-z.]+'; then
  echo "FAIL personal email address in the staged diff (lines above)"; fail=1
fi

[ $fail -eq 0 ] && echo "OK privacy check: nothing sensitive tracked or staged"
[ $fail -eq 0 ]
