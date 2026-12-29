# Signal Agent

Tracks four kinds of early signal and shows the evidence behind each one.

| Layer | Question | Status |
| --- | --- | --- |
| 1 | Which technologies are emerging? | Built: every new arXiv paper by week, month, quarter and year, company filings, private raises, job postings and patent applications |
| 2 | How is a topic spreading between communities? | Built |
| 3 | Where are people starting companies? | Built |
| 4 | Where is supply running short? | Built |

## How it fits together

- `signal_agent/`: Python agents, run by GitHub Actions. No agent framework.
- `prompts/`: the exact text sent to the models.
- `web/`: Next.js site. The public pages only read results. The Admin page, for the owner, can start the workflows below.

## Rules enforced by code

- **Cross-check.** Gemini and Claude judge the same evidence separately. Code compares the answers and checks that each quote exists in the source.
- **Budget.** The highest possible price of a call is reserved before the call. Claude stops at $25 a month and Gemini at $20. When one has stopped, results are tagged `Not cross-checked`.
- **Saving.** At 60% of the budget, or when spending is on pace to pass it, third opinions from the larger Claude model stop. Evidence already judged with the same prompt and model is not sent again.
- **No chosen topics.** Layer 1 counts every phrase in every new paper. The numbers decide what is rising, in all of arXiv and inside each larger field.
- **Company filings.** Every new 8-K, 10-Q, 10-K and S-1 is searched for keyword groups. Gemini and Claude must both see a real event, and the quote must be in the filing. The owner changes the keywords with the "Filing keywords" workflow.
- **Funding.** Every new SEC Form D is stored and counted by industry. A raise is listed when it is unusual against a year of raises in the same industry. Claude searches the web for what the listed companies do and shows its sources.
- **Hiring.** Job postings by occupation from [Indeed Hiring Lab](https://github.com/hiring-lab/job_postings_tracker) (CC BY 4.0) by week, month, quarter and year, and monthly job openings by industry from the US Bureau of Labor Statistics. No model is used.
- **Spread (Layer 2).** Topics that rise slowly in small expert communities: Hacker News, Lobsters, Hugging Face, Open Robotics, PyTorch, KiCad, OpenEnergyMonitor, Lab Automation, Ethereum Research and three Stack Exchange sites, plus the blogs of 30 experts. Code counts different people, gives each topic a score by week. A study of 195 past topics (`research/`) found no early rule that beats size alone, so no topic is called a signal yet.
- **Bottlenecks (Layer 4).** What is running short, from three places read apart: producer prices of thousands of products, unfilled orders and factory use; company filings, read by two models; and news. Shows who says so, who makes it, what in Layer 1 could ease it, and what may run short next (an AI estimate).
- **Company search.** Every company that a layer names, joined by name and SEC number, with each signal and its source. Companies in more layers come first. The owner approves or hides them with a form.
- **Startups.** Young private companies from three public lists: SEC Form D, the [Y Combinator directory](https://github.com/yc-oss/api) and US research grants (SBIR and STTR). Code joins them and orders them by signs that can be counted. Up to 50 are followed every week. Claude searches for rounds, people, vision, rivals and news, and must copy the words that prove each line. Code opens the page and looks for these words, and Gemini compares claim and words. What fails is left out.
- **AI's Picks.** Once a week two analysts, Monet (Claude Opus) and Seurat (Gemini Neon), look for promising sectors in the data of all layers and on the web, choose companies in them, and bring two memos each. Every reason says if it comes from this site, from a web page or from the judgment of the AI. The site then counts what happened to each pick.
- **Investment memos.** On request, Claude Opus and Gemini Neon read the same numbered facts, write their views apart, answer each other once and give a final view. Both views are shown. A memo is private until the owner shows it to everyone.
- **Patents.** Every US patent application published on Thursdays (about 7,500 a week) is counted by keyword and official class, over three years. A keyword that also rises in papers is marked. The page shows which organisations file.
- **Weekly report.** Claude writes it from the counts. A sentence with a number that is not in the data is removed, and Gemini checks the rest.
- **Supervisor.** Claude Opus, which does none of the other work, gives the verdict and can order a new run. It cannot overrule a failed check. After every run, code compares the agents' claims with GitHub's record of runs, the original sources, a second way of counting, and the receipts of the model companies. GitHub can drop scheduled runs, so a watcher looks eight times a day and starts a missed agent.
- **Admin page.** The owner signs in to write and share memos, choose the followed companies, start an agent, change a prompt or the model of a task, hide a company, change filing keywords, and go back to an older version. The page can only start GitHub workflows. A new prompt goes live only if exactly that text was tested on questions the agents really asked and the answers still have the form the code reads. The monthly caps cannot be changed there. Rules: `signal_agent/admin.py`.
- **Source errors.** A failed source keeps its last good data and is marked as an error.

## Run it

```bash
python -m unittest discover -s tests
pip install -r requirements.txt
python -m signal_agent.run load-history   # once, a year at a time
python -m signal_agent.run layer-1
python -m signal_agent.run filings
python -m signal_agent.run funding
python -m signal_agent.run hiring
python -m signal_agent.run spread
python -m signal_agent.run shortage
python -m signal_agent.run companies
python -m signal_agent.run startups
python -m signal_agent.run patents        # needs USPTO_API_KEY and, once, load-patents
python -m signal_agent.run report
python -m signal_agent.run layer-3

cd web && npm install && npm run dev
```

Layer 1 and the report need `MONGODB_URI`, which holds the counts and the spending cap, and `GEMINI_API_KEY` and `ANTHROPIC_API_KEY`. `CONTACT_EMAIL` is required to read SEC filings: SEC asks automated readers for a contact address.

The Admin page needs two settings on Vercel: `ADMIN_PASSWORD` (12 characters or more) and `GITHUB_ADMIN_TOKEN` (a fine-grained token for this repository only, with Actions: Read and write). To read private memos on the site it also needs `MONGODB_URI`; a database user that can only read is enough.
