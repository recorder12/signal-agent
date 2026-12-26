# Signal Agent

Tracks four kinds of early signal and shows the evidence behind each one.

| Layer | Question | Status |
| --- | --- | --- |
| A | Which technologies are emerging? | Planned |
| B | How is a topic spreading between communities? | Planned |
| C | Where are people starting companies? | Built |
| D | Where is supply running short? | Planned |

## How it fits together

- `signal_agent/`: Python agents, run by GitHub Actions. No agent framework.
- `prompts/`: the exact text sent to the models.
- `web/`: Next.js site. It reads results and never runs an agent.

## Rules enforced by code

- **Cross-check.** Gemini and Claude judge the same evidence separately. Code compares the answers and checks that each quote exists in the source.
- **Budget.** The highest possible price of a Claude call is reserved before the call. At $20 in a month, Claude is no longer called and results are tagged `Not cross-checked`.
- **Source errors.** A failed source keeps its last good data and is marked as an error.

## Run it

```bash
python -m unittest discover -s tests
pip install -r requirements.txt
python -m signal_agent.run layer-c

cd web && npm install && npm run dev
```

`MONGODB_URI` is optional for Layer C. Without it, results are written only to `web/data/layer_c.json`.
