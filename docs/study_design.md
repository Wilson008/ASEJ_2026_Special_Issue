# Study Design Draft v2: "Same Bar, Same Gates?"

*Draft v2, 2026-12-02. Revised after external review (see Section 15 for the change log). Target: Automated Software Engineering, Special Issue on SE for and with Trustworthy LLMs (deadline 2026-12-31).*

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
- **Baseline.** The baseline for RQ2–RQ4 is matched PRs without identifiable AI signals, from the same repository and period. There is no external control group of non-MISRA repositories.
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
- **API.** GitHub REST Search API (repository search and code search), executed from 2026-12-01.
- **Sharding.** Queries returning more than 1,000 results (the API cap) are split recursively. Code search is split by file size (`size:lo..hi`, bytes). Repository search is split by creation date (`created:from..to`).
- **Logging.** Every query and shard is logged with its `total_count`, `incomplete_results` flag, truncation flag and timestamp. All results are stored in SQLite and released.
- **Metadata.** Repository metadata is fetched via batched GraphQL queries (100 repositories per request). It includes stars, fork/archived status, push and last-commit dates, PR count, primary language and C/C++ byte share.
- **No cloning.** No repository is cloned.

### 5.2 Queries (MISRA only)

Code searches are executed in the order shown: strongest and cheapest signals first, large and noisy source searches last.

| Group | Query / qualifier | Signal type |
|---|---|---|
| Repository text | `"MISRA" in:name,description,readme,topics` | repo_text |
| Topics | `topic:misra`, `topic:misra-c`, `topic:misra-cpp` | repo_topic |
| Tool config | `"addon=misra"`, `"misra.py"`, `filename:misra.json`, `misra extension:lnt`, `misra polyspace` | tool_config |
| CI | `"MISRA"` in `path:.github/workflows`, `filename:.gitlab-ci.yml`, `filename:Jenkinsfile` | ci |
| Build | `"MISRA"` in `filename:CMakeLists.txt`, `filename:Makefile` | build |
| Docs | `"MISRA"` in `extension:md / rst / adoc / txt` | doc |
| Source | `"MISRA" language:C`, `"MISRA" language:C++` (deviation annotations) | source |

Search signals are only used to prioritize screening. The final adoption level is determined manually in S6 (Section 6).

**Known gap.** The tool-config queries cover cppcheck, PC-lint and Polyspace only. Other MISRA checkers (Helix QAC, Parasoft, LDRA, Coverity, Axivion, ECLAIR) are not covered by dedicated queries. Projects using them can still be found through the docs, CI and build channels. *To be extended if time permits. The search is resumable and additive.*

### 5.3 Overlap analysis (auxiliary, not used for inclusion)

Repository-text and topic searches for eight further terms were run before the scope decision: ISO 26262, IEC 61508, DO-178C, EN 50128, EN 50716, IEC 62304, ASIL and "functional safety".

These results are used **only** to describe how much the MISRA-based candidate set overlaps with the candidate sets of other safety terms. They are **not** used to estimate how many safety-related projects the MISRA-only definition misses, for two reasons:
- The searches differ in strength (seven channels for MISRA versus two for the other terms).
- Mentioning a standard does not mean following it.

### 5.4 Known API limitations (to report)
- Code search indexes default branches only, and only files smaller than 384 KB.
- Results are capped at 1,000 per query. Shards that cannot be split below the cap are truncated and reported.
- Search results change over time. The collection date and raw data are archived.
- The search is described as *systematic*, not *exhaustive*.

## 6. Repository screening (funnel)

**Rules for the funnel**
- Steps S1–S5 are automated; S6 is manual.
- Counts are reported for every step, in a PRISMA-style flow diagram.
- All thresholds are fixed **before** AI signals are inspected.

| Step | Rule | Notes |
|---|---|---|
| S0 | All repositories with at least one MISRA hit | Raw pool (~41k on 2026-12-02, still growing) |
| S1 | Exclude forks, archived and unavailable repositories | From metadata |
| S2 | Flag hits that lie only in likely vendored paths | Path patterns, e.g. `vendor/`, `third_party/`, `external/`, `Drivers/`, `CMSIS/`. These are **flags, not automatic exclusions**: directory names do not reliably indicate third-party code. Flagged repositories are deprioritized and decided in S6. The pattern list is fixed in advance and reported |
| S3 | Activity: last commit on the default branch within 12 months, **and** at least *N* PRs in the observation window | Main analysis: *N* = 50 |
| S4 | C/C++ share of repository code ≥ *X* | Uses GitHub language byte share instead of primary language, so embedded repositories with large Python or build-script parts are kept. Proposed *X* = 0.3. In S6 it is also confirmed that the C/C++ code is project-owned |
| S5 | At least *k* distinct PR authors in the window | Main analysis: *k* = 5 |
| S6 (manual) | Determine adoption level and standard (MISRA C / C++). Exclude MISRA checker tools, tutorials and courses, SDK mirrors and rule-text collections | Two authors; disagreements resolved by discussion |

**Adoption levels (assigned in S6)**

| Level | Meaning | Evidence | Included |
|---|---|---|---|
| Reference | MISRA is only mentioned | e.g. a link, a comparison, a vendored file | No |
| Declaration | The project states that it adopts MISRA | Coding guidelines, contributing docs, deviation records | Yes |
| Checking | MISRA checks are actually run | CI job, check run, or a maintained checker configuration in use | Yes |

A fourth level, "MISRA checks act as a merge constraint", is **not** used. It would require reconstructing historical branch-protection rules, which the API does not provide (see RQ3). The Declaration/Checking split is kept as a stratification variable for RQ3.

**Threshold sensitivity.** Vary one parameter at a time (not a full factorial design) and report the stability of the main results:

| Parameter | Main | Sensitivity |
|---|---|---|
| Minimum PR count *N* | 50 | 20, 100 |
| Minimum distinct PR authors *k* | 5 | 3, 10 |
| Activity window | 12 months | 6, 24 months |

**Recall check (quasi-gold standard)**
1. Before screening, list well-known open-source projects from safety-related domains (e.g. Zephyr, Apache NuttX, PX4, ArduPilot, Autoware, openpilot).
2. Independently confirm, from each project's own documentation, which of them actually adopt MISRA.
3. Only the confirmed ones form the gold standard. A project that does not adopt MISRA and is not retrieved is **not** a false negative.
4. Report which gold-standard projects the search captures.

**Expected outcome (estimate, unverified).** A few hundred candidates after S5, and tens of projects after S6. The analysis set is expected to be dominated by a few large projects.

## 7. AI-signal detection (measurement, not a filter)

**Observation window:** to be fixed (proposed: 2025-01-01 to the collection date).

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
- **Rater agreement:** two raters label a shared subset; Cohen's kappa is reported.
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

**Technical pilot first (this week).** Run the pipeline on 3–5 representative repositories and report:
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

**Data-availability check first (this week).** Sample PRs from 2025 and 2026 and verify which check-run and status data are still retrievable. RQ3 metrics are kept or dropped based on this check.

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

**Reliability.** Two coders code 20–30% of the sample, and Cohen's kappa is reported. Disagreements are resolved by discussion. Coders are blinded to group (AI vs. comparison) where feasible: signal text such as trailers and footers is masked in the coding view.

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
- Sector skew: railway is nearly absent (EN 50128/EN 50716 return very few repositories). The sample leans towards automotive, drones and general embedded software.
- Results may be dominated by a few large projects. Mitigation: report per project and run a leave-one-project-out sensitivity analysis.

**Reliability**
- Search non-determinism and API limits (Section 5.4).
- Data, queries and scripts are archived.

## 12. Ethics and data protection
- Public data only.
- Contributor usernames are pseudonymized in the released dataset (GDPR applies; EU-based authors).
- Quoted review comments are kept short and not attributed to individuals.

## 13. Plan and timeline (deadline 2026-12-31)

| When | Work |
|---|---|
| This week | Finish repository collection (v2 script). **RQ2 technical pilot** on 3–5 repositories. **RQ3 CI-data availability check**. Email the guest editors about a possible extension |
| Week 2 | Screening S1–S6. PR collection. AI-signal detection and validation. RQ1 |
| Week 3 | Matching. RQ3. RQ2 on the subsample. RQ4 coding (second coder recruited in week 1) |
| Week 4 | Writing. Sensitivity analyses |

**Order of priority.** RQ1 and RQ3 come first: they form a minimal, writable core. RQ2 and RQ4 can shrink in scope if time runs short without invalidating the paper.

## 14. Open questions for a second review
1. Are the three adoption levels (Reference / Declaration / Checking) well defined, and is excluding "merge constraint" defensible?
2. Is violation-level matching by (file, rule, normalized line content and context) sufficient, or is a more robust method needed?
3. Is S4 with a C/C++ byte-share threshold of 0.3 reasonable?
4. Is the RQ4 design (150 + 150, comment-level coding, group masking) adequate?
5. Any remaining threats to validity?

## 15. Change log v1 → v2 (response to external review)

| Review point | Decision | Change |
|---|---|---|
| Define population as MISRA adoption, not "safety-related" | Adopted | Sections 1, 2, 4; title now "MISRA-Governed" |
| MISRA C vs. C++ vs. analyzer scope | Adopted, simplified | RQ2 subsample (MISRA C, `.c`/`.h`). Editions not verified |
| Four adoption levels (L0–L3) | Adopted, simplified | Three levels. "Merge constraint" dropped (not reconstructable) |
| Sensitivity analysis in 5.3 is logically flawed | Adopted | Downgraded to overlap analysis |
| Gold-standard projects must independently adopt MISRA | Adopted | Section 6, recall check |
| S4 primary language too strict | Adopted, simplified | C/C++ byte-share threshold plus a project-owned check in S6 |
| `Drivers/`, `CMSIS/` are not always third-party | Adopted | S2 flags instead of exclusions |
| Threshold sensitivity table | Adopted | Section 6 |
| Terminology ("PRs without identifiable AI signals") | Adopted | Throughout |
| Bias "toward zero" is unjustified | Adopted | Section 7: direction unknown |
| Count differencing is insufficient | Adopted | Violation-level matching (RQ2) |
| RQ2 technical pilot | Adopted | This week, go/no-go for RQ2 |
| Initial vs. final PR version | Deferred | Final version first; initial only if the pilot shows it is cheap |
| CI historical data availability | Adopted | Check this week; required checks / branch protection dropped |
| Separate check coverage, failure and merge constraint | Adopted | RQ3 dimensions table |
| RQ4 human baseline (150 + 150) | Adopted | RQ4 is now a comparison; RQ4 wording updated |
| Explicit trust-dimension mapping | Adopted | Section 2 table |
| Add Makefile to build channel | Adopted | Section 5.2 |
