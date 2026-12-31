# Routing assistant: prototype card

**Purpose.** When an incident leaves its first team, name the team that will probably resolve it. A person always decides.

**Rule.** Take the past incidents with the same product, first team and country. If fewer than 3 are known, widen to product and first
team, then to product. If at least 80 % were resolved by one team, suggest it and show the count. Otherwise stay silent.

**Example of answer.** "C1: 100 % of the 24 similar incidents (same product, first team and country) were resolved by C1."

## Test

Replay of the first transfers of incidents opened from 3 May 2012, in the order they happened. Each answer only uses incidents already
resolved at that moment.

| | Assistant | First destination really chosen |
|---|---|---|
| Transfers where the assistant speaks (357 of 1,076) | **89 %** right (95 % interval 85 to 93) | 60 % (46 to 72) |
| Same, without incidents that end in their first team (305) | 91 % | 70 % |
| All 1,076 transfers, if it were forced to speak | 42 % | **61 %** |

- When they differ, the assistant is right 119 times and the first destination 15 times.
- A LightGBM ranking model reaches 88 % at the same coverage. The rule is kept: same result, and anyone can check its reason.
- The most frequent resolver of the product alone reaches 76 % on the same transfers.
- Other settings (minimum of 1 to 10 incidents, share of 70 to 90 %) give 76 to 92 % right: `reports/tables/routing_sensitivity.csv`.
- Intervals resample whole products, because incidents on one product look alike.

Five representative cases are checked at each run (`config/business_cases.yaml`): a relay to skip, a clear destination, a shared product, an incident
that comes back, an unknown product. The author wrote them from the log; dispatchers have not reviewed them.

## Limits

- **Two days of test**, 3 and 4 May 2012, and one day of real memory before them.
- "Right" means "the team that resolved it in the end". A first stop elsewhere may have been necessary, for example to get information.
  The test therefore does not measure hours saved. Only a trial with comparable groups can.
- The assistant learns from past choices. If a team wrongly resolved incidents for others, it will keep suggesting it.
- The product recorded may have been corrected during the life of the incident; the export only shows one value.
- Without the product, first team and country agreed in the ticket, it cannot answer.

## In service

Owner: head of the service desk. Alert when fewer than 80 % of suggestions are right (Grafana rule provided). Fallback: switch it off, the
process works without it. Review the errors every month with the dispatchers. Any new input needs a new test and a new card.
