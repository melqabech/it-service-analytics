# Solution design: architecture, data, security, governance

## Architecture

```mermaid
flowchart LR
    S1[VINST export, CSV] --> F[Fingerprint and comparison]
    S2[XES copy] --> F
    S3[Research copy, Zenodo] --> F
    F --> RAW[(raw: text as received)]
    RAW -->|types, time zone, pseudonyms| CORE[(core: event, transfer, incident)]
    CORE --> DQ{13 quality rules}
    DQ -->|a blocking rule fails| STOP[Nothing is published]
    DQ -->|pass| MART[(mart: indicators, suggestions)]
    CORE --> AI[Routing assistant] --> MART
    MART -->|read-only account| G[Grafana, 3 dashboards, 2 alerts]
    MART --> REP[Weekly report, HTML and Excel]
```

PostgreSQL 16 for storage and transformation (SQL), Python for loading, tests of the assistant and the report, Grafana for the dashboards. Dashboards,
indicators and quality rules are text files under version control: a change of definition can be reviewed like a change of code.

**One definition per indicator.** `config/kpis.yaml` holds the SQL, the definition and the usual misreading. Grafana and the weekly report
read the same table, with the fingerprint of the source file.

## Data requirements

| Data | Needed for | State in this extract | To ask for |
|---|---|---|---|
| Status changes with time and team | Everything | Complete | Same |
| All incidents opened in the period | Rates, trends | **3 days only** | 3 months, whatever the status |
| Impact at each date | Priorities, early warning | Latest value only | History of the field |
| Contractual deadline, opening hours | Compliance with commitments | Absent | Reference table |
| Description and solution | Language model use cases | Absent | After a privacy review |
| Support line of each team | First-line rate | Deduced from the name | Reference table of teams |

## Security and personal data

| Zone | Content | Who may read |
|---|---|---|
| `raw` | Export with first names, table of pseudonyms | Loading account only |
| `core` | Events and incidents, names replaced by a keyed hash (HMAC-SHA256) | Data team |
| `mart` | Indicators, teams of 5 persons or more, suggestions | Dashboard account `bi_reader`: read-only, 15 s per query |

- A pseudonym is still personal data under the GDPR. The key stays outside the code (`.env`), and so does the raw file.
- No indicator by person. Teams under 5 persons or 30 incidents are hidden.
- An automatic test reads every text column of `core` and `mart` and looks for the 1,000 first names and more of the source.
- For a real deployment, still to do: company sign-on for Grafana, encrypted connections, a retention period, a record in the register of
  processing activities, and the opinion of the data protection officer and staff representatives.

## Responsibilities

| Subject | Owner | Rhythm |
|---|---|---|
| Definition of the indicators | Service owner | At each change |
| Quality rules and thresholds | Data owner | Monthly |
| Routing assistant | Head of the service desk | Monthly review of errors |
| Access rights | IT security | Quarterly |

## What was not done

Nobody at Volvo was involved: roles, owners and rhythms are proposals. Grafana was run from its official image, extracted without Docker; the
`docker-compose.yml` file itself was not run. Alerts are evaluated by Grafana, but no message channel is configured.
