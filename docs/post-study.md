# Post-study diagnostics

The primary analysis and the two planned sensitivity checks are complete. These diagnostics were chosen **after** observing the outcomes. They do not select a new method, alter a training stream or redefine area, first attainment or the held-out set.

## Finite sample resolution

The evaluator uses 32 paired trials per checkpoint. Integrate the same frozen policy from the initial state by moving probability mass over the finite state graph. Accumulate the probability of each terminal class and check that they sum to one. Include both budget endpoints for all three held-out profiles. Compare the empirical 80% decision to the decision from this probability and report the discrepancies. Count a shared A endpoint only once when counting distinct saved policies. Keep the main sampled estimates in the report.

## A transient hit

In the primary study with all transitions charged, one long-route B2 run reached the 80% threshold at 11,400 and then won zero of 32 at 12,000. The seed was 106. The hypothesis is that the decline would persist under the full action distribution. To separate a policy change from evaluation noise, reconstruct the table with the recorded settings and check the stored counts and terminal Q hash. Compare both policies using the original paired draws and the integrated success probabilities.

For inspection take the **first** evaluation tape with an earlier win and later failure. Locate the first action divergence. Change only the later policy's preference at that particular state and remaining time back to the earlier preference. Evaluate that edited policy from the start, holding all other preferences and the exploration rate fixed. Report the effect even if it is negligible. This local intervention does not retrain a policy or identify which individual training update caused the change.

## Observed outcomes

The [forward probability audit](../report/endpoint-probabilities.csv) gives the exact action-weighted probability up to floating-point rounding. Propagate both exploration and maximizer mass, accumulating goal, jam and timeout separately. Among the 1,380 distinct budget endpoints of the main run, both criteria met 80% in 936 cases, only sampling met it in one, only integration met it in 22, and neither met it in 421. The mean absolute difference in success rate was 1.82 percentage points. Two further checks with different behavior and time representation are listed separately in the [audit](../report/audit.json). These endpoints share seeds and are dependent.

In the selected [B2T cell](../runs/008/cells/long-106-B2T.json), 26/32 fell to 0/32. The integrated probabilities fell from 70.26% to 0.37%. The earlier sample crossed the threshold even though the integrated value was below 80%. Episode one had a win followed by a failure under the same draws. The first difference was a turn at decision two, with 24 ticks left. Restoring the earlier north preference at that one table key, while keeping 2% exploration and all other later preferences, gave 72.01% from the start. Forcing an action on the replay page instead conditions on reaching that state and taking that action once.

After this comparison, an additional update trace recorded each change during the last 600 real steps and 400 replays. The tracked row changed 27 times and its maximizing action changed 13 times. The last switch was a real transition at step 11,991. Q update 19,984 moved the north value below the south value. Immediately before and after this update, the integrated chance from the start changed from 73.90% to 0.38%. Other updates also change success, even when the preferred turn stays fixed. This is a description of one recorded optimization path. It does not estimate the effect of omitting the update and retraining afterward.

![Success after each Q update and the preferred turn at the junction](../report/drift.en.svg)

The [single-file replay](../report/drift.html) switches between frozen evaluations at 11,400 and 12,000. The [underlying data](../report/drift.json) contain the 1,001 probabilities, including the starting point, and each update to the selected row. The training trace is checked against the original checkpoint counters, terminal preferences and terminal Q digest. The forward integration and backward recursion agree at both endpoints and for the edited policy.

```sh
python tools/audit.py
python tools/drift.py
```

The first command reads only saved records. The second reconstructs the single training cell in memory, leaving the raw files unchanged.
