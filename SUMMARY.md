# Corners: the first 10 seconds

**One-page summary** · [Full project](README.md) · [Coach report](outputs/stage5/coach_report.pdf)

**The question.** What should a team do in the 10 seconds after a corner is taken?

**The answer.** No delivery is clearly the most dangerous. Whichever a team chooses, it should set up to win the second ball, both to shoot again and to avoid a counter-attack.

**The evidence.** 1,354 corners from 147 matches at Euro 2024, Copa América 2024 and the 2022 World Cup.

| | Result | How sure? |
|---|---|---|
| **Second ball: shots** | 28.4% led to a shot when the attack won it, 0.8% when the defence did | Clear, but partly automatic |
| **Second ball: risk** | 28.8% became a counter-attack when the defence won it, 3.3% when the attack did | Clear |
| **Outswinger or inswinger** | Outswingers led to more shots (37.9% against 27.1%), with almost the same xG | Shots clear, xG not clear |
| **Short corners** | Fewest counter-attacks (2.5%), but lower xG | Counters clear, xG weak |
| **First contact** | Most of its link with shots is the first header itself | Later shots not clear |

**What a coach could try**
1. Fill the central area just outside the box, where 38.8% of second balls were won.
2. React at once when the defence wins the second ball.
3. Practise both outswingers and inswingers, and choose on what suits the players.
4. Keep a short corner for moments when avoiding a counter-attack matters most.

**How it was done.** The analysis is in SQL (SQLite), with Python for loading, resampling and charts. Whole matches were redrawn 10,000 times to get 95% intervals. The rules are tested on small invented plays with known answers.

**What it cannot say.** These are links, not causes. It uses only events on the ball, not player positions, so it cannot show how teams set up. It covers international tournaments, not club football. The training ideas have not been tested.

Data: StatsBomb open data.
