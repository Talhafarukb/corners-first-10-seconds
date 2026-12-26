# What should a team do in the 10 seconds after a corner?

**Main finding: no corner delivery is clearly the most dangerous. Whichever a team chooses, the biggest gap is linked to the second ball.**

- When the attack won the second ball, 28.4% of corners led to a shot. When the defence won it, 0.8% did.
- When the defence won the second ball, 28.8% of corners became a counter-attack. When the attack won it, 3.3% did.
- Outswingers led to a shot more often than inswingers (37.9% against 27.1%), but expected goals (xG) were almost the same: 3.28 and 3.35 per 100 corners.

Part of the second-ball gap is automatic, because a team needs the ball to shoot. All results are links, not proof of cause.

![Coach report](outputs/stage5/coach_report.png)

[Coach report (PDF)](outputs/stage5/coach_report.pdf) · [One-page summary](SUMMARY.md)

## The three questions

| Question | Answer | How sure? |
|---|---|---|
| Which delivery leads to more chances? | Outswingers lead to more shots than inswingers: +10.8 points (95% interval 4.8 to 16.7). | Clear overall, at Euro 2024 and at the 2022 World Cup. Not seen at the Copa América. |
| | There is no clear xG difference between them: −0.06 per 100 corners (−1.05 to 0.92). | Not clear. The tournaments disagree. |
| | Short corners have lower xG than both. | Weak. The intervals almost touch zero. |
| How much does first contact matter? | A shot follows 74.5% of the time when the attack touches the ball first, and 13.9% when the defence does. Most of the gap is the first header itself. For later shots it is 17.7% against 13.9%. | The total gap is clear. The gap for later shots is not. |
| How much does the second ball matter? | Shots: +27.6 points when the attack wins it, not the defence (22.0 to 32.9). | Clear, but partly automatic. |
| How often does the defence break? | After 6.1% of corners within 20 seconds, and least often after short corners (2.5%). | Short corners have clearly fewer than inswingers (7.2%) and outswingers (6.5%). |

## Data

[StatsBomb open data](https://github.com/statsbomb/open-data): men's Euro 2024, Copa América 2024 and World Cup 2022. That is 147 matches and 1,354 corners. The version is fixed to commit `4b73468`, so the results can be repeated exactly. Raw data is downloaded by the code and is not stored in this repo.

## How to run it

You need Python 3.10 and about 1 GB of free disk space.

```
pip install -r requirements.txt
python run_all.py
```

The first run downloads the data. Use `python -m pytest` to run only the tests.

## Method

1. **Load** every event into SQLite and check for gaps, duplicates and wrong scores.
2. **Build one row per corner** in SQL: delivery, first contact, second ball, shots, xG and counter-attacks.
3. **Compare** the groups. What a team can choose (delivery) is kept apart from what happens next (first contact and second ball).
4. **Test reliability** by redrawing whole matches 10,000 times, and by splitting the results by tournament and score. Groups with fewer than 50 corners are marked "too small".
5. **Report** the results on one page. Every result is read from a saved file.

### Definitions

| Term | Rule |
|---|---|
| Corner | A pass with type "Corner", plus 6 corners hit straight at goal, which StatsBomb stores as shots. |
| Window | 10 seconds. It ends early at a goal, a new corner, another restart or the end of the half. |
| Short corner | A pass under 25 yards. Few corners are 20 to 25 yards long, so this is a natural gap. Short corners also had the lowest shot rate and xG of the three main types with cut-offs of 15, 20 and 30 yards. |
| First contact | The first real touch by anyone except the taker. StatsBomb "Incomplete" receipts and "Shot Faced" do not count, because the player never touched the ball. |
| Second ball | Only exists if the first contact was contested or did not control the ball. The winner is the next team to control it. Another clearance or a failed pass does not count as control. |
| Counter-attack | The defending team has the ball under control in the other half within 20 seconds. Only 5 did so within 10 seconds, against 82 within 20. |
| xG | Shots in one window are combined as 1 − (1 − xG₁)(1 − xG₂)…, so one attack cannot exceed 1. |
| Coordinates | StatsBomb shows each team attacking towards x = 120, so the defending team is flipped. |

First-contact and second-ball results use only the 1,075 corners played in the air. On short and ground corners, the attack gets the first touch almost automatically.

## Limitations

- **Links, not causes.** Teams choose a corner type because of their players, the opponent and the score.
- **Player positions not used.** This analysis uses only events on the ball, so it cannot show how many players each team left back. StatsBomb also publishes player positions (360 data) for Euro 2024 and World Cup 2022, but not for Copa América 2024. That is a natural next step.
- **International tournaments only.** Club teams have more time to practise corners, so their results may differ.
- **Teams appear more than once.** Resampling matches does not fully allow for this. Removing any one team did not change the outswinger result.
- **Many comparisons.** Some borderline "clear" results could be luck. The large differences are safer.
- **Short corners use up time.** This may explain part of their lower counter-attack rate.
- **Penalties.** 4 corners led to a penalty foul in the window. The kicks come later, so they are not counted as shots.
- **Second-ball rule.** Counting failed passes as control would change 56 of 817 loose balls.
- **Training ideas are suggestions.** They follow from the evidence but have not been tested.

## Project files

```
run_all.py            runs everything
sql/                  the analysis, in numbered and commented SQL files
src/                  Python for downloading, loading, resampling and the report
tests/                small invented plays with known answers, plus checks on the real data
assets/               StatsBomb logo, used for the credit
outputs/              every result as a CSV file, by stage
outputs/stage2/ten_corners.txt    10 corners event by event, to check by hand
```

## Credit

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/hudl-statsbomb-logo-reversed.png">
  <img src="assets/hudl-statsbomb-logo-default.png" alt="Hudl StatsBomb" width="300">
</picture>

Data: StatsBomb. This project is independent of StatsBomb.
