# Experimentation plan

Plan for the experimentation section of the article, modelled on the experiments of
Coudert, Mazauric and Nisse, *Experimental Evaluation of a Branch and Bound Algorithm
for computing Pathwidth* (Inria RR-8470, 2014), referred to as RR below.

## Methods

| Method | Thinness | Proper thinness | Code |
|---|---|---|---|
| Branch and bound | ✓ | ✓ | `thinness/branch_and_bound.pyx`, `proper_thinness/branch_and_bound.pyx` |
| Dynamic programming (`dp.tex`) | ✓ | to do | `thinness/dynamic_programming.py` (Python, to port to Cython) |
| SMT formulation of Brito's thesis, our code | ✓ | ✓ | `thinness/z3.pyx` |
| Bonomo–de Estrada: every order, each solved in polynomial time | ✓ | ✓ | `thinness/order_enumeration.pyx` |

`thinness/z3.pyx` encodes the same formulation as chapter 7 of Brito's thesis (*Sobre la
thinness en un grafo*, FCEN-UBA 2020): an integer class in [1, K] and an integer position in
[1, n] per vertex, all positions different, one constraint per triple and order, and
`minimize K`. Brito writes the edges as Boolean constants and all 6 implications per triple
(12 for proper thinness). Ours only writes the triples where the implication can fail, which
is the same formula once the constants are substituted. The only other difference is the
range of K: Brito uses [1, n], we use [1, n - 1].

Checked on Brito's instances (2026-12-19, Z3 5.5.0 against his Z3 4.8.7 on a 3.2 GHz Core
i5): same values on every graph, and times within about 2x of his. Thinness of the 5x5
grid in 37 s (his: 38 s), proper thinness of the 5x5 grid in 69 s (his: 67 s), T10 in
3.5 s (his: 4.1 s), M4 in 2.9 s (his: 1.5 s). T12 and M5 take more than 120 s (his: 952 s
and 2251 s). The B&B solves each of them in 0.04 s or less.

Brito also ran the same instances with OptiMathSat, which was much faster than Z3 on the
larger ones (6x6 grid: 244 s against 3648 s; M5: 620 s against 2251 s; T12: 184 s against
952 s). To compare with the best SMT approach, add OptiMathSat (code task 9).

RR compares against an exact B&B from Sage, a MILP and a dynamic programming algorithm.

## Experiments

### E0. Setup (RR §4.1)
- Machine, passagemath version, single-threaded runs, time limit, seen-state parameters
  (`max_prefix_length`, `max_seen_entries` = 16 million), memory limit per run.
- A table of variants as in RR's Table 1, naming each `Optimization` flag after its lemma
  in the article.
- Time limit: 60 s per graph and method (decided 2026-12-19). RR uses 10 minutes, but on
  the Rome graphs 10 minutes solves almost no more graphs than 60 s (see the estimate below).

### E1. Comparison with the other exact methods (RR §4.2)
- Random G(n, p) with p in 0.1, ..., 0.9, and n growing until every method but the B&B
  times out. RR used 1000 instances per n; we use 50 per (n, p) (see the decisions below).
- Plots as in RR: average time against density (log scale, one curve per method), box
  plots at the largest n, and time against n for each density.
- Both problems: B&B, DP, Z3, OptiMathSat, Bonomo–de Estrada.
- For a fair comparison, both DPs are in Cython like the B&B (code tasks 6 and 7). Report
  the states of the DPs and the nodes of the B&B next to the times, as they don't depend
  on the implementation.
- Script: `python -m experiments.comparison`.
- Done (2026-12-28): 65,250 rows in `experiments/comparison.csv`, without errors or different
  values. Graphs solved, of 6,750 for thinness: B&B 4,630, DP 4,246, OptiMathSat 3,488, Z3
  3,310, orders 1,401. Of 6,300 for proper thinness: B&B 3,613, OptiMathSat 3,105, Z3 2,923,
  DP 2,144, orders 1,374.
- The first run stopped at n = 40 for thinness and n = 24 for proper thinness, where p = 0.1
  was still easy, so we added 44 and 48, and 26 to 32. Now every method reaches its limit.
- For the text: OptiMathSat catches up with the B&B for proper thinness on sparse graphs. With
  p = 0.1 and n = 30 it solves 19 of 50 graphs and the B&B 17, and 4 of them only OptiMathSat
  solves. On the ones with n >= 26 that both solve, the B&B is still 16x faster.

### E2. Contribution of each rule (RR's BAB / BAB-G / BAB-GP / BAB-GPP)
- `python -m experiments.optimizations` already runs, for both problems and on 8 families,
  the default rules, the default without each rule, the default with each non-default
  rule, and no rules at all, with time and nodes. It has only been run with a 30 s limit:
  run it again with the final 60 s limit.
- RR adds rules one at a time. Main text: cumulative variants, which show what each rule
  adds on top of the previous ones (code task 8). Appendix: leave-one-out, which shows what
  each rule is worth when all the others are on.
- `NEW_PART_ONLY_IF_NEEDED` for proper thinness, first numbers (30 s limit): 1.05x faster
  overall, 1.35x on crowns, and a 40-vertex tree in 152 s instead of 253 s.

### E3. Benchmark datasets (RR §4.3 and appendix B)
- Rome graphs (11,534 graphs, 10 to 110 vertices, http://graphdrawing.org/data/): fraction
  solved, a table of solved and unsolved by n, scatter plots of time against n and against
  m, colored by density.
- Brito's instances (grids, T2n = complement of nK2, Mycielski M3 to M5), with his times
  as a reference.
- Sage named graphs and families with known thinness (complements of kK2, crowns, grids,
  hypercubes, trees, cographs): per-instance tables with n, m, value and time. The known
  values double as validation.
- The whole Rome set with a 10-minute limit can take very long: see the estimate below.

### E4. Memory and seen states (RR §4.4, Mycielski M6)
- On a few hard instances, vary `max_prefix_length` and `max_seen_entries`: time, nodes,
  stored states. Mycielski graphs are a natural choice too.

### E5. Bounds and use as a heuristic (RR §4.5, VSPLIB)
- Quality of the bounds: vertex separation as an upper bound for thinness, thinness as a
  lower bound for proper thinness, the heuristic upper bound for proper thinness.
- Best solution found within the time limit on graphs too large to solve exactly.

### E6. Minimal graphs up to 11 vertices (our own)
- Number of minimal graphs for each value of thinness and proper thinness, and the CPU
  time (about 40 CPU minutes for n = 10, 79 CPU hours for n = 11).
- Removing a vertex can lower the proper thinness by 2. So the minimal graphs of proper
  thinness k + 1 may not be all the minimal forbidden induced subgraphs of the proper
  k-thin graphs: I?BvUqw]? and IUZurzmmo (n = 10) have proper thinness 5, and are minimal
  forbidden for the proper 3-thin graphs too.
- `experiments/figures.py` writes `minimal-graphs-table.tex` from the lists in
  `data/generated`. Orders 1 to 10 were generated again (2026-12-22, 27 CPU minutes) and are
  the same graphs as the old lists of the git history. The lists of order 11 aren't in this
  computer: either copy `thinness-*.csv` and `proper-thinness-*.csv` (or `.csv.xz`) there,
  or resume with `python -m minimal_graphs.generate 11`, which only does order 11.

### Validation (all experiments)
- All methods give the same value on every instance they solve. The solutions of the B&B
  are checked with `verify_solution` (code task 16).

## Code to write

1. [x] Comparison harness: `experiments/comparison.py`, one row per method and instance,
   with a time limit, CSV output and resuming.
2. [x] Bonomo–de Estrada over all orders: `thinness/order_enumeration.pyx`.
3. [ ] Best solution found when the time limit stops the search (E5): today the alarm
   loses it.
4. [x] Statistics: number of stored seen states (E4), peak memory. Both scripts have the
   columns `seen_states`, `thinness_seen_states` (the search of the thinness inside proper
   thinness), `peak_memory_mib` (growth of the resident memory during the run, plus that of
   OptiMathSat) and `max_seen_entries`, and `comparison.py` also `memory_limit_gib`. The
   nodes and states are now recorded for the timeouts too. A file can't mix runs with
   different `max_seen_entries` or `memory_limit_gib`. The two E2 files got the new
   columns, with only the cap filled in (1 and 16 million): their runs didn't measure the
   rest. `max_seen_entries` now also applies to the thinness search of proper thinness.
5. [ ] Datasets: Rome graphs done (`python -m experiments.datasets rome`). TreewidthLIB and
   VSPLIB if we want direct overlap with RR.
6. [x] Proper thinness DP (`proper_thinness/dynamic_programming_64.pyx`) (`sec:dp-proper-thinness` in `dp.tex`, theorem
   `fact:proper-thinness-dp-algorithm`), not implemented yet. Implement it as the theorem
   states it, with the next vertex of each class in the state: the simpler state of the
   B&B seen states, (W, multiset of (S(C), F(C))), doesn't keep the min{3^n, 2^n n^k}
   bound. Add it to `experiments/comparison.py`.
7. [x] (`thinness/dynamic_programming_64.pyx`, both DPs in `experiments/comparison.py`) Port the thinness DP to Cython with 64-bit words, reusing the seen-state hash table
   of the B&B to store the states, and write the proper thinness DP the same way. Today
   the thinness DP is 82 lines of Python with sets and dicts, so its times would mostly
   measure the language. More than 64 vertices is not needed, as the DP runs out of
   memory long before.
8. [x] Cumulative variants in `experiments/optimizations.py`: add the default rules one at
   a time, in the order of the article (`ARTICLE_ORDER`), for both problems. The summary
   has a table for them, from `none` to `default`. The last two steps and `none` were
   already in `experiments/optimizations.csv`, so 6 configurations are new for thinness and
   7 for proper thinness. The order in which rules are added changes how much each one
   seems to contribute, so if the article's order changes, change `ARTICLE_ORDER` too.
9. [x] OptiMathSat as another method in `experiments/comparison.py` (`optimathsat`, in
   `thinness/optimathsat.py`): the Z3 model as SMT-LIB 2 (`smtlib` in `thinness/z3.pyx`,
   from `Optimize.sexpr()`), solved by the `optimathsat` 1.7.3 binary (the latest, from
   2021) with `-optimization=true -model_generation=true`. License: research and
   evaluation only, no commercial use, so it is downloaded with
   `python -m thinness.optimathsat download` into the gitignored `tools/optimathsat/`
   and not committed. The harness's CPU time now includes the finished child processes.
   OptiMathSAT is killed with its parent (prctl PDEATHSIG), so the harness's kill doesn't
   leave it running. First times (2026-12-19), same model: 2x to 6x faster than Z3
   (5x5 grid thinness 1.1 s vs Z3 not finishing in 60 s; G(14, 0.6) 1.3 s vs 8.4 s), both
   far behind the B&B (under 0.02 s on all of these), and neither solves Q4 in 30 s.
   Z3 ignores the alarm for minutes (153 s on a 60 s alarm, and one Q4 run ran for 20
   minutes), so only the harness's kill at limit + 5 s stops it.
10. [x] Parallel slowdown check: about 30 graphs of E1, solved by every method once with 1
   job and once with 6, comparing the times of each method. Script written:
   `experiments/slowdown.py` (calibration picks, for each method, the E1 graphs it solves
   alone in 0.5 to 20 s; then each one alone and with 6 jobs, with copies keeping all jobs
   busy). To run, with 1.5 GiB per job so that 6 jobs fit in the free memory (use the same
   `--memory-limit` for E1 with 6 jobs):
   `systemd-inhibit --what=sleep:idle systemd-run --user --scope -q -p MemoryMax=11G -p MemorySwapMax=0 pipenv run python -m experiments.slowdown --memory-limit 1.5`.
   Result (2026-12-22, `experiments/slowdown.csv`), median parallel over sequential time
   with 6 jobs, thinness and proper thinness: B&B 1.18x and 1.27x, DP 1.44x and 1.42x, Z3
   1.23x and 1.16x, OptiMathSAT 1.30x and 1.25x, order enumeration 1.14x and 1.11x. No run
   stopped being solved. The B&B and the DP only have 2 runs for each problem, of 0.5 to
   5 s, so with small tables.
   A short trial with 3 jobs already slowed most methods by 1.15x to 1.35x, the CPU time
   as much as the wall time.

11. [x] More families in `experiments/comparison.py` (E3), from `experiments/instances.py`:
   Brito's instances with his values and times (12 grids, complements of nK2, Mycielski
   graphs) and larger ones, crowns, hypercubes, and 62 named graphs of Sage with 8 to 70
   vertices. The summary reports the values that differ from the known ones. The random
   trees and cographs stay in E2. `experiments/figures.py` has a table with a row for each
   graph. To run, after E1 and into the same file, so with the same memory limit:
   `systemd-inhibit --what=sleep:idle systemd-run --user --scope -q -p MemoryMax=8G -p MemorySwapMax=0 pipenv run python -m experiments.comparison --families grid complement-of-kK2 mycielski crown hypercube --memory-limit 6 --jobs 1`,
   and only the B&B on the named graphs, as the other methods would mostly time out: the
   same with `--families named --methods branch-and-bound`.
12. [x] Plots and LaTeX tables from the CSV files (E1, E2, and the Rome graphs of E3):
   `python -m experiments.figures` writes them to `article/experiments`, with a
   `preview.tex` that has all of them. Run it again after each experiment: it leaves out
   what has no data yet. Differences with RR:
   - Medians instead of averages, since a run that times out has no time.
   - The Rome graphs are curves (share solved and median time against n, by edges per
     vertex) and not scatter plots: 11,534 points don't fit in the memory of TeX, and they
     would cover each other.
   - Each cumulative step is compared with the previous one, not with the default: each
     step solves different graphs, and solving one more hard graph would make a step look
     slower.
13. [x] Bound quality (E5): `comparison.py` has the methods `vertex-separation` and
   `heuristic`, which only run when `--methods` names them, and `python -m experiments.bounds`
   compares them, and the thinness, with the exact values in the same file. After E1 and
   the single graphs, it only needs the two bounds:
   `systemd-inhibit --what=sleep:idle systemd-run --user --scope -q -p MemoryMax=8G -p MemorySwapMax=0 pipenv run python -m experiments.comparison --methods vertex-separation heuristic --families random grid complement-of-kK2 mycielski crown hypercube named --graphs-per-size 50 --memory-limit 6 --jobs 1`

14. [x] The B&B without one rule on the Rome graphs: `comparison.py` has the methods
   `branch-and-bound-without-<RULE>`, which only run when `--methods` names them,
   `--rome-max-size`, and a summary that compares them with the default on the same graphs.

15. [x] E4: `experiments/seen_states.py`, tables of 1000 to 16 million states, and storing
   only the prefixes of up to 1/4, 1/2 and 3/4 of the vertices, on 6 graphs for each problem
   that take the default from 0.5 to 10 s. At most 2 hours:
   `systemd-inhibit --what=sleep:idle systemd-run --user --scope -q -p MemoryMax=8G -p MemorySwapMax=0 pipenv run python -m experiments.seen_states`
16. [x] Certificates: `experiments/certificates.py` solves again every graph that the B&B
   solved in E1, E2 and E3, now asking for the solution, and checks it. Its times don't
   matter, so it runs with 4 jobs, after the other experiments. Trial on the 215 graphs of
   E2 (2026-12-22): 214 correct, and a tree with 200 vertices that didn't finish in 60 s.
   `systemd-inhibit --what=sleep:idle systemd-run --user --scope -q -p MemoryMax=10G -p MemorySwapMax=0 pipenv run python -m experiments.certificates`

## Article work the write-up depends on
- [ ] Intro TODO in `main.tex`: the formulation is Brito's and the code is ours, so say
  that we reimplemented the SMT formulation of his thesis with the Z3 Python API.
- [x] Strong New Class Lemma.
- [ ] Global correctness statement for the pruning rules, which the variants table refers to.

## Rome graphs: time estimate (2026-12-19)

Branch and bound only, on a sample of 2 graphs per number of vertices (182 graphs), with
a 60 s limit and 6 parallel jobs on the laptop (i7-10750H, 6 cores), weighted by the
number of Rome graphs of each size:

| | Solved within 60 s | Mean time of the solved ones | Whole set, 60 s limit | Whole set, 600 s limit |
|---|---|---|---|---|
| Thinness | 64% (all up to n = 49, none from n = 80) | under 1 s | 69 CPU h, ~12 h with 6 jobs | ~680 CPU h, ~5 days with 6 jobs |
| Proper thinness | 23% (all up to n = 19, none from n = 40) | up to 4 s | 149 CPU h, ~1 day with 6 jobs | ~1490 CPU h, ~10 days with 6 jobs |

The 600 s column counts every graph that timed out at 60 s as taking the full 600 s.
That's realistic: the runs are bimodal (solved in seconds or not at all), and 6 borderline
timeouts (thinness with n = 50 to 55, proper thinness with n = 27 to 32) rerun with 600 s
still timed out. So a 10-minute limit would multiply the time by 10 for almost no extra
graphs solved.

## Decisions (2026-12-19)
- Time limit: 60 s per graph and method. It is the default of `experiments/comparison.py`
  and `experiments/optimizations.py`.
- The B&B doesn't change anymore: the experiments measure it as it is. On the Rome graphs it
  stops finishing at about 50 vertices for thinness and 30 for proper thinness, and the
  article reports that as it is.
- So all the Rome graphs can be run with the 60 s limit: about 1.5 days for both problems
  with 6 jobs.
- Random graphs per (n, p) in E1: 50 (`--graphs-per-size 50`). The plots vary much more
  between graphs than between 50 and 100 samples, and the cost is in the graphs near each
  method's limit, which take the full 60 s. Going to 100 later is free: the seed of each
  graph depends only on (density, n, index) and the script resumes from the CSV, so only
  the indices 50 to 99 would run, and the first 50 stay the same graphs.
- In E1, plot the fraction of graphs solved per size next to the median time. Once a method
  times out or runs out of memory on at least half of the graphs of a size, it skips the
  larger sizes of that density, which count as not solved (changed 2026-12-22, before any
  run of E1: it used to skip them after a single timeout). E2 has the same rule now, see
  "Experiments to run again".
- Rome graphs: 6 parallel jobs (5 since 2026-12-29, for the memory), at most one per physical core, not 12 (hyperthreads sharing a core
  slow down much more). What matters there is which graphs are solved and the shape of the
  log-scale time plots, and the runs are bimodal (solved in under 4 s or not in 600 s), so
  a parallel slowdown of 10% to 30% doesn't change which graphs are solved. The CSV also
  records the CPU time, which other jobs affect less than the wall time.
- E1: 1 job (decided 2026-12-22), one to three days, which can be split over several
  nights. The slowdown check (code task 10) gave 1.1x to 1.3x for most methods with 6 jobs
  but 1.4x for the DPs, over the 20% we had set as the limit. With only one run at a time,
  each one can use 6 GiB instead of 1.5, which is fairer to the DPs, as memory is what
  stops them.
- Strong Greedy Placement stays in the default (2026-12-22, see the Rome sample below).

- `VERTEX_SEPARATION_BOUND` is no longer a default of the thinness B&B. The first E2 run
  (60 s, `experiments/optimizations-with-vertex-separation-default.csv`) showed that the
  exact vertex separation takes longer than the search on sparse graphs: 9.7 s and more
  than 60 s on two trees with 100 vertices, which the search solves in 0.02 s and 0.4 s
  without it, and it never saved time on the other families (0.82x the time overall
  without it, 6 graphs not solved instead of 12). The pathwidth theorem stays in the
  article as theory, and the experiment is worth reporting. E2 must be run again, as its
  ratios are relative to the default. On the Rome graphs it changes nothing: 5 thinness
  timeouts with n = 50 to 82 still time out without it.
- The Cython thinness DP doesn't use the pathwidth bound of the Python one. It explores
  the types in increasing number of classes (a 0-1 BFS: appending to a class costs 0, a
  new class costs 1), so the first complete type has the minimum number of classes, it
  needs no upper bound, and it only visits types with at most thin(G) classes: the bound
  of the theorem with k = thin(G). It keeps every expanded type in the B&B's seen-state
  table, which is enough because a type is first expanded with the fewest classes
  without suffix neighbors. Same values as the B&B on 1000 random graphs with up to 11
  vertices; 10^4 times faster than the Python DP and 500 times fewer states (n = 18,
  p = 0.5: 0.014 s against 156 s). The article should describe the DP this way.
- Memory limit of 2 GiB per run (`--memory-limit` of `experiments/comparison.py`, status
  `memory`). Without it, three DP runs in parallel filled the 16 GB of RAM and the swap
  of the laptop in under a minute, and systemd-oomd killed VS Code. The DP is limited by
  memory, not by time: it fills 0.5 GiB in about 0.6 s (random graphs with n = 18 to 24
  at most densities, n = 40 at p = 0.1). Report its memory limit in the setup, and the
  memory of each method if task 4 measures it.
- The proper thinness DP follows the theorem: each open class has a next vertex, chosen
  when its greatest vertex is placed (any unplaced vertex that is not another class's
  next and not forbidden, or none, which closes the class). Closed classes are only
  counted, and it explores in increasing number of classes like the thinness DP. Same
  values as the B&B on 1000 random graphs with up to 10 vertices (and as the order
  enumeration up to 7). It is much weaker than the thinness DP, as the choice of next
  vertex multiplies the states by up to n per class: with 1.5 GiB it runs out of memory
  at about n = 14 (G(14, 0.5), Q4), where the B&B takes 0.1 s, and the 4x4 grid takes
  75,533 states. With 1 GiB, one graph per size: largest solved n = 36 for thinness and
  18 for proper thinness, always stopped by memory and never by the 20 s limit.
  If the article wants a stronger proper thinness DP, the alternative is the B&B's state
  (W, multiset of (S(C), F(C))), which loses the theorem's bound but may be smaller in
  practice; not done.
- The seen-state table of both B&Bs now holds up to 16 million states
  (`DEFAULT_MAX_SEEN_ENTRIES`), not 1 million. Once the table is full, the search stops
  recognizing repeated states and blows up: of the 9 graphs of E2 that time out with the
  current defaults, 6 are solved in under 8 s with 16 million (3 G(24, 0.8) and Q5 for
  thinness, a tree with 40 vertices and a cograph with 26 for proper thinness; 30 s
  limit), using at most 765 MB. The crown with 18 vertices still times out and reached
  2.1 GB in 30 s. A full table of 16 million proper thinness states takes an estimated
  4 to 5 GB, more with over 64 vertices. So parallel runs need the harness's memory
  limit; when the table can't grow, it behaves as full and the search goes on (tested:
  with 0.3 GiB, Q5 searches as many nodes per second as with an equal cap, since the table
  no longer retries the failed allocation, which made it 2 to 8 times slower). The
  article must state the cap. The first E2 run and the Rome estimate used 1 million.
- Strong Greedy Placement (proper thinness `GREEDY_EXISTING_PART`) stays for now: without
  it, proper thinness is 13% to 24% faster on hypercubes and random graphs but solves no
  more graphs, and 3 more cographs time out. To decide after running the proper thinness
  Rome sample without it.

- The time limit can crash a run while it is in the vertex separation of Sage, which the
  heuristic for proper thinness uses: Sage changes a Python set while signals can interrupt
  it. It happened in 1 of 102 runs of a trial of the Rome graphs. The values are safe, as each
  run has its own process and the crash comes after the time is over, so `comparison.py`
  records it as a timeout, with the exit code in the column `error`.
- The limit of 1.5 GiB per run also limits the table of seen states: in the Rome sample,
  most proper thinness timeouts stopped at 8,388,608 states (2^23) and not at 16 million, as
  there was no memory to double the table. If the final Rome run uses it, the article must
  say so. A full table of 16 million took up to 2.7 GiB in E2, so the 6 GiB of E1 are enough.

## Experiments to run again
No result so far is final: every experiment runs again on the final code, from fresh CSV
files.
- [x] E2 (`experiments/optimizations.py`): the first run used the old thinness default,
  with `VERTEX_SEPARATION_BOUND`, and a seen-state table of 1 million states. It is kept in
  `experiments/optimizations-with-vertex-separation-default.csv` for the vertex separation
  numbers only. Run it again into a fresh `experiments/optimizations.csv`:
  `systemd-inhibit --what=sleep:idle pipenv run python -m experiments.optimizations`.
  Done (2026-12-19, `experiments/optimizations.csv`, 16 million seen states, 60 s): the
  same values in every configuration. Default timeouts: thinness 1 (Q6, n = 64), proper
  thinness 5 (2 crowns, Q5, 2 cographs with 30 vertices). Against the first run, the
  default of thinness solves 3 G(24, 0.8), Q5 (7.1 s, thinness 9) and the tree with 200
  vertices (56 s), and takes 0.40x the time on the graphs both solve; proper thinness
  solves the tree with 40 vertices and the cograph with 26, and takes 0.70x. Time without
  each rule, thinness: SEEN_STATES 40x (40 TO), GREEDY_EXISTING_PART 2.1x (13 TO, 10x to
  490x on cographs, crowns and complements of kK2), NEW_PART_DOMINANCE 1.8x,
  VERTEX_DOMINANCE 1.4x, NEW_PART_ONLY_IF_NEEDED 1.3x, COMPONENTS 1.3x, SYMMETRY 1.2x,
  UNLOCKING 1.01x, with PART_DOMINANCE 1.02x, with VERTEX_SEPARATION_BOUND 1.19x (8 TO),
  none 70x (65 TO). Proper thinness: SEEN_STATES 21x (15 TO), HEURISTIC_UPPER_BOUND 3.0x
  (10 TO), THINNESS_LOWER_BOUND 2.4x, GREEDY_EXISTING_PART 1.30x (7 TO; 56x on cographs,
  0.78x to 0.89x on hypercubes, random, 3-regular and grids), SYMMETRY 1.17x,
  NEW_PART_ONLY_IF_NEEDED 1.06x, GREEDY_NEW_PART 1.05x, PART_DOMINANCE 1.04x,
  COMPONENTS 1.00x, none 40x (36 TO). The TO counts include the larger graphs skipped
  after a timeout, and those the default doesn't solve either.
- [x] E2, cumulative variants: the same command and file, which only ran the new
  configurations. Done (2026-12-22), with the same values in every configuration. Graphs
  solved from no rules to all of them: thinness 56, 94 (seen states), 97, 100, 115 (Greedy
  Placement), 115, 120, 120, 120 of 121; proper thinness 64, 83 (seen states), 86, 93
  (heuristic upper bound), 93, 93, 95 (Strong Greedy Placement), 95, 95, 95 of 100.
- [x] E2, the runs skipped after a single timeout: 63 of the 224 skipped runs came after a size
  where the configuration solved 2 of the 3 graphs, so the slower configurations seemed to
  solve fewer graphs than they do. The script now skips the larger sizes only after failing
  on at least half of the graphs of a size, and those 63 rows were removed from
  `experiments/optimizations.csv` (2026-12-22; the file with them is
  `experiments/optimizations-skipping-after-one-timeout.csv`). This only does those 63 runs,
  in about an hour at most, not at the same time as E1. Done (2026-12-23), with the
  same values in every configuration. Graphs solved one rule at a time, instead of the numbers
  above: thinness 56, 94, 97, 100, 117, 117, 120, 120, 120 of 121; proper thinness 64, 84,
  88, 94, 94, 94, 95, 95, 95, 95 of 100. The command was:
  `systemd-inhibit --what=sleep:idle systemd-run --user --scope -q -p MemoryMax=8G -p MemorySwapMax=0 pipenv run python -m experiments.optimizations`
- [x] E1 (2026-12-28), [ ] the Rome graphs (`experiments/comparison.py`): after the Cython DPs (and
  OptiMathSat) are in, since adding a method or changing one invalidates its rows. Rows of
  methods that didn't change since can stay.
- [ ] The Rome time estimate above was measured with `VERTEX_SEPARATION_BOUND` in the
  default; it only matters for planning, not for the article.

## Order of work
1. [x] Both DPs in Cython, OptiMathSat, E2, statistics (code tasks 4, 6, 7 and 9).
2. [x] Run the parallel slowdown check (code task 10), to decide the jobs of E1.
3. [x] Run the Rome sample to decide on Strong Greedy Placement (code task 14): 10 graphs of
   each size from 10 to 50 vertices, about an hour. Not at the same time as the slowdown
   check.
   `systemd-inhibit --what=sleep:idle systemd-run --user --scope -q -p MemoryMax=11G -p MemorySwapMax=0 pipenv run python -m experiments.comparison --problems proper-thinness --methods branch-and-bound branch-and-bound-without-GREEDY_EXISTING_PART --families rome --rome-per-size 10 --rome-max-size 50 --memory-limit 1.5 --jobs 6 --output experiments/strong-greedy-placement.csv`
   Result (2026-12-22, `experiments/strong-greedy-placement.csv`): the machine ran out of
   memory after 616 of the 820 runs, so it has 10 graphs of each size from 10 to 39
   vertices, and 8 with 40, which neither solves. No need to finish it. Without the rule: 247
   graphs solved instead of 249, none that the default doesn't solve, and 0.96x the time
   (0.85x with 30 vertices or more). The 2 graphs lost take 5 s and 8 s with the rule.
4. [x] Run the cumulative variants of E2. [x] Then the 63 runs that were skipped too early.
5. Before each session, turn off the kernel setting that kills large processes even with free
   memory, which stopped E1 once (2026-12-24, with 9.4 GB free). It is back after a reboot:
   `echo 0 | sudo tee /sys/kernel/mm/lru_gen/min_ttl_ms`.
   [x] Run E1, [x] then the single graphs (code task 11, 2026-12-29), [ ] then the Rome graphs,
   about two days, in their own file as their memory limit is lower. With 5 jobs and not 6, as the
   sample of step 3 ran out of memory with 6:
   `systemd-inhibit --what=sleep:idle systemd-run --user --scope -q -p MemoryMax=10G -p MemorySwapMax=0 pipenv run python -m experiments.comparison --families rome --methods branch-and-bound --memory-limit 1.5 --jobs 5 --output experiments/rome.csv`
   Nothing else heavy should run next to E1. It resumes with
   the same command.
   `systemd-inhibit --what=sleep:idle systemd-run --user --scope -q -p MemoryMax=8G -p MemorySwapMax=0 pipenv run python -m experiments.comparison --graphs-per-size 50 --memory-limit 6 --jobs 1`
6. Run the bounds (13), E4 (15), and at the end the certificates (16).
7. Then the best solution on timeout (3), which changes the B&B, for E5.
