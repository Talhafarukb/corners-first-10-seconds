"""Stage 5: build the one-page coach report (PDF and PNG).

No result is typed in by hand. Every number is read from a saved CSV file with
number(), which also writes it to outputs/stage5/report_numbers.csv with its source.
"""
import textwrap

import matplotlib
matplotlib.use("Agg")  # draw to files, no window needed
import matplotlib.pyplot as plt
import pandas as pd

from config import OUTPUT_DIR, ROOT

FOLDER = OUTPUT_DIR / "stage5"
BLUE, ORANGE = "#257de0", "#f47230"          # corner-taking team, opponents
INK, GREY, LIGHT = "#191919", "#666666", "#e4e4e4"
LEFT, RIGHT = 0.07, 0.93                     # page margins

plt.rcParams["font.family"] = ["Segoe UI", "Arial", "DejaVu Sans"]
plt.rcParams["pdf.fonttype"] = 42            # keep text selectable in the PDF

RATES = "stage4/e1_rates_with_intervals.csv"
DIFFERENCES = "stage4/e2_differences.csv"
SHOT, QUALITY = "corners with a shot, %", "xG per 100 corners"
COUNTER, SECOND_SHOT = "counter-attack within 20s, %", "shot after the second ball, %"

used_numbers = []


def number(file, column, **where):
    """Read one number from a saved result file and keep a record of it."""
    table = pd.read_csv(OUTPUT_DIR / file)
    for key, value in where.items():
        table = table[table[key] == value]
    if len(table) != 1:
        raise ValueError(f"Expected 1 row in {file} for {where}, found {len(table)}")
    value = table.iloc[0][column]
    used_numbers.append({"value": value, "file": file, "column": column,
                         "row": ", ".join(str(v) for v in where.values())})
    return value


def rate(comparison, group, measure):
    """Rate, low, high and number of corners for one group."""
    return [number(RATES, column, comparison=comparison, group=group, measure=measure)
            for column in ("rate", "low", "high", "corners")]


def write(fig, x, y, text, size=9, color=INK, width=None, **style):
    if width:
        text = textwrap.fill(text, width)
    fig.text(x, y, text, fontsize=size, color=color, va="top", linespacing=1.35, **style)


def bar_chart(fig, box, title, bars, limit, unit="%"):
    """Horizontal bars. bars = [(label, colour, [rate, low, high, corners]), ...]"""
    ax = fig.add_axes(box)
    for row, (label, colour, (value, low, high, corners)) in enumerate(bars):
        ax.barh(row, value, height=0.5, color=colour)
        ax.plot([low, high], [row, row], color=INK, linewidth=1.1)
        shown = f"{value:.0f}%" if unit == "%" else f"{value:.1f}"
        ax.text(high + limit * 0.025, row, shown, va="center", fontsize=10,
                color=INK, fontweight="bold")
        ax.text(-limit * 0.025, row, f"{label}\n({corners:.0f} corners)", va="center",
                ha="right", fontsize=8, color=INK, linespacing=1.25)
    ax.set_xlim(0, limit)
    ax.set_ylim(len(bars) - 0.45, -0.55)
    ax.set_xticks([])
    ax.set_yticks([])
    for side in ("top", "right", "bottom"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color("#b5b5b5")
    finding, description = title.split("\n")
    write(fig, box[0] - 0.145, box[1] + box[3] + 0.034, finding, 10.5, fontweight="bold")
    write(fig, box[0] - 0.145, box[1] + box[3] + 0.018, description, 8.6, GREY)


def main():
    FOLDER.mkdir(parents=True, exist_ok=True)

    # ---- Read every number ----
    shots = {d: rate("delivery", d, SHOT) for d in ("Outswinger", "Inswinger", "Short")}
    quality = {d: rate("delivery", d, QUALITY) for d in shots}
    counters = {d: rate("delivery", d, COUNTER) for d in ("Inswinger", "Short")}
    second_shot = {t: rate("second ball", t, SECOND_SHOT) for t in ("attack", "defence")}
    second_counter = {t: rate("second ball", t, COUNTER) for t in ("attack", "defence")}
    first_touch = dict(comparison="delivery", measure="attack touches it first, %",
                       group_a="Outswinger", group_b="Inswinger")
    out_first = number(DIFFERENCES, "rate_a", **first_touch)
    in_first = number(DIFFERENCES, "rate_b", **first_touch)
    drop_zone = number("stage5/f2_where_second_balls_are_won.csv", "pct_of_all",
                       area="central, up to 18 yards outside the box")
    matches = number("stage5/f1_basics.csv", "matches")
    corners = number("stage5/f1_basics.csv", "corners")

    fig = plt.figure(figsize=(8.27, 11.69), facecolor="white")  # A4

    # ---- Main message ----
    write(fig, LEFT, 0.968, "ATTACKING CORNERS: THE FIRST 10 SECONDS", 9, BLUE, fontweight="bold")
    write(fig, LEFT, 0.950, "No delivery is clearly the most dangerous.\n"
          "Whichever you choose, set up to win the second ball.", 18.5, fontweight="bold")
    write(fig, LEFT, 0.884,
          f"Based on {corners:,.0f} corners in {matches:.0f} matches at Euro 2024, Copa América 2024 "
          "and the 2022 World Cup. The second ball is the loose ball after a header duel, "
          "clearance, punch, block or save. You win it by being first to get it under control.",
          9, GREY, width=118)

    # ---- Three key numbers ----
    blocks = [
        (f"{second_shot['attack'][0]:.0f}%", BLUE,
         "of corners led to a shot when the attack won the second ball. When the defence "
         f"won it: {second_shot['defence'][0]:.0f}%."),
        (f"{second_counter['defence'][0]:.0f}%", ORANGE,
         "of corners became a counter-attack when the defence won the second ball. When the attack "
         f"won it: {second_counter['attack'][0]:.0f}%."),
        (f"{shots['Outswinger'][0]:.0f}%", BLUE,
         f"of outswingers led to a shot, against {shots['Inswinger'][0]:.0f}% of inswingers. "
         "But the goals you would expect were about the same."),
    ]
    for column, (big, colour, text) in enumerate(blocks):
        x = LEFT + column * 0.295
        fig.add_artist(plt.Line2D([x, x + 0.265], [0.836, 0.836], color=colour, linewidth=2.5))
        write(fig, x, 0.831, big, 27, fontweight="bold")
        write(fig, x, 0.788, text, 9, width=39)

    # ---- Four charts ----
    names = ("Outswinger", "Inswinger", "Short")
    wide, tall = 0.27, 0.115
    bar_chart(fig, [0.215, 0.563, wide, tall], "Outswingers brought more shots\n"
              "Corners with a shot within 10 seconds",
              [(n, BLUE, shots[n]) for n in names], 50)
    bar_chart(fig, [0.655, 0.563, wide, tall], "...but not clearly more danger\n"
              "Goals you would expect from 100 corners",
              [(n, BLUE, quality[n]) for n in names], 5, unit="goals")
    bar_chart(fig, [0.215, 0.428, wide, 0.078], "Win the second ball and you often shoot\n"
              "Shot by the attack after the second ball",
              [("Attack won it", BLUE, second_shot["attack"]),
               ("Defence won it", ORANGE, second_shot["defence"])], 50)
    bar_chart(fig, [0.655, 0.428, wide, 0.078], "Lose it and they can break\n"
              "Defence reached the other half within 20 seconds",
              [("Attack won it", BLUE, second_counter["attack"]),
               ("Defence won it", ORANGE, second_counter["defence"])], 50)
    write(fig, LEFT, 0.417, "Thin black lines show the range where the true figure probably lies. "
          "Second-ball charts use only corners played in the air.", 8, GREY)

    # ---- Training ideas ----
    write(fig, LEFT, 0.385, "What to try in training", 13, fontweight="bold")
    ideas = [
        ("Fill the area just outside the box",
         f"{drop_zone:.0f}% of second balls were won in the central area up to 18 yards outside "
         "the box, more than in any other area we counted.",
         "Start each repetition with a defender heading clear. Two or three players attack the drop."),
        ("React at once when they win it",
         f"{second_counter['defence'][0]:.0f}% of the second balls won by the defence became "
         "counter-attacks.",
         "Play on for 20 seconds after every corner. Nearest player presses, others protect the middle."),
        ("Practise outswingers and inswingers",
         f"The attack touched outswingers first more often ({out_first:.0f}% against "
         f"{in_first:.0f}%), but the goals you would expect were similar.",
         "Test both with your own takers and headers. Choose on what suits them."),
        ("Keep a short corner for safer moments",
         f"{counters['Short'][0]:.0f}% of short corners led to a counter-attack, against "
         f"{counters['Inswinger'][0]:.0f}% of inswingers. They did not bring more chances.",
         "Rehearse one short routine for when avoiding a break matters most."),
    ]
    for place, (title, evidence, drill) in enumerate(ideas):
        x = LEFT + (place % 2) * 0.445
        y = 0.355 - (place // 2) * 0.108
        write(fig, x, y, f"{place + 1}. {title}", 10, fontweight="bold")
        write(fig, x, y - 0.019, "Evidence: " + evidence, 8.6, width=64)
        lines = len(textwrap.wrap("Evidence: " + evidence, 64))
        write(fig, x, y - 0.021 - lines * 0.0143, "Try: " + drill, 8.6, GREY, width=64)

    # ---- How sure are we ----
    fig.add_artist(plt.Line2D([LEFT, RIGHT], [0.128, 0.128], color=LIGHT, linewidth=1))
    write(fig, LEFT, 0.120, "How sure are we?", 9.5, fontweight="bold")
    write(fig, LEFT, 0.102,
          "These are links, not proof of cause. Teams choose their corners for a reason. Part of the "
          "second-ball gap is automatic, because you need the ball to shoot. Outswingers brought more "
          "shots at the Euros and the World Cup, but not at the Copa América. Short corners use up time "
          "before the ball is lost, which may explain some of their lower counter-attack figure. "
          "The training ideas are suggestions and have not been tested.", 8.4, GREY, width=128)
    write(fig, LEFT, 0.030, "Data: StatsBomb open data (github.com/statsbomb/open-data). "
          "Analysis and page are independent of StatsBomb.", 7.5, GREY)
    # StatsBomb asks for its logo on published work. Keep its original shape (2258 x 344).
    logo = plt.imread(ROOT / "assets" / "hudl-statsbomb-logo-default.png")
    width = 0.19
    height = width * (8.27 / 11.69) * logo.shape[0] / logo.shape[1]
    ax = fig.add_axes([RIGHT - width, 0.0145, width, height])
    ax.imshow(logo, aspect="auto", interpolation="antialiased")
    ax.axis("off")

    # No creation date, so the same data always gives an identical file
    fig.savefig(FOLDER / "coach_report.pdf",
                metadata={"Title": "Attacking corners: coach report", "CreationDate": None})
    fig.savefig(FOLDER / "coach_report.png", dpi=200)
    pd.DataFrame(used_numbers).drop_duplicates().to_csv(FOLDER / "report_numbers.csv", index=False)
    print(f"Saved coach_report.pdf and coach_report.png in {FOLDER}")


if __name__ == "__main__":
    main()
