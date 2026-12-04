# Phase 7 release notes

## Delivered

- A public product landing page, original vector mark, local font files and redesigned account screens.
- A role-specific responsive workspace with an expandable desktop sidebar, mobile dialog, active links, account controls and persistent Dark, Light or System appearance.
- A student dashboard with a readiness gauge or an evidence-needed state, assessed and sufficient competency counts, actual trends and scores, and links to recommended practice, learning plans and training.
- Redesigned assessment configuration and concentration-focused timed UI, result charts and accessible answer explanations. Recruitment templates, progression, interview practice and print views use shared components.
- Redesigned skill gaps, career comparison, scheduled tasks, assigned training and both staff workspaces. Reports retain role and policy groupings, privacy suppression and audit behavior.
- A same-origin HTTPS configuration, distinct readiness probe, schema and database-role checks, production cookie and origin validation, restricted forwarding, and a bound on concurrent Argon2 operations. Bundled and managed PostgreSQL setups are documented.

Phase 7 builds on the complete Phase 6 release. The five existing migrations, all three seed catalogues, assessment scorer, recruitment workflow, readiness equations, institutional aggregators and scope rules are retained. The schema head stays at **20261203_0005**. The ready endpoint uses **GET /api/v1/health/ready**. Existing route contracts and student authentication are preserved.

## Executed verification

Environment: Debian 13, Python 3.12.16, Node.js 24.22.3, npm 11.19.1, PostgreSQL 18.7 and Chromium 158.0.8127.0. Every application database used for this release verification was disposable and isolated on loopback. Browser captures used synthetic evidence.

| Check | Observed result |
| --- | --- |
| Backend suite | **130 passed**, including the 118 carried-forward tests and 12 production checks. |
| Chromium | **15 passed**, including account creation and refresh, roles, objective scoring, timed expiry, recruitment progression and self-review, recommendations and plans, training completion, staff protections, CSV, print styling and Phase 7 browser checks. |
| Frontend production build | TypeScript and Vite completed successfully. |
| Fresh PostgreSQL setup | Alembic reached `20261203_0005` with no schema drift. Installed 390 MCQs, 6 recruitment templates, 90 interview prompts and 6 role profiles. |
| Populated Phase 6 to Phase 7 | Matching table counts and row digests across **37 tables** after the schema check. A student session created by Phase 6 was accepted by Phase 7. |
| Backup rehearsal | PostgreSQL 18.7 custom-format dump listed successfully and restored into a separate disposable database. Table counts and row digests matched. |
| Production configuration | Both Compose variants passed config validation. Caddy validated its configuration. PostgreSQL initialization shell syntax passed. |
| Local HTTPS | Caddy with a verified local CA served the readiness endpoint and redirected HTTP. Chromium signed in, drew dashboard charts without a content policy violation, confirmed the secure cookie and signed out. |
| npm dependency audit | The configured npm registry reported zero advisories during the run. |
| Visual review | **25 rendered views** reviewed, including synthetic populated and empty states, both palettes, recruitment print, and mobile. The second pass checked resizing, nonzero assessment bars and the complete question review and plan actions. |

The automated suite exercises real server scoring and authorization. Inherited regression tests verify session expiry, revocation, ownership, report scope, roster privacy, deterministic readiness and migration compatibility. The visual suite checks dashboard widths 360, 390, 768, 1024, 1366 and 1920. The existing account regression also exercises 320 px. [Captures](visual-preview/README.md)

## Accessibility observations

Axe-core checks on the landing page in both themes, sign-in and registration, empty dashboard, mobile drawer, assessment selection, timed assessment and both staff overviews reported zero violations in the selected WCAG 2.2 A/AA rule sets. Browser keyboard actions verified focus after opening/closing the drawer and appearance control, and after dismissing timed submission. Captures were checked for recognizable headings, readable axes, status text, focus affordances, and mobile reflow. Reduced-motion, system theme and print style paths were exercised.

An extraction test caught a short contrast drop while the active staff navigation label changed themes. Theme colours now switch together. A formal WCAG audit, assistive-technology testing with NVDA and VoiceOver, and verification across Firefox and Safari remain outstanding.

## Measured performance

The table reports Vite 8.4 production build output on the same Linux environment. These are individual assets, in decimal kB. Gzip numbers are Vite measurements.

| Asset or query | Phase 6 | Phase 7 |
| --- | ---: | ---: |
| Entry JavaScript | 382.58 kB · 109.08 kB gzip | 259.54 kB · 81.83 kB gzip |
| Main CSS | 33.53 kB · 8.00 kB gzip | 57.14 kB · 12.94 kB gzip |
| Shared chart bundle | 395.39 kB · 112.61 kB gzip | 395.32 kB · 112.77 kB gzip |
| Synthetic cohort method, 250 learners and 50 scored assessments | 10 SQL statements · 0.130 s | 10 SQL statements · 0.096 s |

The entry JavaScript decreased by about 32% raw and 25% gzip. Role pages and chart code load on demand, keeping charts out of public and account pages. The redesigned views add CSS and 70,544 bytes of local WOFF2 fonts. The first-visit total varies by route and cache. Resizing charts uses a short debounce, and requests cancel when a module unmounts. The existing batch-query guard remains. The two cohort timings are single observations from a synthetic fixture and do not establish a speedup or capacity estimate. No Lighthouse score or field-latency measurement is reported.

## Deployment status and limitations

The HTTPS gateway was exercised locally. Compose files passed config validation. A full container-stack run, managed PostgreSQL connectivity, public certificate issuance, target-host firewalls and operational recovery still require host verification. No public deployment or paid resource was created. [Deployment runbook](deployment.md)

Public use with real student records still requires institutional approval, account administration and handling policies. Public signup does not verify email ownership. Secure password recovery and MFA are outside the current release. The bank, internal readiness thresholds and simulations are intended for preparation. Interview quality, workplace performance and hiring outcomes require independent human evaluation. Privacy suppression controls many small-group disclosures and still requires responsible use. [Project limitations](project-report.md#limitations-and-future-work)

## Windows acceptance

Use the README steps to back up your existing database, extract separately and copy your private settings. Confirm your local revision is unchanged and review an existing account, result, report, grant and training record. Check all three roles, both palettes, your browser's print output, PowerShell test commands and the production build. The automated release checks ran on Linux against PostgreSQL 18.7. Your Windows installation and private data were not accessed. [Windows guide](../README.md#windows-11-upgrade-from-phase-6)
