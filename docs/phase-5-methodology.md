# Explainable placement readiness methodology

Skillion Phase 5 implements a versioned, knowledge-driven preparation engine. It applies explicit formulas and deterministic rules to assessment evidence. There is no training pipeline or statistical probability model. The score measures attained internal preparation targets for the competencies represented by the question bank.

## Evidence and eligibility

The sources are finalized standalone assessments and finalized objective aptitude and technical recruitment rounds. Scored recruitment rounds are read from the same question and answer snapshots as standalone assessments, with additional round, ownership, timer and cutoff checks. A scored round remains evidence even if a later round was abandoned. An unfinished draft supplies exposure history only. Invalid or inconsistent grades are excluded rather than repaired. Verification checks include the snapshot question count, distinct question IDs, topic, difficulty and positions, the selected and correct option ranges, and count arithmetic in the saved result.

Profile target preferences can personalize the selected role. Self-reported skills, CGPA, college and personal characteristics provide no numeric evidence. The dashboard reports objective round qualification, latest distinct timed accuracy and written interview practice separately. Written responses and self-review are outside the proficiency calculation.

All scoring timestamps are UTC-aware. The evidence window for policy 1.0.0 is the inclusive interval from calculation time minus 90 days through calculation time. For each student, each distinct stable question ID contributes its latest valid finalized response in that window. The completion timestamp and attempt UUID break ties deterministically. Earlier responses support first-to-latest changes and repeat counts only. An earlier correct response can be replaced by a later incorrect or unanswered one. With repeated practice, familiarity can improve performance on known questions. Seeing the same question again does not expand evidence coverage or sample size.

Every estimate exposes the distinct total, correct/incorrect/unanswered counts, weighted accuracy, latest evidence date, difficulty distribution, context and source counts, and repeated exposure within the window. The evidence quality assessment also describes difficulty breadth and recency. A topic is labeled recent if its newest valid response is at most 30 days old.

| Distinct questions | Evidence level |
| --- | --- |
| 0 | No evidence. Proficiency is unavailable. |
| 1–9 | Limited evidence |
| 10–19 | Moderate evidence |
| 20+ | Stronger evidence |

These are engineering thresholds, with no statistically calibrated confidence interpretation.

## Mathematical definition

For a valid latest response with age `a` in days and difficulty `d`, let `c` be 1 if correct and 0 for an incorrect or finalized unanswered response.

```text
recency(a) = 2 ** (-a / 60)
difficulty(Easy, Medium, Hard) = (1.0, 1.25, 1.5)
weight = difficulty(d) × recency(a)
weighted accuracy = Σ(weight × c) / Σ(weight)
topic proficiency = 100 × weighted accuracy
```

There is no numeric estimate for an empty sample. A valid sample with zero correct responses gives a proficiency of 0. The implementation anchors recency to the newest sample timestamp for that topic. This divides every weight by the same positive factor and produces the same ratio as calculation-time weighting, which is why shifting the calculation time without changing evidence does not drift the ratio. Age is measured in fractional days. The engine uses Decimal arithmetic at 40-digit working precision and presentation rounding occurs after evidence gates and bands are determined.

For each measured role competency `j`, let `wⱼ` be the configured role weight, `tⱼ` its nonzero target and `pⱼ` its proficiency. The initial roles use at least 10 distinct responses per competency, with policy and role minimums both enforced. For every eligible positive-weight competency:

```text
attainmentⱼ = min(pⱼ / tⱼ, 1)
weighted attainmentⱼ = wⱼ × attainmentⱼ
evidence coverage = 100 × Σ(eligible weights) / Σ(all role weights)
readiness = 100 × Σ(weighted attainment for eligible topics) / Σ(eligible weights)
gapⱼ = max(tⱼ − pⱼ, 0)              when proficiency is available
gap priorityⱼ = wⱼ × gapⱼ / tⱼ      when the competency is eligible
```

The engine publishes a role index only if coverage is at least 70%, all critical topics are eligible, and eligible topics provide at least 30 distinct questions in total. Unassessed topics contribute neither points nor denominator weight to readiness. They do count against coverage. A zero-weight supporting competency can have its own estimate but contributes neither points nor evidence to the role index. The API explicitly reports all failing gates and missing evidence. A raw relative gap of at least 25% of the target is labeled significant when evidence is sufficient.

| Index range | Internal descriptive band |
| --- | --- |
| `0 ≤ x < 50` | Foundation development |
| `50 ≤ x < 70` | Developing preparation |
| `70 ≤ x < 85` | Approaching benchmark |
| `85 ≤ x ≤ 100` | Strong alignment with assessed benchmarks |

A student's overall role coverage, unmeasured competencies and target version accompany the score. Cross-role comparison groups roles by whether they meet the gates. Assessment scores, mock-round cutoffs, and readiness indices describe different quantities.

## Worked examples using synthetic inputs

| Example | Calculation | Result |
| --- | --- | --- |
| A | Assume 20 distinct questions per topic with enough coverage. A has proficiency 60, target 80 and weight 0.6, giving attainment 0.75. B has proficiency 90, target 90 and weight 0.4, giving 1.0. | `100 × (0.6 × 0.75 + 0.4 × 1.0) = 85` with 100% coverage. |
| B | Only A is eligible, with weight 0.6 out of 1 and at least 30 responses. | Coverage is 60%. The readiness index is unavailable. |
| C | One correct Easy and one incorrect Hard at the same time have relative weights 1 and 1.5. | `1 / (1 + 1.5) = 0.4`. Proficiency is 40 with limited evidence. |
| D | Twenty correct attempts use the same question ID. | One contributing distinct response and 19 repeated exposures. Evidence stays limited. |
| Recency | A correct Easy response is 60 days older than an incorrect Easy response completed now. | The older response has half the weight. Proficiency is `100 × 0.5 / 1.5`, approximately 33.33. |

## Career benchmark coverage

| Role | Critical topics in v1 | Examples of competencies outside the MCQ bank |
| --- | --- | --- |
| IT Services Graduate Engineer | Quantitative aptitude, logical reasoning, Java | Collaborative code contribution, Git workflows, client communication |
| Software Engineer | Data structures and algorithms, Java, OOP | Feature delivery, debugging production code, code review |
| Full-Stack Developer | SQL, Python, computer networks | React, API construction, and integration testing |
| Backend Developer | SQL, DBMS, Java | Designing and operating a real service, deployment, performance diagnosis |
| Quality Assurance / Software Tester | Logical reasoning, SQL, data interpretation | Exploratory testing, bug triage, automation frameworks |
| Technical Support Associate | Computer networks, operating systems, verbal ability | Ticket escalation, live support communication, hands-on troubleshooting |

Topic and target details come from [the versioned profiles](../backend/intelligence_bank/roles.json). These are internal preparation benchmarks. An MCQ estimate measures performance on mapped questions rather than directly observing a workplace task.

## Recommendation and study logic

The deterministic recommendation order starts with missing evidence in critical topics. It then evaluates significant gaps by weighted priority, prerequisites of weak topics, recent objective elimination evidence, remaining diagnostics or moderate gaps, and maintenance. Recent elimination evidence gives the actual missed count and cutoff. A pattern can inform practice without establishing why a student missed the item. Recommendations can cite unanswered patterns, proficiency versus target and difficulty-specific results. Each recommendation includes an executable next step or concept exercise and a reason tied to the evidence.

Adaptive progression uses the highest difficulty with at least five distinct valid responses. Below 50% weighted accuracy, it recommends revision and an easier set where possible. From 50% up to 80%, it continues at that level. At or above 80% it recommends the next difficulty, or continues on Hard. With fewer than five at any level it recommends a diagnostic, without inferring a level change. Before launching a set, the engine checks the installed bank, using the nearest supported difficulty or a mixed set when necessary. Previously unseen questions are selected first across all prior exposures. Where a set includes seen questions, the interface shows the repeats. The full scoring policy still applies to completed revision sets.

The planner schedules diagnostic assessments, concept exercises, targeted and timed practice, recruitment preparation, written interview practice and review of incorrect or unanswered questions. Which tasks appear depends on evidence and the study days available. The initial rule schedules one focused task per available day, rotates selected priorities, and avoids scheduling more minutes than requested. Manual tasks are self-reported. An assessment received through a linked plan task is verified after a valid finalized submission, regardless of its score. This verifies completion rather than mastery.

## Evaluation and viva

The evaluation uses clearly labeled synthetic fixtures. Tests set known response histories, verify exact examples A–D and threshold boundaries, and compare real PostgreSQL and browser payloads against expected outcomes. The migration test installs the Phase 4 revision in a disposable schema, seeds the original catalogues, creates an account, session, scored assessments, a simulated interview with review and a report, and compares every prior table before and after migration. The README documents how to run the backend tests and Playwright tests in isolated databases. No synthetic fixtures are inserted by the production seeds.

A concise viva explanation is that Skillion is knowledge-driven. It applies domain rules to evidence without learning parameters from historical hires. For example, 20 repeated correct responses count as one question, and missing critical evidence can block a score even when aggregate coverage is high. The role-specific result can be reconstructed from the saved topic counts, policy, targets and index contributions.

### Limits and a future validation study

The question bank is finite and reusable. Familiarity with a question can affect its latest correctness, while breadth, window and sample gates limit inflation of evidence counts. Difficulty labels, weights, cutoffs and band thresholds are engineering choices. A high index describes performance against the covered targets. It does not establish workplace competence, career suitability or a hiring outcome. Self-reported study and written interview ratings remain separate indicators.

Snapshots are recorded for the primary role while the API is active or when a student selects a role. Rapid updates can be coalesced. Historical trend points are not retrospectively fabricated and a version change starts a separate series. The plan uses short scheduled tasks, with practical skills and subjective interview quality requiring human review.

For future validation, obtain consent and institutional approval for a study with anonymized data. Define preparation outcomes before analysis, use unseen holdout items, compare with human-reviewed practical tasks under consistent rubrics, report uncertainty and subgroup behavior, and test whether changes remain stable over time. Record selection and participation bias. Separate classroom preparation from actual hiring decisions. Phase 5 has no real-world validation statistics.
