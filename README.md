# IT service desk analytics: from a raw incident log to trusted dashboards and an AI prototype

**Question.** An IT department has a log of 65,533 ticket events. Where is time lost, which figures can be trusted, and what can AI really do with
this data?

**Data.** Real log of the incident management system of **Volvo IT Belgium**, published for the BPI Challenge 2013 (7,554 incidents).
PostgreSQL, SQL, Python, Grafana.

![Performance dashboard](grafana/captures/it-service-performance.png)

## Three results

1. **The definition changes everything.** The system closes many incidents by itself about 7 days after they are solved. The median duration is 4.7 days
   if you read the last event, 38 minutes if you stop at the resolution. The extract also keeps only the slow incidents of April: a trend by
   week would show a spectacular and false improvement.
2. **Time is lost between teams.** Median of 11 minutes with one team, 10.8 hours with two. 24 % of the transferred incidents come back to a
   team that had already handled them, and take twice as long as comparable ones (1.6 to 2.8). One relay concerns 44 incidents in three days.
3. **A simple, explainable assistant beats a guess, when it speaks.** At the first transfer it names the team that will resolve the incident. It
   answers in 33 % of cases and is right in 89 % of them; the destination really chosen was the resolver in 60 %. Forced to answer every time, it
   would do worse than people. Tested by replaying two days in order; never used by a real team.

## What is in the project

| Need | Where |
|---|---|
| Process map, pain points, recommendations with success criteria | [docs/process_analysis.md](docs/process_analysis.md) |
| Choice of the AI use case, including two refusals | [docs/use_case_assessment.md](docs/use_case_assessment.md) |
| Architecture, data requirements, security, governance | [docs/solution_design.md](docs/solution_design.md) |
| Assistant: rule, test, limits, operation | [docs/prototype_card.md](docs/prototype_card.md) |
| Definitions of 10 indicators, 13 quality rules, 5 business cases | [config/](config) |
| Three Grafana dashboards as code, two alerts | [grafana/](grafana), built by `tools/build_grafana.py` |
| Automatic weekly report | [reports/weekly/](reports/weekly) |

<details><summary>The two other dashboards</summary>

![Trust dashboard](grafana/captures/it-service-trust.png)
![Assistant dashboard](grafana/captures/it-service-routing.png)
</details>

## Run it

```bash
cp .env.example .env            # then change the values
docker compose up -d            # PostgreSQL and Grafana, http://localhost:3000
pip install -r requirements.txt
export $(grep -v '^#' .env | xargs)
python run_pipeline.py          # about 10 seconds, plus the download
python -m pytest -q             # 12 tests
python -m src.suggest --product PROD264 --team S42 --country se
python -m src.report --week 2012-04-16   # refused: the extract is not complete for that week
```

## Limits

- Old data (2012), one company, and only three complete days of openings. Methods transfer to another service desk, figures do not.
- Incidents still open on 23 May 2012 are missing, so the longest durations are understated.
- The support line is read from the name of the team; the process owner should confirm it.
- No access to the teams: recommendations and roles are proposals, and no gain in hours is claimed.

## Source and licence

Steeman, W. (2013). *BPI Challenge 2013, incidents*. 4TU.ResearchData, doi:10.4121/uuid:500573e6-accc-4b0c-9576-aa5468b10cee, under the 4TU general terms
of use. The files are downloaded from public copies pinned by their SHA-256 and are not redistributed here, because they contain first names of
employees. Third copy used for the comparison: Chapela-Campa and Dumas, doi:10.5281/zenodo.14679920 (CC BY 4.0).
