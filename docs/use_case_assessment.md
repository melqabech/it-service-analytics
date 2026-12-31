# Which AI use case is worth a prototype?

Four ideas were compared on what the data allows, not on how attractive they sound.

| Use case | Need | Data available? | Test | Decision |
|---|---|---|---|---|
| **Suggest the resolving team at the first transfer** | 39 % of first transfers do not reach the team that resolves the incident | Yes: product, team, country, and the final resolver | Speaks on 33 % of transfers, right in 89 % of them | **Prototype** |
| Warn at opening that an incident will last more than 24 hours | Follow the slow ones early | Partly: impact is only known afterwards, no description | AUC 0.68, against 0.66 for the simple rate of the first team. In the 20 % most at risk, 44 % are really slow (23 % on average) | Not now: too close to a simple rule. Try again with 3 months of data |
| Summarise or answer tickets with a language model | Help the first line | **No**: the log has no text, neither description nor solution | None | Stop until the text is available, with its own privacy review |
| Detect persons who overuse "Wait - User" | Asked by the process owner in 2013 | No: first names only, 168 of 1,439 used in several countries | None | **Refused**: monitoring of individuals, on data that cannot identify them reliably |

The early warning was trained on the incidents of 2 May and tested on those of 4 May, so that every 24-hour outcome was known at training time.
