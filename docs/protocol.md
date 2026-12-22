# Design and analysis plan

## Before the first comparison

The two-seed short-map A smoke run is a development check. The comparison below was specified after that check and before training B, C or D. Development uses seeds 11, 23, 37, 47 and 59. The evaluation split reserves integers 101 through 120 inclusive. Fit a separate table for each layout and seed. Do not reuse tables across layouts. All maps are synthetic and fully observed.

The three routes have physical lengths 10, 14 and 19 with 6 extra ticks each. The correct room is A, B and A respectively. The gap from room entry to the earliest door attempt is 6, 10 and 15 actions. Delay is a layout attribute. The three comparisons cannot isolate the effect of delay from every layout difference.

1. Reusing samples should increase normalized area on the short map at fixed real steps. Test B1 minus A.
2. Changing actions at old states should help if the obstacle is action coverage. I expect the largest C1 minus B1 gain at fixed real steps on the medium map, where mistakes are delayed but can still produce learning signals. The long map may suffer if the goal states have never been visited.
3. D samples states with larger recent real TD errors. The prediction is a larger D1 minus C1 gain on the long route than on the short one. It can fail when a large positive TD error came from the very action excluded by the branch.
4. Simulated steps have opportunity cost. Expect C1 to lose some or all of its apparent advantage when all environment transitions are charged.
5. Doubling and quadrupling the number of branches need not improve the fixed-total result. Count actual simulations, including failed ones.

The primary comparison is C1 minus B1 in normalized area with a fixed number of real steps. The matched total-budget contrast, C1 minus A and D1 minus C1 are planned comparisons. All other slices are descriptive. There is no pass condition requiring any learner to win.

## Budgets and data collection

A uses only the real transition. B draws uniformly with replacement from a rolling buffer of at most 2,048 real transitions. C draws from the same kind of buffer and simulates one uniformly selected legal action other than the recorded action. This needs a trusted one-step simulator. D changes only the selection of the source. Use the first uniform draw with probability 0.15, otherwise choose the largest absolute insertion-time real TD error in four uniform draws with replacement. Keep the first on ties. No planner, distance, post-hoc label or future outcome enters training. On-policy trajectories can diverge between groups, so the buffers are not literally identical.

A full run uses 12,000 real steps. At each real step, B and C receive the same number k of extra updates for k in 1, 2 and 4. Every nonterminal pose has 2 to 4 legal actions including WAIT. There are at most 3 alternatives at a single pose. Each of the k simulations draws its own past transition, with replacement. k is the number of simulation calls per real step, not a claim about distinct actions at one state.

At a matched total cost of 12,000 world transitions, a model learner receives 12,000 / (1 + k) real steps and spends the balance on simulation. B uses 12,000 real steps. Its cumulative replay allowance after n steps is floor(n k / (1 + k)). This keeps B's extra updates equal to C's at every compared checkpoint. The T suffix marks these B schedules in raw files. B therefore does more total Q updates in the total-cost view. Always show updates separately. A is shared across both views. Model methods share a single training stream with evaluations at the union of required checkpoints. No interpolated policies.

## Estimation

Train with zero initial values and the full remaining clock unless a separately labeled representation check says otherwise. Use legal-action epsilon-greedy behavior with random tie breaking. Use the configured learning rate and discount for a one-step off-policy maximum update. A goal, a jam and a timeout all end bootstrapping. Evaluation does not advance the behavior generator. Draw two independent uniforms per episode tick in advance, one for exploration and one for action choice. For each seed reuse the tape across checkpoints and learners. Evaluation uses 32 frozen episodes with epsilon 0.02 per checkpoint including step zero and every 600 units of the specified budget.

- Success is the fraction of evaluations entering the goal by the deadline. Report the last checkpoint, not the best one.
- Area is trapezoidal integration of success against the actual budget axis divided by 12,000. Its range is 0 to 1.
- First attainment is the first sampled budget with at least 80% success. Report counts and conditional medians. Missing attainment stays missing. It need not be sustained.
- Irreversible error rate counts critical actions divided by actions whose pre-state is still feasible, at the last checkpoint. On these solvable maps every failed completed evaluation has exactly one such action. Also retain wrong-key counts.
- Compute each map separately, then weight maps equally within each paired seed. Report mean and sample SD across these seed averages. Resample paired seed differences as whole units for a 95% percentile interval with 5,000 draws. Frozen evaluation episodes are not independent training replicates. A zero-spanning interval is inconclusive. Tests across multiple slices do not constitute independent confirmations.
- Report real, simulated, replay and update counts, diagnostic graph expansions, evaluation transitions and elapsed times. Count one expansion for each physical nonterminal pose in the forward graph and each distance-labeled pose in the reverse pass. A lookup is not an expansion. Timing fields are observational and excluded from scientific equality checks.

## Isolation

Do not inspect held-out results before the methods, inputs, metrics and analysis are locked. Use validation to test a single change at a time. Any additional proposals and their rationale will be recorded before running them. All validation outcomes remain available. A finite simulator intervention answers a question under these rules and this time limit. It does not identify an effect in the external world.

## After validation run 002, before the depth comparison

At a total cost of 12,000, C1 on the medium map with seed 37 won 29 of 32 evaluations at cost 10,800, then zero at 11,400 and 12,000. All 32 final failures entered the wrong key room. The real behavior had already collected 24 wins. A complete lack of reward observations cannot explain this cell. The long-map C4 area under total cost was near zero.

The next test changes only continuation length. Compare C4 with M4 on exactly the development maps, seeds and budgets above. C4 starts four one-step branches per real step. M4 starts at the same distribution of real snapshots with a different legal action, then follows current epsilon-greedy preferences for up to three more simulated steps. Restart at a fresh snapshot after any terminal event until exactly four transitions have been charged. Apply the same one-step Q update in forward order, including bootstrapping at an artificial branch cut if still live. Do not add imagined samples to real memory. The prediction is a positive M4 minus C4 real-budget area difference on the long map if forward reach is limiting. Report both budgets and the number of branch starts, simulated goal entries and unique state-action pairs updated. Recheck C4 against the earlier run after adding counters.

## After depth run 003, before the order comparison

On the long map the four-step sampler M4 averaged 404.6 simulated wins, compared with 12.0 for C4. It had higher area per real step, but both were near zero at the matched total budget. Test whether forward updates waste the opportunity to back up a newly observed reward within the simulated fragment. R4 changes only update order. Commit the fragment in reverse order immediately after each terminal or four-step cut, with the same one-step targets, discount, action mask and bootstrap rules. Every action in the fragment still comes from the model and behavior policy. In the exact-clock table no two states of an uninterrupted fragment share a row, so deferring its updates cannot change its own action choices. Predict an increase in R4 minus M4 area on the long map at fixed real steps. Report fixed-total failures as well.

## After order run 004, before the time representation check

Even with R4, area on the long route is below 0.001 at the matched total budget. As a sensitivity check, pool all remaining times for a given pose into one row. This changes only the table key. Terminal targets, horizon, action masking, learning rates, metrics and evaluation remain identical. The resulting approximation aliases different remaining budgets, so it is not an exact finite-horizon value function. Expect pooling to improve long-map A and R4 area at a fixed total cost by sharing experience, potentially shrinking the differences between methods. Keep the exact-time protocol as the primary experiment regardless of this result. Compare against the corresponding controls in runs 002 through 004.

## After pooling run 005, before the tail check

Pooling increased A's average area but R4 fell to 0.085 on the real-step budget. One possible mechanism is that replayed near-timeout transitions depress the same values used much earlier. Test a single intermediate representation, tail4. Keep ticks 1, 2, 3 and 4 separate, pool all ticks above four. The cutoff is the maximum length of a simulated fragment. Predict higher R4 real-step area than full pooling. This intervention can test sensitivity to the table key, without identifying a unique mechanism. Keep all three representations in the development record.

## Before the shared-input check

Pairing random streams does not make the online buffers identical. Generate a real action log once per development seed and map with the original exact-time A. Reset on the same terminal events and replay this log as the real input to every other learner. Charge the same number of real transitions, treating A's acquisition as a shared dataset cost. At fixed real steps the entire real stream, including visit order, rewards and resets, is identical. At fixed total cost the model learners use the corresponding shorter prefix. Reuse the original one- and four-step simulation rules, with the learner's own action choices inside simulated continuations. The hypothesis is that the online advantage of M4 over C4 on long routes will shrink when it cannot affect subsequent real trajectories. Separate these logged-input results from the primary online experiment.

## Locked independent evaluation

Use seeds 101 through 120, exactly the previously specified maps and checkpoints. The online study covers the entire development grid and M4 and R4. In addition to the original comparisons report the paired M4 minus C4 and R4 minus M4 areas on both axes. To check the observed dependence on behavior, repeat A, B1, C1, C4, M4 and R4 with input logs collected by A. To check the representation failure, repeat A, B1, C1 and R4 with pooled time. Both B1 schedules are included wherever B1 appears. The logged and pooled checks are secondary analyses using the same held-out seeds. They do not add independent replicates.

For an inspectable negative example, rank paired C1 minus B1 map-seed areas under matched total cost. Report the minimum and both endpoint success counts even if they later recover. Separately illustrate the first failed evaluation in the lowest-ranked pair that still has a C1 failure and a B1 success at its endpoint. This is a deliberately selected example, not a typicality estimate. Include a learned success sampled from a saved endpoint as well. Preserve the complete raw grid.

The map digest, design, scoring code and scientific inputs are pinned in config/lock.json before collection. Time measurements are per-process elapsed seconds. Training times do not include graph construction, frozen evaluation or file I/O. Measured analysis costs sum the training prefix, the matched view's evaluation times and a full graph build. The physical execution of both axes shares overlapping checkpoints. The sum of raw cell times is reported separately.
