# Signal Agent: notes for Claude Code

- Python agents in `signal_agent/`, prompts in `prompts/*.md`, Next.js site in `web/`. No agent framework: keep it that way.
- Test: `python -m unittest discover -s tests`. Build: `cd web && npm run build`. Run both before a commit.
- Layers: 1 Technology (built: papers, company filings, funding, hiring), 2 Spread, 3 Formation (built), 4 Bottlenecks. The site only reads `web/data/*.json`; agents write it.
- Every Claude and Gemini API call goes through its own `Budget` ($20 a month each, hard cap). Never add a call that skips it. Prices live in `pricing.py`.
- Layer 1 has no list of topics. Everything new is counted (`phrases.py`, `trends.py`), and models only clean names and judge what the numbers picked. Never add preset themes.
- Keywords are also counted inside each field with 60 or more papers a week (`paper_field_weeks`). The fields come from the data.
- arXiv: use the first version date (`arXivRaw`), because the other dates change when a paper is edited.
- Changing `phrases.py` changes the counting rules, so pushing it recounts all history. Do it rarely.
- Each workflow has its own concurrency group, and agents publish with `scripts/publish.sh`. GitHub drops a waiting run when a newer one joins the same group.
- Filings are the exception to "no topics": BK chose keyword groups (`filing_topics.json`) and changes them with the Filing keywords workflow. Both models must see a real event before a filing is shown.
- Funding (`funding.py`): which raises are unusual is arithmetic. Google search results from Gemini may not be published, so web lookups use Claude's search and always show their links.
- Hiring (`hiring.py`): no model. Indeed values are an index (100 = February 2020), so never call them a number of jobs. Indeed must be named as the source. FRED is only for the supervisor.
- The weekly report may only contain numbers that are in its facts. Code removes the rest.
- Claude (Opus) is the supervisor. It gives the verdict and the orders in `supervisor.py`. Code measures first, and Claude cannot turn a failed check into a pass.
- The supervisor checks every agent against records the agent cannot write. A new agent needs a check there. If the supervisor cannot look, it says "could not check", never "passed".
- A failed source is an error, never a trend. Never invent data, activity entries or past runs.
- Site text is English, plain and short. Say "applications", not "startups", for Census data.
- Secrets go in GitHub Secrets or Vercel settings, never in the repository. This repository is public.
