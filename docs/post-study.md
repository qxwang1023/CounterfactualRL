# Post-study diagnostics

The primary analysis and the two planned sensitivity checks are complete. These diagnostics were chosen **after** observing the outcomes. They do not select a new method, alter a training stream or redefine area, first attainment or the held-out set.

## Finite sample resolution

The evaluator uses 32 paired trials per checkpoint. Integrate the same frozen policy from the initial state by moving probability mass over the finite state graph. Accumulate the probability of each terminal class and check that they sum to one. Include both budget endpoints for all three held-out profiles. Compare the empirical 80% decision to the decision from this probability and report the discrepancies. Count a shared A endpoint only once when counting distinct saved policies. Keep the main sampled estimates in the report.

## A transient hit

In the primary study with all transitions charged, one long-route B2 run reached the 80% threshold at 11,400 and then won zero of 32 at 12,000. The seed was 106. The hypothesis is that the decline would persist under the full action distribution. To separate a policy change from evaluation noise, reconstruct the table with the recorded settings and check the stored counts and terminal Q hash. Compare both policies using the original paired draws and the integrated success probabilities.

For inspection take the **first** evaluation tape with an earlier win and later failure. Locate the first action divergence. Change only the later policy's preference at that particular state and remaining time back to the earlier preference. Evaluate that edited policy from the start, holding all other preferences and the exploration rate fixed. Report the effect even if it is negligible. This local intervention does not retrain a policy or identify which individual training update caused the change.
