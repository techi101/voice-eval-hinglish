# Design notes for the report page

## References looked at (screenshots taken 26 Nov 2026 at 1440x900, plus the premium-web skill's gallery)

| Reference | What I took | What I left |
|---|---|---|
| Anthropic, "Project Vend" research post | **North star.** A research write-up laid out like a lab report: one reading column, a quiet left index, a right column of facts (date, team, topics). Serif lede that reads like a person wrote it. | Their cream background and terracotta accent (too recognisable). |
| Hamming (hamming.ai) | Transcript lines used as the hero visual ("turn 1", "turn 2 · checking"). Proof that a call log is the most characteristic picture of this domain. | The black, smoky photo look. |
| Cekura (cekura.ai) | The audience: a clean, light product page. The report should feel at home next to it, not shout over it. | Centered marketing hero and lilac waves. |
| Langfuse | Highlighter marks on type. | Lemon yellow and the dense three-column chrome. |
| Braintrust | A data pattern (trace ticks) as the only decoration. | Brand blue. |
| The Pudding (Crokinole) | Long-form explainer pacing: one claim, then the evidence, then the next claim. Big serif prose. | Video-led layout. |
| Stripe Press | Restraint: few colours, generous margins, type doing the work. | 3D book. |
| Linear (skill gallery) | A real product screen as the hero image, not an illustration. | Near-black theme. |
| Resend (skill gallery) | Large serif headline at line-height ~1. | 3D render. |

## North star
Anthropic's research post layout, with a graded transcript as the hero image.

## The one bold idea
**A marked-up transcript.** Every finding is shown on a real transcript from `runs/`, with a marigold highlighter on the exact words that matter and the verdicts written in the margin, like a graded answer sheet. That is literally what an eval does, and it is the thing a Cekura engineer looks at all day.

## Tokens
- Paper `#F4F5F0` (cool, slightly green; not cream), raised sheet `#FFFFFF`
- Ink `#18202B`, muted ink `#5B6472`, rule `#D9DCD3`
- Marigold highlighter `#F2B53A` (used at ~45% under text, never as a fill block)
- Fail `#B3261E` (brick), pass `#2E6B4E` (leaf). Used only for verdicts.
- Dark mode: paper `#12161C`, sheet `#1A2029`, ink `#E8EAE4`, marigold stays.

## Type
- **Newsreader** (Google, optical size): headline, section heads, prose. Editorial, made for long reading.
- **Mukta** (Google, Latin + Devanagari in one design): transcripts, tables, labels. Chosen because the transcripts mix Hindi and English in the same line; one family keeps both scripts at the same weight and x-height.
- **JetBrains Mono**: only the rerun commands.
- No all-caps labels, no eyebrows, no stat tiles in the hero.

## Layout
```
[ left index (sticky, desktop only) ] [ reading column 680px ] [ margin notes 260px ]
hero: headline + dek left, the marked-up transcript sheet to the right, judge verdict in its margin
then: findings, each = one sentence claim + the transcript or table that proves it
```
Left aligned throughout. On phones the index and margin notes fold into the column.

## Motion
One moment only: the highlighter sweeps across the failing line in the hero once on load (transform scaleX on a pseudo element). Respects reduced motion.
