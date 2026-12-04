# Institutional preparation methodology

Skillion Phase 6 supports educational interventions. It connects verified cohorts with the existing assessment, objective recruitment, readiness and study-plan evidence. Assessment proficiency remains the Phase 5 knowledge-driven calculation. The institution never receives a combined score across different career benchmarks. Practical workplace skills and real placement outcomes are outside the measured scope.

## Permission matrix

| Operation | Student | Faculty | Placement officer |
| --- | --- | --- | --- |
| Own student workspace and membership | Own account | — | — |
| Read scoped cohort publications and download CSV | — | Explicit cohort grant | Explicit institution grant |
| Browse named learners and open individual summaries | — | Cohort grant with individual permission | Institution grant with individual permission |
| Create, publish and archive training | — | Cohort grant with training permission | Institution grant with training permission |
| Start assigned activity or report attendance | Own active membership and assignment | — | — |
| Provision staff, enroll members, grant or revoke access | Trusted administrative terminal | Trusted administrative terminal only | Trusted administrative terminal only |

An institution has verified departments and graduation years. A cohort is one department and year within that institution. Composite PostgreSQL foreign keys prevent cross-institution department or batch links. A student has at most one active membership. Revocation stamps the old row and retains historical activity. Faculty grants refer to exactly one cohort. Placement officer grants refer to one institution. The API rechecks the assignment and current account role for each request. An organizational email domain and self-reported profile fields confer no authority. Public registration remains student-only.

Student-facing membership lists named staff with individual-summary access. Individual summaries require explicit support permission, including for small cohorts. They contain scoped preparation data, never interview free text, self-review notes, email, credentials or session records. The audit log records actor, action, target and scope for individual summary opens, CSV exports, publication and training updates. Terminal actions record the administrative event without inventing an administrator account ID. Authorized staff access is covered by institutional policy and local audit procedures.

## Publication and privacy

A published report is a fixed department-and-batch cell in a UTC calendar month. It is created on demand for the current month through its most recent whole UTC hour. Only authorized cohort publications are presented. Institution screens display a table of separate authorized cohorts. A side-by-side comparison requires matching reporting cuts. Prior months remain available when a saved publication exists and its roster is still valid. A new publication is withheld when a previously published roster or its threshold changes. The app never recomputes an overlapping subtotal from an arbitrary learner filter.

The minimum is configurable per institution with a floor of five. The cohort-size gate runs before evidence extraction. When a distribution compares reported subgroups, a small nonempty cell withholds the full distribution or its associated measures. For example, if eight learners include seven participants and one nonparticipant, the participation rate and its denominator are withheld. Readiness groups use the same rule for the published role partition and then for eligible / unavailable and band distributions within each role. No hidden counts are serialized to the browser or CSV. Report filters select already-protected rows. CSV and chart data come from the same publication. Consult the ONS guidance for the rationale behind avoiding overlapping totals. [Disclosure control guidance](https://www.ons.gov.uk/methodology/methodologytopicsandstatisticalconcepts/disclosurecontrol/policyonprotectingconfidentialityintablesofbirthanddeathstatistics)

The policy controls structural differencing through overlapping cohort filters, alternate exports, and same-month roster changes. Threshold suppression is a disclosure-control heuristic. External knowledge and observations across periods can still support inference, so exports remain restricted to authorized staff and subject to internal handling policies. The app supplies no public report share URLs. Training participation is separately restricted to actors with the training grant and applies partition suppression to assigned, assessment-started, verified and manual status cells.

CSV uses standardized quoting and neutralizes formula-like untrusted cells, including misleading whitespace and common full-width variants. Reports omit identifiable learners from CSV. Individual summaries have a browser print view. See the guidance on spreadsheet interpretation. [OWASP CSV injection](https://community.owasp.org/attacks/CSV_Injection)

## Data flow and metrics

```mermaid
flowchart TD
    A["Verified membership"] --> C["Authorized cohort"]
    B["Explicit staff grant"] --> C
    C --> D["Validated question evidence"]
    D --> E["Phase 5 proficiency and readiness"]
    E --> F["Privacy-controlled publication"]
    F --> G["Dashboard and CSV"]
    C --> H["Training assignments"]
```

| Measure | Definition and sample |
| --- | --- |
| Verified enrollment | Active enrolled learners at publication. Students outside the cohort contribute no evidence. |
| Active students | Unique enrolled learners with a scored assessment, objective recruitment activity or recorded plan task work in the observation period, divided by enrollment. |
| Assessment participation and completion | Distinct enrolled learners with valid scored standalone attempts divided by enrollment. Completion counts and means use attempts, with participants or attempts reported alongside the result. |
| Learning participation | Enrolled learners whose learning plans overlap the period. Manual and verified learning activity are separate distinct-learner shares. |
| Evidence and readiness | Phase 5's 90-day evidence lookback as of the reporting cut. Latest valid observations per question, recency and difficulty weighting, role requirements, critical-topic gates, and weighted coverage are reused. An unavailable score supplies no value to a mean or median. |
| Readiness bands | Internal preparation labels. Compatible scores are grouped by career role, role version and algorithm version. Coverage bins can compare evidence sufficiency without pooling readiness indices. |
| Skill gaps | Sufficient and insufficient topic samples use the role's configured minimum. Median proficiency and counts against role targets use sufficiently assessed learners. No evidence triggers diagnostics. Difficulty accuracy is the average of learner-level weighted accuracy with the configured minimum distinct questions at that level. |
| Recruitment | Simulations count distinct runs and/or distinct learners as labeled. Qualification by template and stage uses evaluated objective rounds. Student view in aggregate uses each learner's latest evaluated round. Unstarted later rounds and written self-review contribute no failures. |
| Elimination patterns | Objective cutoff shortfall, elapsed time and incorrect or unanswered items where subgroup size allows publication. |
| Trend | Scored standalone attempts in disjoint seven-day slices of the same published month, released only with an adequately sized visible partition. |
| Training | A phase-specific initiative belongs to one verified cohort. Verified completion comes from its linked scored attempt within the due date. Manual participation is displayed separately. |

Synthetic arithmetic example. A cohort enrolls 20 students. Fifteen have a scored assessment, giving 75% participation. If 10 compatible learners have a readiness index and 10 do not, mean readiness uses only the 10 indices. If five eligible indices are 60 and five are 80, mean and median are 70. In a simulation stage with 15 evaluated rounds (and 10 passes), attempt-level qualification is 10/15. If 8 of 12 unique students passed their latest corresponding round, the underlying student rate is 8/12. Under a privacy floor of five, the four-student complement withholds that student rate in the release. These values are synthetic examples.

## Training workflow

An authorized staff member saves a draft, edits its topic and dates, then publishes it to active verified cohort members. One assignment is retained per initiative and membership. Staff can include new verified members without rewriting history. Assessment-linked activities carry the student's own idempotent attempt. Ordinary assessments can supply proficiency evidence but cannot verify an unrelated initiative. Manual pickup records participation only. An initiative can close as completed or cancelled and then archive. The status of the cohort initiative does not confer individual completion.

Institutional recommendations are derived from the released results. Missing diagnostics rank first, followed by sufficient significant gaps, supported objective elimination patterns, difficulty weaknesses, related foundations, and maintenance. Each published recommendation includes the available sample and a concrete training purpose. Their purpose is allocating instruction, with human review of interventions and student needs.

The optional before-and-after report compares the same authorized learners across equal windows immediately before and after the configured initiative. It requires a closed initiative, fully elapsed follow-up period, sufficient pairing, disjoint question IDs, matching difficulty distributions and one consistent practice mode. It runs both windows through the same Phase 5 topic calculation. This topic comparison does not use a role index. An unavailable comparison is expected for many small or repeated question sets. Observed changes have no causal interpretation.

## API routes and persistence

All paths are under `/api/v1/institutional`. Reads require a current session. Writes reuse trusted origin and request-header checks. Identifiers are parsed as UUIDs before scopes are applied.

| Path | Access |
| --- | --- |
| `GET /cohorts`, `GET /institutions/{id}/overview` | Staff with current grants. Scoped discovery and published cell summaries. |
| `GET/POST /cohorts/{id}/report`, `GET /cohorts/{id}/export` | Cohort aggregate permission. The post creates a publication for the current month. Export records an audit event. |
| `GET /cohorts/{id}/students`, `GET /cohorts/{id}/students/{student}` | Individual summary permission. Directory is paginated and uses name or roll number sorting. |
| `GET/POST /cohorts/{id}/training` and `/training/{initiative}/...` | Training permission. Draft configuration, status, assignment and participation report. |
| `GET /topics` | Staff. Installed topic catalogue. |
| `GET /membership`, `GET /assigned-training` | Student. Own active membership and activities. |
| `POST /assigned-training/{assignment}/start`, `POST /assigned-training/{assignment}/complete` | Student. Requires a current membership, owned assignment and eligible training action. |

Migration `20261203_0005` creates ten institutional tables. It populates no accounts, associations or results. UUIDs, unique active-membership and grant indexes, row locks, and immutable application-level publications coordinate concurrent actions. Training assignment uniqueness protects against publication retries. Assessment integrity and expiry remain with the existing engine.

## Operational limits and evaluation

The dashboard reads stored publications on normal navigation. Report generation batches evidence across learners using the existing extraction logic with no per-learner SQL query. Reports cap a cell at 2,000 learners, and directories and initiatives paginate. The observed synthetic benchmark covered 250 learners with 50 scored assessments. Real latency grows with the number of finalized question records in the evidence window. Institution-wide totals, publication reconstruction, simultaneous multi-institution membership, and interactive cohort assignment editing are deferred.

Use synthetic test evidence for technical viva demonstrations. A useful future study would compare instructional outcomes against unseen assessments and blinded practical rubrics, with consent, governance review, and predeclared analysis. The current release establishes software correctness in its tests and descriptive reporting behavior. Real-world effectiveness and adoption require separate study.
