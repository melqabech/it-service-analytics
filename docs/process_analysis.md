# The incident process: how it runs today, where it hurts, what to change

Source: real log of the incident management system (VINST) of Volvo IT Belgium, published for the BPI Challenge 2013.
7,554 incidents, 65,533 events. Figures are produced by `run_pipeline.py`.

## 1. Before any figure: what does the extract contain?

All 7,554 incidents have their last event after 1 May 2012, and none was opened after 6 May. The extract is therefore not
"all the incidents of a period". For April and before, it only keeps incidents that were **still alive in May**: the slow ones.

| Opening week | Incidents | Median time to resolve | Ping-pong |
|---|---|---|---|
| 2 April | 87 | 759 h | 44 % |
| 9 April | 136 | 564 h | 43 % |
| 16 April | 340 | 409 h | 34 % |
| 23 April | 1,196 | 216 h | 27 % |
| 30 April | 5,469 | 0.9 h | 10 % |

Read as a trend, this table says that the service desk became 800 times faster in a month. It only shows how the file was cut.
**Every rate below is computed on the incidents opened on 2, 3 and 4 May** (4,728), the only complete working days (1 May is a
public holiday). One bias remains: incidents of these three days that were still open on 23 May are missing.

A second trap concerns the end of the process. For 70 % of the incidents that have a closing step, it comes about 7 days after
the resolution, and nearly all closings are made by the system user. Measured on the last event, the median duration is **4.7 days**. Measured on
the resolution, it is **38 minutes**.

## 2. The process as it runs

![Process map](../reports/figures/01_process_map.png)

```mermaid
flowchart LR
    U[User] -->|call, message| L1[First line: service desk]
    L1 -->|solved: 69 %| R[Resolved]
    L1 -->|transfer| Q((Queue))
    Q --> L2[Second line: expert team]
    L2 -->|transfer| Q
    L2 -->|transfer| L3[Third line: specialists]
    L2 --> R
    L3 --> R
    L2 -.->|ping-pong: 24 % of the transferred incidents| L1
    R -->|about 7 days, automatic| C[Closed]
    R -.->|reopened: 3.5 %| L1
```

| System or role | Part in the process | What the log says about it |
|---|---|---|
| VINST | Holds the ticket, its status, its team | Every change of status, with date, team and owner |
| First line | Answers, solves or transfers | Team name without suffix (assumption) |
| Second and third line | Solve what the first line cannot | Team name with `2nd` or `3rd` |
| System user (Siebel) | Dispatches some incidents, closes them | 6,162 events, 5,373 of them closings |
| Problem management | Looks for the root cause of repeated incidents | Another log, not used here |

## 3. Conformity to the expected steps

| Check | Incidents | Share |
|---|---|---|
| Closed without a resolution step | 0 of 4,728 | 0 % |
| Reopened after the resolution | 167 of 4,722 | 3.5 % |
| Sent from the first line straight to the third | 67 of 1,738 transferred | 3.9 % |
| Came back to a team that had already handled it | 421 of 1,738 transferred | 24.2 % |
| Escalated, then resolved by the first line | 289 of 1,455 escalated | 19.9 % |

## 4. Pain points

1. **Waiting, not working.** Before the resolution, 37 % of the elapsed hours are spent waiting for the user, 24 % in a queue and
   21 % in progress. These shares are dominated by long incidents.
2. **Every extra team costs time.** The median goes from 11 minutes with one team to 10.8 hours with two and 22.8 hours with three.
3. **Ping-pong goes with double the time.** Among transferred incidents with the same product, impact and highest line, those that come
   back take 2.0 times longer (95 % interval 1.6 to 2.8). It is an association: hard incidents both travel more and take longer.
4. **Known relays.** 44 incidents on 4 products went from team S42 to team G146 2nd, and were resolved by C1.

## 5. Recommendations and success criteria

| Recommendation | Who decides | How we would know it works |
|---|---|---|
| Agree on one definition of the time to resolve, stopped at the resolution | Service owner | One figure in all reports |
| Ask G146 2nd what it adds on the 4 products, then test a direct transfer from S42 to C1 | Heads of the three teams | Fewer transfers per incident on these products, no more reopenings |
| Show the likely resolver at the time of the transfer (prototype) | Service owner | Trial by group of teams: transfers per incident and time to resolve, against teams without it |
| Review a sample of "Wait - User" tickets, by team and never by person | Quality manager | Share of tickets where the user was really being waited for |
| Extract all incidents **opened** over at least 3 months, whatever their status | IT, data owner | Rule DQ11 passes |

The last one comes first: without it, no trend and no seasonality can be measured.

```mermaid
flowchart LR
    U[User] --> L1[First line]
    L1 -->|solved| R[Resolved]
    L1 -->|wants to transfer| A{{Routing assistant}}
    A -->|3 similar incidents or more, 80 % resolved by one team| S[Suggestion with its reason]
    A -->|otherwise| N[No suggestion]
    S --> D[Dispatcher decides]
    N --> D
    D --> T[Resolving team] --> R
    R --> M[Monthly review: suggestions followed, right, wrong]
```
