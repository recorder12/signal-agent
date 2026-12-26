# Signal Agent: notes for Claude Code

- Python agents in `signal_agent/`, prompts in `prompts/*.md`, Next.js site in `web/`. No agent framework: keep it that way.
- Test: `python -m unittest discover -s tests`. Build: `cd web && npm run build`. Run both before a commit.
- Layers: 1 Technology (built: papers and filings), 2 Spread, 3 Formation (built), 4 Bottlenecks. The site only reads `web/data/*.json`; agents write it.
- Every Claude and Gemini API call goes through its own `Budget` ($20 a month each, hard cap). Never add a call that skips it. Prices live in `pricing.py`.
- A failed source is an error, never a trend. Never invent data, activity entries or past runs.
- Site text is English, plain and short. Say "applications", not "startups", for Census data.
- Secrets go in GitHub Secrets or Vercel settings, never in the repository. This repository is public.
