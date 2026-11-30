# The 2-for-1 is real and coaches run it on purpose; its small edge cannot be separated from selection

With thirty-some seconds left in a quarter, a team with the ball faces a
genuine strategic fork: shoot quickly and get an extra possession before
the buzzer, or hold for the last shot and deny the opponent any reply.
Coaches disagree about this in public. A full season of play-by-play
(all 1,230 games of 2023-24) lets us ask three questions: do teams
actually play the 2-for-1, is an early first shot associated with more
points, and what happens when a team that gets the ball later holds for
the last shot? Two more NBA seasons and three WNBA seasons then test
whether the answers hold.

<div class="tiles">
<div class="tile"><div class="label">First shot at 32+ seconds</div>
<div class="value">78%</div>
<div class="sub">Of 7,221 final-minute team-periods in quarters one through three, 2023-24.</div></div>
<div class="tile"><div class="label">Launch-rate spike at 31&ndash;33s</div>
<div class="value">1.37&times;</div>
<div class="sub">201 team-periods per second, versus 147 in the 36&ndash;40 second band.</div></div>
<div class="tile"><div class="label">Net edge, comparable sample</div>
<div class="value">+0.22</div>
<div class="sub">Net points per window, first shot at 32&ndash;45 s against 20&ndash;31 s, three NBA seasons pooled; an association, not a controlled effect.</div></div>
<div class="tile"><div class="label">Corrected October 19, 2026</div>
<div class="value">15%</div>
<div class="sub">Of 2023-24 windows had wrong points until an independent feed caught an ordering bug.</div></div>
</div>

Both questions are read off the final minute of a quarter. The diagram below
marks the clock points the study uses on one real 2-for-1, and shows how the
team with the ball is sorted by what it chose.

{{svg:dg1_final_minute|The final minute of a quarter. Top: the window, the decision mark, and the 2-for-1 threshold, with one real 2-for-1 drawn on them; the team that shot early got the ball back. Bottom: how the team with the ball at the decision mark is sorted by when its possession ends. Quick teams got about one more possession; full-clock possessions, which reach 15 seconds only through a shot-clock reset, rarely did.}}

<div class="eyebrow beat">The fingerprint</div>

## A spike at 31 seconds is a decision, not basketball

The first question has a sharp answer, and it comes from a discontinuity
rather than an average. Of the 7,221 team-periods with a shot in the final
minute of quarters one through three, 78% took their first shot with 32 or
more seconds left. But that share alone is weak evidence, because a team
with the ball earlier in the window has more time in which to shoot. The strong evidence
is *where* the shots bunch: teams launch at 31–33 seconds at 201
team-periods per second, versus 147 in the 36–40 second band. That is
1.37× the rate, in the band with *fewer* natural shooting opportunities.
Nothing in the flow of a basketball game produces a spike exactly there
except a decision rule.

{{fig:fig1_first_shot_timing|When the first shot of the final minute goes up. This figure is the behavioral fingerprint: the spike at 31–33 seconds is the 2-for-1 threshold made visible, and no smooth basketball process puts it there. The discontinuity, not the 78% share, is the proof that teams deliberately play the 2-for-1.}}

<div class="eyebrow beat">The payoff</div>

## The extra possession is real; the net edge is modest

So teams do it. Is it associated with more points? Team-periods whose
first shot of the final minute came with 32 or more seconds left scored
+0.78 more points than those whose first shot came later (95% bootstrap CI
[+0.68, +0.88]). The mechanism shows up where it should, as roughly +0.94
extra field-goal attempts per window. But that raw gap mostly compares
teams that had the ball early with teams that got it late: 76% of the early
group took that first shot with 40 or more seconds left, before any 2-for-1
choice exists.

The case for holding the ball was never about your own points. It is that
holding denies the opponent a reply. So the outcome that matters is **net**
points, compared between team-periods that had the ball at similar times.
On net points, in that comparable sample, the gap is +0.24 per window in
2023-24 (95% CI [+0.03, +0.44]), and pooled over three NBA seasons it is
+0.22 [+0.10, +0.34]. That is an association, and some selection remains in
it: splitting the early group itself at 36 seconds, where both sides are
2-for-1 by the study's rule, gives a gap of about the same size,
+0.19 [+0.05, +0.34], and the gap shrinks toward zero as the window tightens
around 32 seconds. The early shot also costs a little: its effective
field-goal percentage is 0.520 against 0.556 for earlier shots, a
difference of −0.036 [−0.064, −0.009], or about −0.07 points per shot.
That cost is small next to the extra possession, but it is not zero.

{{svg:dg2_own_to_net|How the own-points headline becomes the fair comparison, one step at a time. Comparing only team-periods that had the ball at similar times removes part of the gap as selection; subtracting the opponent's reply removes about half of what is left; pooling three NBA seasons narrows the interval and leaves it above zero.}}

{{fig:fig2_efg_by_clock|Shooting efficiency by seconds left on the clock. Necessary because the standard objection to the 2-for-1 is that the early shot is a rushed, worse shot. Efficiency in the 28–35 second launch bands sits a little below the bands before it, a small cost, and far above the buzzer-beater. (The sibling shot-quality study priced this window with a full shot model: shot selection costs about −0.8 points per 100 shots, and the shots that went up made fewer than expected, 1.03 points per shot against 1.10 for shots with more time.)}}

<div class="eyebrow beat">The scouting report</div>

## Every team plays it, and the data cannot rank them

Two natural follow-ups deserve their own figures. First, who actually
hunts the 2-for-1? Every team does. Sacramento leads at 85% of its
final-minute windows, Chicago trails at 73%, and every team sits above
70%. A test that all 30 teams share one rate cannot reject it
(p = 0.096), so the data do not show that any team plays it harder than
the rest. This is a league-wide habit, not a strategy some teams run and
others refuse.

{{fig:fig3_team_2for1|Every team's 2-for-1 rate, sorted, with the league line marked. The spread from Sacramento (85%) to Chicago (73%) is about 12 points, which a test of equal team rates cannot tell from chance, and no team abstains. Hover a team for its window count and points outcomes.}}

<div class="eyebrow beat">Context check</div>

## The quarter barely matters

Second, does the quarter matter? Almost not at all. The 2-for-1 rate is
78.4% in the first quarter, 78.0% in the second, and 76.8% in the third.
The raw ordering also holds in every quarter: team-periods whose first
shot of the final minute came with 32 or more seconds left score more than
those whose first shot came later, on own points and on net. Like the raw gap above, that
compares having the ball early with getting it late. The rate barely
moves with the stage of the game, at least through three quarters (the
fourth is excluded by design, because endgame strategy changes everything).

{{fig:fig4_quarter_2for1|Own points per window by quarter, for team-periods whose first shot came before the 2-for-1 threshold and those whose first shot came after it. Necessary because "does context change the answer?" is the first question a coach asks: the bars barely move across quarters, so the raw comparison looks the same in each quarter.}}

<div class="eyebrow beat">Three seasons</div>

## The habit has stopped spreading

One season could not say whether the 2-for-1 was still taking over. Three
can. Looking only at the team that has the ball at the 40-second mark, the
share that goes quick sits at 84.5%, 82.4%, and 83.0% across 2023-24 to
2025-26: flat, not rising. The bunching at the 32-second threshold went
from 1.37× to 1.19× the rate in the 36–40 second band, but the study puts
no interval on that ratio, so three seasons do not establish a decline.
The play is standard league-wide.

<div class="eyebrow beat">Holding for the last shot</div>

## Holds are common, and the data cannot say whether they cost points

An earlier version of this page said holds for the last shot had almost
disappeared. That was a definition problem: it counted only teams already
holding the ball at the 40-second mark, whose shot clock runs out before 15
seconds unless it is reset. The real hold decision belongs to the team that
gets the ball with about 25 to 38 seconds left. A new comparison, written
down before its results were computed, looks at exactly those possessions.
In 2023-24, 736 of 4,508 of them ended with 5 seconds or less left.

{{fig:fig5_quick_share_by_season|Share of possessions that start with 25 to 38 seconds left and end with 5 seconds or less left, by league-season, with the number of holds on each bar. Necessary because the earlier claim that holds had nearly disappeared came from a definition that could not see them: in every season, about one such possession in six is a hold.}}

Does holding cost points? Compared raw, possessions that shot early (ending
with 20 or more seconds left, so the opponent gets a real possession) did
better by +0.25 net points pooled over three NBA seasons (95% CI
[+0.16, +0.34]). But the two groups start differently: early shots come
more often after a steal or a defensive rebound, and from earlier start
times. Comparing holds with early shots that started in the same time band
and the same way, the pooled NBA difference is −0.18 [−0.39, +0.04], which
this data cannot distinguish from zero, and the WNBA's is +0.08
[−0.28, +0.41]. The comparison is thin where holds are most common: of
possessions that start with 25-27 seconds left after a dead ball (a made
basket, a free throw, or another stoppage), 794 held and only 27 shot early
(5, 10, and 12 by season). That one cell sets the sign of the NBA estimate.
Without it (a post hoc check, made after these results were known), the
pooled NBA difference is +0.22 [+0.07, +0.37]. The NBA seasons disagree
partly through that cell too: 2023-24, the season that favors shooting
early, leaves it out, because only 5 of its possessions there shot early,
under the study's minimum. The data cannot say whether holding for the
last shot costs points.

{{fig:fig7_hold_vs_early|Shoot early minus hold, net points to the end of the period, comparing possessions that started in the same time band and the same way, with 95% intervals that resample games. Necessary because the raw comparison favors shooting early, and this one shows how much of that is how the possession started: the pooled intervals include zero.}}

<div class="eyebrow beat">The WNBA</div>

## The WNBA plays it less, and less on schedule

The WNBA plays 10-minute quarters with the same 24-second shot clock, so
the same 60-second window and 32-second threshold apply. WNBA teams with
the ball at the mark go quick 76% to 78% of the time, below the NBA's
rate, and they do not time the first shot to the threshold at all: the
31–33 second band never reaches even the rate of the 36–40 second band.
Is an early first shot associated with more points there? The two
shot-timing comparisons disagree. For the team with the ball at the
40-second mark, going quick beats using the full shot clock by +0.71 net
points pooled over 2024-2026 (95% CI [+0.25, +1.18]). The comparison
restricted to first shots at 20–45 seconds finds −0.13 [−0.36, +0.11].
They answer different questions, and neither compares shooting early with
holding for the last shot, so the WNBA answer stays open.

{{fig:fig6_restricted_net_by_season|The restricted net-points gap (first shot at 32–45 seconds against 20–31 seconds) with its 95% interval for every league-season and pooled by league. Necessary because the one-season question was whether this interval clears zero: pooled, the NBA's does, and the WNBA's does not.}}

<div class="eyebrow beat">The correction</div>

## These numbers were wrong twice. Each time, a check caught it.

The first version of this analysis silently sorted play-by-play event
numbers as text, putting "100" before "2". The family's rule that every
analysis is implemented twice, in R and Python, caught that. But a second
implementation cannot catch a mistake both implementations share, and
there was one. Both ordered events by action number, and the league's feed
inserts late events with a high action number but an early clock. Those
strays carried the end-of-quarter score back to the start of the final
minute, which zeroed or shrank the window points of 15% of 2023-24
team-periods and understated every estimate. An independent feed caught
it: the NBA's own liveData play-by-play disagreed with the old window
points, and agrees with the corrected ones on 100.0% of team-periods.
The diagram below shows the mistake on one real period.

{{svg:dg3_event_order|The first correction on one real period. In action-number order, plays logged late came after the end of the period, so the window opened and closed on the same score and the three the Knicks made in the final minute counted for nothing. In game-clock order the window holds that three.}}

A second pass the same day, prompted by the
[Elam Ending study](https://github.com/ismayc/elam-ending-study)'s own check
against that feed, fixed how scores are read: Instant Replay rows carried
stale scores, and free throws at one clock reading could arrive out of
order. It changed 28 more team-periods across all six league-seasons.
Every season in this study is now checked against that second feed, and
the README's correction note lists each published number next to its
corrected value.
