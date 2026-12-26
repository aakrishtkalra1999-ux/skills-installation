# Two AI research co-founders

Same method, two kinds of evidence. Run the synthetic one first to find the right questions, then the real one to get answers.

| | Real co-founder | Synthetic co-founder |
| --- | --- | --- |
| Start it | `/real-cofounder` | `/synthetic-cofounder` |
| People | Real ones, interviewed by you | Simulated personas, interviewed by an agent called Yashita |
| Your part | Do a small sample of each step by hand; it learns from you | Pick the question and the size |
| Survey | Google Form to 200 to 300 people, live dashboard | 10,000 to 20,000 simulated answers |
| Best verdict it can give | CONFIRMED, once enough real people answer | SYNTHETIC HYPOTHESIS, always |

You can also say "use the synthetic co-founder to research: should X do Y?"

## What you do by hand (real co-founder)
1. Watch 2 or 3 podcasts and read 30 articles, and say what you took from each. It then does the next 29 podcasts and 300 articles your way.
2. Write 7 or 8 discussion guide questions. It writes the full guide.
3. Run the interviews and focus groups, and code the first one. It codes the rest.
4. Share the Google Form.

## Where things are
Each project in `projects/` has the same five folders: `1_secondary` (seven research folders and `insights.csv`), `2_guide`, `3_fieldwork`, `4_survey`, `5_results` (open `dashboard.html`).

- [METHOD.md](METHOD.md): the research method and its rules
- `mr.py`: all statistics and rule checks. `python mr.py --help` lists the commands
- `../.claude/agents/`: the instructions for both co-founders and Yashita

## Rules enforced in code
- A fact without a link becomes an assumption.
- A quote that is not word for word in the transcript is thrown out.
- A real project refuses synthetic data.
- Synthetic results never read as confirmed, whatever the sample size.
- Real results stay TENTATIVE until answers reach 8 times the number of survey variables.

## Before you save real data here
This repository is public on GitHub. Make it private before adding real transcripts or survey answers.

## First set-up on a new machine
`pip install -r requirements.txt`, then `python -m pytest -q`.
