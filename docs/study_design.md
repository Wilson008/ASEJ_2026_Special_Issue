# Study Design Draft v3: "Same Bar, Same Gates?"

*Draft v3, 2026-12-04. v2 (2026-12-02) revised after external review; v3 adds the collection and recall-check results and fixes the screening parameters (see Section 15 for the change logs). Target: Automated Software Engineering, Special Issue on SE for and with Trustworthy LLMs. Working deadline 2026-12-31; the guest editors granted a one-month extension, which is kept as buffer only.*

---

## 1. Title

**Same Bar, Same Gates? An Empirical Study of AI-Assisted Contributions in MISRA-Governed Open-Source Projects**

## 2. Motivation and framing

**Industry position.** Industry practice and standards converge on one position: AI-generated code gets no special treatment.
- MISRA C:2025 explicitly does not classify LLM output as "automatically generated code", so it must meet the same compliance bar as handwritten code.
- DO-178C practice treats AI-generated code like any other code.
- Generative AI tools cannot be qualified under ISO 26262 or IEC 61508.

Projects that build critical software therefore rely on their existing assurance infrastructure to keep AI contributions in check: coding standards, static analysis, CI gates and code review.

**Research question in one sentence.** Does that infrastructure actually hold for AI-assisted contributions in open-source projects governed by MISRA?

**Trustworthiness: what is and is not measured.**

| Dimension | Operationalization | RQ |
|---|---|---|
| Artifact-level assurance | Coding-standard violations introduced by contributions | RQ2 |
| Process-level assurance | AI policies, CI/static checks, code review | RQ1, RQ3, RQ4 |

The study does **not** measure:
- runtime safety (timing, determinism, hardware faults)
- functional-safety certification
- system reliability
- the trustworthiness of LLMs themselves

Rationale: static compliance and review are entry gates that code must pass before later verification stages, so they merit study in their own right.

**Safety is the motivation, not a property assigned to projects.** A project's use of MISRA does not prove that it develops safety-critical software. The study population is defined by MISRA adoption (Section 4). Safety-critical development is the application context that motivates the study.

**Positioning.** Prior work on agent-authored pull requests (e.g., the AIDev dataset and studies built on it) samples by popularity or language, typically Python. To our knowledge, no study targets projects governed by a safety-oriented coding standard, and none measures the coding-standard compliance of AI contributions in the wild. *(To be confirmed by a systematic related-work search.)*

## 3. Research questions

- **RQ1:** How prevalent are identifiable AI-assisted contributions in MISRA-governed open-source projects, in what forms do they appear, and to what extent do they align with the projects' declared AI policies?
- **RQ2:** How do the automatically detectable MISRA violations introduced by identifiable AI-assisted pull requests differ in number and type from those introduced by matched pull requests without identifiable AI signals?
- **RQ3:** How does the enforcement of assurance gates (CI checks, static analysis checks and code review) on identifiable AI-assisted pull requests compare with that on matched pull requests without identifiable AI signals?
- **RQ4:** What concerns do reviewers raise on identifiable AI-assisted pull requests, how do they compare with concerns raised on matched pull requests without identifiable AI signals, and to what extent do they relate to issues specific to safety-related development?

**Terminology (used throughout the paper)**

| Avoid | Use |
|---|---|
| AI-assisted PRs | identifiable AI-assisted PRs |
| human-authored PRs | PRs without identifiable AI signals |
| AI adoption rate | observed AI-assistance prevalence |

**Design choices**
- **Units.** Sampling unit: repository. Analysis unit: pull request. Commits are the source of attribution evidence.
- **Baseline.** The baseline for RQ2–RQ4 is matched PRs without identifiable AI signals, from the same repository and period. There is no external control group of non-MISRA repositories, and no before/after comparison around an adoption event.
- **Reporting.** Results are reported as effect sizes with confidence intervals. Null-hypothesis tests are a supporting tool, not the framing.

## 4. Target population

**Open-source software projects that adopt the MISRA coding guidelines (MISRA C or MISRA C++).**

Rationale:
1. RQ2 measures MISRA violations, so the inclusion criterion follows from the measurement instrument.
2. Different safety standards (ISO 26262, DO-178C, EN 50128, …) differ in scope, abstraction level and compliance requirements. Pooling them would reduce comparability.
3. A single, instrument-derived criterion avoids an arbitrary search-term list.

**Three concepts are kept apart:**
- referencing MISRA, which is not the same as adopting it
- adopting MISRA, which is the inclusion criterion
- developing safety-critical software, which is the motivation only

**Analysis subsets**

| Set | Content | Used for |
|---|---|---|
| Full sample | MISRA C and MISRA C++ projects | RQ1, RQ3, RQ4 |
| RQ2 subsample | Projects adopting MISRA C; their C source and header files only | RQ2 |

The RQ2 subsample matches the scope of the analyzer (cppcheck's MISRA addon targets MISRA C:2012). Whether a project uses MISRA C or MISRA C++ is recorded during screening. The specific edition (2004/2012/2023/2025) is **not** verified, due to time constraints. This is reported as a limitation.

## 5. Repository collection

### 5.1 Data source and tooling
- **API.** GitHub REST Search API (repository search and code search), executed 2026-12-01 to 2026-12-02. Raw data frozen in `data/snapshots/2026-12-02/`.
- **Sharding.** Queries returning more than 1,000 results (the API cap) are split recursively. Code search is split by file size (`size:lo..hi`, bytes). Repository search is split by creation date (`created:from..to`).
- **Logging.** Every query and shard is logged with its `total_count`, `incomplete_results` flag, truncation flag and timestamp. All results are stored in SQLite and released.
- **Metadata.** Repository metadata is fetched via batched GraphQL queries. Batches that time out (HTTP 504) are split and retried. Metadata includes stars, fork/archived status, push and last-commit dates, total PR count, primary language and C/C++ byte share.
- **No cloning.** No repository is cloned.

### 5.2 Queries (MISRA only)

Code searches are executed in the order shown: strongest and cheapest signals first.

| Channel | Query / qualifier | Signal type |
|---|---|---|
| Repository text | `"MISRA" in:name,description,readme,topics` | repo_text |
| Topic | `topic:misra`, `topic:misra-c`, `topic:misra-cpp` | repo_topic |
| Tool configuration | `"addon=misra"`, `"misra.py"`, `filename:misra.json`, `misra extension:lnt`, `misra polyspace` | tool_config |
| CI | `"MISRA"` in `path:.github` (entire directory, not only workflows), `filename:.gitlab-ci.yml`, `filename:Jenkinsfile` | ci |
| Build | `"MISRA"` in `filename:CMakeLists.txt`, `filename:Makefile` | build |
| Documentation | `"MISRA"` in `extension:md / rst / adoc / txt` | doc |
| Deviation annotation | `cppcheck-suppress misra` (unquoted, so that annotations with a bracket between the two terms match) | annotation |

**Dropped: generic source-code channel.** The planned `"MISRA" language:C` / `language:C++` queries were replaced by the deviation-annotation query. Justification (from `validation/source_channel/`): a random sample of source-channel hits showed that most matches are comments or vendored files rather than project-level evidence; [Z]% of the sampled repositories were already retrieved through other channels; the query returned [N] results, which would have required more than 1,000 shards. *(Fill [Z] and [N] from `source_sample.csv`.)*

Search signals are only used to prioritize screening. The final adoption level is determined manually in S6 (Section 6).

**Known gap.** The tool-configuration queries cover cppcheck, PC-lint and Polyspace only. Other MISRA checkers (Helix QAC, Parasoft, LDRA, Coverity, Axivion, ECLAIR) are not covered by dedicated queries. Projects using them can still be found through the documentation, CI and build channels.

### 5.3 Collection results (2026-12-02)

Repositories retrieved per channel (MISRA queries only; a repository can appear in several channels; counts include false positives, which screening removes). Source: `diagnostics/recount_table2.py`.

| Channel | Repositories |
|---|---|
| Documentation | 37,529 |
| Repository text | 10,627 |
| Tool configuration | 2,512 |
| Build | 933 |
| Deviation annotation | 763 |
| CI | 760 |
| Topic | 162 |
| **Total (distinct)** | **46,490** |

The exported `repos.csv` (64,806 rows) additionally contains repositories retrieved only by the eight non-MISRA terms of Section 5.4. These are removed in screening step S0 and do not enter the 46,490.

### 5.4 Overlap analysis (auxiliary, not used for inclusion)

Repository-text and topic searches for eight further terms were run before the scope decision: ISO 26262, IEC 61508, DO-178C, EN 50128, EN 50716, IEC 62304, ASIL and "functional safety".

These results are used **only** to describe how much the MISRA-based candidate set overlaps with the candidate sets of other safety terms. They are **not** used to estimate how many safety-related projects the MISRA-only definition misses, for two reasons:
- The searches differ in strength (seven channels for MISRA versus two for the other terms).
- Mentioning a standard does not mean following it.

### 5.5 Recall check (quasi-gold standard) — done

1. **Candidates (19)**, compiled before inspecting search results, from two sources: well-known open-source projects from safety-related domains selected by the authors (A), and open-source projects that BUGSENG lists as analyzed for MISRA compliance on its public eclairit platform (E).
2. **Confirmation.** MISRA adoption was confirmed from each project's own documentation or configuration, using the adoption definition of Section 6. Candidates whose MISRA references appeared only in third-party code or as substring matches, or that showed MISRA-related changes without a declared adoption, were not included. **12 projects** form the gold standard (`validation/recall/gold_candidates.csv`; paper Appendix, Table A1).
3. **First run: 10 of 12 retrieved.** Two misses revealed two gaps:
   - NASA cFS documents its MISRA checks in a CodeQL configuration outside `.github/workflows` → CI channel extended to all of `.github`.
   - The quoted annotation query `"cppcheck-suppress misra"` missed annotations with a bracket between the terms → quotes removed.
4. **Revised run: 11 of 12 retrieved.** The search was revised once and not further.
5. **Remaining miss: Trusted Firmware-A.** Repository-restricted queries find both its MISRA documentation and its deviation annotations, so the files are indexed; the global queries nevertheless did not return them. GitHub code search returned an incomplete set of matches.
6. **Caveat.** The gold standard favors well-known projects with explicit documentation, which are also easier to retrieve, so the check may overestimate recall.

### 5.6 Known API limitations (to report)
- Code search indexes default branches only, and only files smaller than 384 KB.
- Results are capped at 1,000 per query. Shards that cannot be split below the cap are truncated and reported (`diagnostics/truncation.py`).
- Global code search can return incomplete matches even for indexed files (Section 5.5, TF-A).
- Search results change over time. The collection date and raw data are archived.
- The search is described as *systematic*, not *exhaustive*.

## 6. Repository screening (funnel)

**Rules for the funnel**
- Steps S0–S5 are automated (`pipeline/screen.py`); S6 is manual.
- Counts are reported for every step, in a PRISMA-style flow diagram.
- All thresholds and the observation window are fixed **before** AI signals are inspected (fixed in this v3).

**Observation window: 2025-01-01 to 2026-12-01 (collection date).** The study compares matched PRs within the same period; it does not compare periods before and after an adoption event, so no pre-adoption months are needed. The window starts when identifiable AI-assisted PRs begin to appear in noticeable numbers and allows RQ1 to show the monthly trend.

| Step | Rule | Data | Notes |
|---|---|---|---|
| S0 | Repositories retrieved by at least one MISRA query | `hits` | 46,490. Removes repositories retrieved only by non-MISRA terms |
| S1 | Exclude forks, archived and unavailable repositories | metadata | |
| S4 | C/C++ share ≥ 0.3 | metadata | Share = (C + C++ bytes) / all bytes, from GitHub's language statistics. Used instead of primary language, so embedded repositories with large Python or build-script parts are kept. In S6 it is also confirmed that the C/C++ code is project-owned |
| Prefilter | Total PR count ≥ 20 | metadata | Total over the repository's whole history. A repository below 20 in total cannot reach 20 in the window. 20 is the lowest sensitivity threshold, so the prefilter excludes nothing that any analysis setting would keep |
| S3 | Last commit on the default branch within 12 months, **and** at least *N* PRs created in the window | metadata + API | Main analysis: *N* = 50 |
| S5 | At least *k* distinct non-bot PR authors in the window | API | Main analysis: *k* = 5 |
| S2 | Flag repositories whose hits lie only in likely vendored paths | hit paths | Path patterns, e.g. `vendor/`, `third_party/`, `external/`, `Drivers/`, `CMSIS/`. **Flags, not exclusions**: directory names do not reliably indicate third-party code. Flagged repositories are deprioritized and decided in S6. The pattern list is fixed in advance and reported |
| S6 (manual) | Determine adoption level and standard (MISRA C / C++). Exclude MISRA checker tools, tutorials and courses, SDK mirrors and rule-text collections | labeling sheet | See below |

Step numbers follow v2 for traceability; the execution order is cheapest first: S0 → S1 → S4 → prefilter → S3/S5 → S2 → S6.

**S3/S5 data collection.** For each repository passing the prefilter, a lightweight list of PRs created since 2024-01-01 is fetched (number, author, author type, creation date), and bots are identified from author type and known bot accounts (e.g. Dependabot, Renovate). PR counts and distinct-author counts are then computed locally for every window and threshold in the sensitivity table, without further API calls. The same list is reused for PR collection (Section 8).

**Adoption levels (assigned in S6)**

| Level | Meaning | Evidence | Included |
|---|---|---|---|
| Reference | MISRA is only mentioned | e.g. a link, a comparison, a vendored file | No |
| Declaration | The project states that it adopts MISRA | Coding guidelines, contributing docs, deviation records | Yes |
| Checking | MISRA checks are actually run | CI job, check run, or a maintained checker configuration in use | Yes |

A fourth level, "MISRA checks act as a merge constraint", is **not** used. It would require reconstructing historical branch-protection rules, which the API does not provide (see RQ3). The Declaration/Checking split is kept as a stratification variable for RQ3. The date of first adoption is not recorded (no RQ uses it).

**S6 procedure**
- **Labeling sheet.** One row per repository: URL, hit paths per channel, S2 flag. Columns to fill: adoption level, MISRA C / C++, exclusion reason, evidence URL.
- **Priority.** Repositories with at least one strong signal (tool configuration, CI, build, deviation annotation) first; repositories with documentation-only or repository-text-only signals and S2-flagged repositories after.
- **Raters.** The first author labels all repositories. A co-author independently labels a random 20–30% subset; Cohen's kappa is reported; disagreements are resolved by discussion and the guideline is refined if needed.

**Threshold sensitivity.** Vary one parameter at a time (not a full factorial design) and report the stability of the main results:

| Parameter | Main | Sensitivity |
|---|---|---|
| Minimum PR count *N* | 50 | 20, 100 |
| Minimum distinct PR authors *k* | 5 | 3, 10 |
| Activity (last commit) | 12 months | 6, 24 months |

**Expected outcome (estimate, unverified).** A few hundred candidates after S5, and tens of projects after S6. The analysis set is expected to be dominated by a few large projects.

## 7. AI-signal detection (measurement, not a filter)

**Observation window:** 2025-01-01 to 2026-12-01 (Section 6).

**Signal taxonomy.** Defined before data inspection:

| ID | Signal | Examples |
|---|---|---|
| A | Agent-authored PR (bot account) | `copilot-swe-agent`, `devin-ai-integration`, other agent apps |
| B | Commit trailers | `Co-authored-by:` naming an AI tool, `Assisted-by:`, `Generated-by:` |
| C | PR description markers | "Generated with Claude Code", tool-specific footers |
| D | Branch-name conventions | `copilot/`, `codex/`, `claude/` |

**Validation**
- **Precision:** stratified random sample of signal-positive PRs per signal type, labeled manually.
- **Detectable misses:** a random sample of signal-negative PRs is inspected manually.
- **Rater agreement:** two raters (first author and a co-author) label a shared subset; Cohen's kappa is reported.
- **Known false-positive source:** PR templates that contain the signal keyword (e.g. an empty "Assisted-by" field). Template text is detected and removed before matching.

**Claim scope and bias.** Results concern *identifiable* AI-assisted contributions only. The comparison group may contain undisclosed AI use, and **the direction of the resulting bias is unknown**. Disclosure itself may correlate with contributor experience, PR quality or project policy. Manual inspection can find some detectable misses. It cannot establish that a PR without any AI signal was written without AI.

**Pilot evidence (2026-12-02).** A keyword probe on six projects (PRs since 2025-06-01) found tens to hundreds of PRs per project mentioning "Claude Code" or "Assisted-by". For example:

| Project | "Claude Code" | "Assisted-by" |
|---|---|---|
| Zephyr | 135 | 841 |
| ArduPilot | 321 | 34 |
| PX4 | 66 | 552 |

These are raw counts with unvalidated precision, and these projects' MISRA adoption is not yet confirmed. They suggest that sample size is unlikely to be the bottleneck.

## 8. Data collection per PR

For every PR in the observation window in the included repositories (merged, closed and open), collect:
- PR metadata
- commits and their trailers
- changed files and line counts
- review events and review comments
- issue comments
- CI check runs and commit statuses, by head SHA
- merge outcome and timestamps

Data are collected via the GraphQL and REST APIs. Bot and dependency-update PRs (e.g. Dependabot, Renovate) are excluded from both groups.

## 9. Matching (baseline for RQ2–RQ4)

For each identifiable AI-assisted PR, select PRs without identifiable AI signals from the same repository with:
- creation date within ±90 days
- similar size (lines changed, files changed)
- the same top-level directory or subsystem, where possible

**Method.** Nearest-neighbour or coarsened exact matching. Covariate balance is reported. As a robustness check, a regression with covariates is run on the unmatched data.

## 10. Analysis per RQ

### RQ1: Prevalence, forms and policy alignment
- **Prevalence:** observed AI-assistance prevalence per repository and over time (monthly), by signal type and adoption level.
- **Policies:** collect AI-related contribution policies (`CONTRIBUTING`, `AI_POLICY`, governance docs) and code each as allow / ban / disclosure required / no policy. The introduction date of each policy is taken from the git history of the policy file, so that each PR is compared with the policy in force when it was opened.
- **Alignment:** compare declared policy with observed practice. For example, where disclosure is required, report which disclosure mechanisms are actually used. This comparison is descriptive. It does not attempt to estimate undisclosed use.

### RQ2: MISRA violations (RQ2 subsample: MISRA C projects, `.c`/`.h` files)

**Technical pilot first.** Run on gold-standard projects that adopt MISRA C (already confirmed, so the pilot does not wait for screening). Report:
- analysis success rate
- effect of missing headers and configuration
- rule coverage
- feasibility of violation-level matching without full builds

Go/no-go and the final scope of RQ2 depend on this pilot.

**Procedure**
1. **Differential analysis.** For each changed C file in a PR, run the analyzer on the pre-PR version and the merged (final) version of the file.
2. **Violation-level matching.** Violations are matched across the two versions by (file, rule, normalized content of the reported line and its immediate context), not by line number and not by count difference. This separates *newly introduced* from *removed* violations. A PR that fixes five old violations and introduces five new ones is therefore not counted as "no change".
3. **Analyzer.** cppcheck with the MISRA addon, which covers an automatable subset of MISRA C:2012 rules. Files that fail to analyze are recorded and reported per repository.
4. **Data handling.** File contents are fetched via the API per file and discarded after analysis. No full clones and no builds.

**Outcomes**
- newly introduced violations per changed KLOC
- removed violations per changed KLOC
- distribution of newly introduced violations over rule categories

**Model.** Negative binomial (or zero-inflated) mixed-effects model with a repository random intercept, the AI-signal group as the fixed effect, and size as an offset. Effect sizes are reported with 95% CIs.

**Claim wording.** Results are reported as "automatically detectable violations of a MISRA C:2012 rule subset". The pre/post analysis does **not** cancel all configuration noise: missing macros and headers can affect both versions differently. Measured analysis-failure rates are reported as a limitation.

**Deferred: initial vs. final version.** Analyzing the PR's first submitted version in addition to the merged version would separate generation quality from the effect of review (violations removed during review = direct evidence of gate effectiveness). This doubles the analysis effort. It is added only if the pilot shows it is cheap enough.

### RQ3: Gate enforcement

**Data-availability check first.** Run on gold-standard projects in parallel with screening: sample PRs from 2025 and 2026 and verify which check-run and status data are still retrievable. RQ3 metrics are kept or dropped based on this check.

**Distinctions recorded per PR**
- no check ran
- a check ran but its data are no longer retrievable
- a check ran and passed
- a check ran and failed

"Required check" status and historical branch-protection rules are **not** reconstructed. Current rules do not reflect the rules in force when a PR was merged.

**Dimensions, analyzed separately**

| Dimension | Metrics |
|---|---|
| Check coverage | Share of PRs with at least one CI check, and with at least one static-analysis/MISRA check, on the final head SHA |
| Check failure | Share of PRs with at least one failing check; checks re-run before merge |
| Merge despite failure | Share of merged PRs whose final head SHA has a failing check |
| Review intensity | Distinct reviewers; review comments; revision rounds (commits after the first review); approvals without comments |
| Outcome | Merge rate; time to merge |

More review comments or more CI failures do **not** by themselves mean stricter gates. They can also reflect lower code quality. The dimensions are therefore interpreted jointly, not combined into a single "strictness" score.

**Models.** Mixed-effects logistic or count models with a repository random intercept, on the matched sample. Stratified by adoption level (Declaration vs. Checking). Effect sizes are reported with CIs.

### RQ4: Reviewer concerns

**Sample.** 150 identifiable AI-assisted PRs plus 150 matched PRs without identifiable AI signals. Each PR has at least one substantive review comment. Sampling is stratified by repository.

**Coding unit.** A single review comment (inline or general), excluding bot comments and pure acknowledgements. Codes are aggregated to PR level for comparison.

**Codebook.** Deductive seed codes from industry concerns, plus inductive codes:
- coding-standard compliance
- determinism and real-time behavior
- traceability and requirements
- hardware and target constraints
- licensing and provenance
- general correctness
- style and maintainability

**Reliability.** Two coders (first author and a co-author) code 20–30% of the sample, and Cohen's kappa is reported. Disagreements are resolved by discussion. Coders are blinded to group (AI vs. comparison) where feasible: signal text such as trailers and footers is masked in the coding view.

**Comparison.** Code frequencies in the AI group vs. the comparison group, with CIs. A concern counts as more AI-associated only if it is more frequent in the AI group.

### Cross-RQ interpretation
If RQ2 shows more newly introduced violations but RQ3 shows equal gate intensity, the gates may not catch the kind of issues AI introduces. This divergence is the most informative one to discuss.

## 11. Threats to validity

**Construct**
- A MISRA mention does not mean adoption. Mitigated by S2 flags, S6 and adoption levels.
- MISRA adoption does not mean safety-critical development. Addressed by the population definition (Section 4).
- AI detection covers identifiable contributions only.
- The analyzer covers only a subset of MISRA C:2012 rules, so results are worded as "detectable violations".
- MISRA editions are not distinguished.

**Internal**
- The comparison group may contain undisclosed AI use; the direction of the bias is unknown.
- Residual confounding after matching (task type, contributor experience). Contributor tenure is a candidate covariate.
- Unretrievable historical CI data (measured, see RQ3).

**External**
- GitHub open-source projects only; industrial closed-source practice is not observed.
- Search recall: 11 of 12 gold-standard projects retrieved; the check may overestimate recall (Section 5.5). Seven channels, four of which (tool configuration, CI, build, deviation annotation) target evidence of MISRA checking.
- Sector skew: railway is nearly absent (EN 50128/EN 50716 return very few repositories). The sample leans towards automotive, drones and general embedded software.
- Results may be dominated by a few large projects. Mitigation: report per project and run a leave-one-project-out sensitivity analysis.

**Reliability**
- Search non-determinism and API limits (Section 5.6).
- Data, queries and scripts are archived.

## 12. Ethics and data protection
- Public data only.
- Contributor usernames are pseudonymized in the released dataset (GDPR applies; EU-based authors).
- Quoted review comments are kept short and not attributed to individuals.

## 13. Plan and timeline (working deadline 2026-12-31; extension to 2027-01-31 kept as buffer)

| When | Work |
|---|---|
| ~~Week 1 (to 12-03)~~ | Done: repository collection, recall check, metadata, replication repository set up |
| 12-04 – 12-08 | Screening S0–S5 (API runs overnight). S6 labeling starts; co-author labels the κ subset. In parallel on gold-standard projects: **RQ2 technical pilot** and **RQ3 CI-data availability check** |
| 12-09 – 12-14 | S6 finished. PR collection. AI-signal detection and validation. RQ1 |
| 12-15 – 12-21 | Matching. RQ3. RQ2 on the subsample. RQ4 coding with co-authors |
| 12-22 – 12-26 | Family vacation: only unattended script runs |
| 12-27 – 12-31 | Writing. Sensitivity analyses. Co-author review |

**Order of priority.** RQ1 and RQ3 come first: they form a minimal, writable core. RQ2 and RQ4 can shrink in scope if time runs short without invalidating the paper.

## 14. Open questions

Resolved in v3:
- ~~Adoption levels and excluding "merge constraint"~~: kept as in v2.
- ~~S4 threshold~~: 0.3 for the main analysis.

Still open:
1. Is violation-level matching by (file, rule, normalized line content and context) sufficient, or is a more robust method needed? (Answered by the RQ2 pilot.)
2. Is the RQ4 design (150 + 150, comment-level coding, group masking) adequate?
3. Any remaining threats to validity?

## 15. Change logs

### v2 → v3 (2026-12-04)

| Item | Change | Section |
|---|---|---|
| Deadline | Working deadline stays 2026-12-31; one-month extension granted, kept as buffer | header, 13 |
| Source-code channel | Replaced by deviation-annotation query; justification from source-channel sample | 5.2 |
| CI channel | Extended from `.github/workflows` to all of `.github` (after recall miss: NASA cFS) | 5.2, 5.5 |
| Annotation query | Quotes removed (after recall miss) | 5.2, 5.5 |
| Collection results | Per-channel counts, 46,490 distinct MISRA repositories | 5.3 |
| Recall check | 19 candidates, 12 confirmed, 10/12 → 11/12 after one revision; TF-A miss explained | 5.5 |
| Observation window | Fixed: 2025-01-01 to 2026-12-01; no pre-adoption period needed | 6, 7 |
| Screening order | S0 (MISRA-only) added; prefilter on total PRs ≥ 20; S3/S5 data collected once at the widest sensitivity setting | 6 |
| S6 raters | First author labels all; co-author labels a 20–30% subset for κ | 6 |
| Adoption date | Not recorded | 6 |
| RQ2 pilot / RQ3 check | Run on gold-standard projects, in parallel with screening | 10 |

### v1 → v2 (response to external review, 2026-12-02)

| Review point | Decision | Change |
|---|---|---|
| Define population as MISRA adoption, not "safety-related" | Adopted | Sections 1, 2, 4; title now "MISRA-Governed" |
| MISRA C vs. C++ vs. analyzer scope | Adopted, simplified | RQ2 subsample (MISRA C, `.c`/`.h`). Editions not verified |
| Four adoption levels (L0–L3) | Adopted, simplified | Three levels. "Merge constraint" dropped (not reconstructable) |
| Sensitivity analysis in 5.3 is logically flawed | Adopted | Downgraded to overlap analysis |
| Gold-standard projects must independently adopt MISRA | Adopted | Recall check |
| S4 primary language too strict | Adopted, simplified | C/C++ byte-share threshold plus a project-owned check in S6 |
| `Drivers/`, `CMSIS/` are not always third-party | Adopted | S2 flags instead of exclusions |
| Threshold sensitivity table | Adopted | Section 6 |
| Terminology ("PRs without identifiable AI signals") | Adopted | Throughout |
| Bias "toward zero" is unjustified | Adopted | Section 7: direction unknown |
| Count differencing is insufficient | Adopted | Violation-level matching (RQ2) |
| RQ2 technical pilot | Adopted | Go/no-go for RQ2 |
| Initial vs. final PR version | Deferred | Final version first; initial only if the pilot shows it is cheap |
| CI historical data availability | Adopted | Required checks / branch protection dropped |
| Separate check coverage, failure and merge constraint | Adopted | RQ3 dimensions table |
| RQ4 human baseline (150 + 150) | Adopted | RQ4 is now a comparison; RQ4 wording updated |
| Explicit trust-dimension mapping | Adopted | Section 2 table |
| Add Makefile to build channel | Adopted | Section 5.2 |
