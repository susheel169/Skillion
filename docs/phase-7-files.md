# Phase 7 file inventory

Paths are relative to the project root. The release includes every source, test and seed file from Phase 6. The existing migrations and methodology guides remain in their original locations.

## Backend and deployment

| Change | Files | Purpose |
| --- | --- | --- |
| Updated | `.gitignore`, `backend/.env.example` | Private deployment exclusions and explicit development example |
| Updated | `backend/app/config.py`, `backend/app/db.py`, `backend/app/main.py` | Environment validation, secret files, TLS connections, production startup and application middleware |
| Updated | `backend/app/api/auth.py`, `backend/app/api/dependencies.py`, `backend/app/api/profile.py`, `backend/app/api/health.py` | Password-operation capacity and health probes |
| Added | `backend/app/api/production.py` | Strict production Host/scheme check and security headers |
| Updated | `backend/app/cli/demo.py` | Load the synthetic fixture only after checking the dedicated database |
| Added | `backend/tests/test_production.py`, `backend/tests/phase7_browser_data.py` | Production configuration and security tests, isolated rich and empty browser fixtures |
| Added | `.dockerignore`, `backend/.dockerignore`, `backend/Dockerfile`, `frontend/Dockerfile` | Minimal container contexts, non-root API and Caddy production build |
| Added | `compose.yml`, `compose.managed.yml`, `deploy/Caddyfile`, `deploy/postgres-init.sh`, `deploy/production.env.example` | Optional production runtime, managed database TLS override, gateway, bootstrap role and configuration example |

## Frontend

All paths in the next table begin at `frontend/`.

| Change | Files | Purpose |
| --- | --- | --- |
| Updated | `index.html`, `package.json`, `package-lock.json` | Brand metadata, theme boot and axe-core development dependency |
| Updated | `playwright.config.ts`, `e2e/intelligence.spec.ts` | Force development settings for the isolated browser API and assert the new accessible evidence control |
| Added | `e2e/phase7.spec.ts` | Themes, keyboard, recovery, responsive tests, accessibility scans and optional captures |
| Added | `public/skillion.svg`, `public/theme-init.js` | Vector mark and pre-render palette selection |
| Added | `public/fonts/inter.woff2`, `public/fonts/space-grotesk.woff2`, `public/fonts/Inter-OFL.txt`, `public/fonts/Space-Grotesk-OFL.txt` | Local display and body fonts with licenses |
| Added | `src/theme.css`, `src/theme.ts`, `src/product.css` | Colour system, preference persistence, public layouts and dashboard grid |
| Updated | `src/App.tsx`, `src/main.tsx`, `src/navigation.ts`, `src/components/layout/AppShell.tsx` | Public route, lazy workspace views, keyboard navigation and role-aware shell |
| Updated | `src/styles.css`, `src/account.css`, `src/assessment.css`, `src/intelligence.css`, `src/institution.css`, `src/recruitment.css` | Shared controls, themed feature surfaces, layout and print styles |
| Added | `src/components/ui/primitives.tsx`, `src/components/ui/Popover.tsx`, `src/components/ui/chart-theme.ts` | Reusable controls, chart tokens, notices and theme popover |
| Added | `src/features/landing/LandingPage.tsx` | Original landing page and methodology illustration |
| Updated | `src/features/auth/AuthPage.tsx`, `src/features/dashboard/Dashboard.tsx`, `src/features/dashboard/ReadinessTrend.tsx` | Authentication composition and preparation dashboard |
| Updated | `src/features/assessments/AssessmentBuilder.tsx`, `src/features/assessments/AttemptPage.tsx`, `src/features/assessments/ResultsPage.tsx`, `src/features/assessments/TopicChart.tsx`, `src/features/assessments/shared.tsx` | Assessment setup, controls, scoring views, chart and shared question presentation |
| Updated | `src/features/recruitment/Workspace.tsx`, `src/features/recruitment/ReportChart.tsx` | Template cards, progress steps and report visualization |
| Updated | `src/features/intelligence/CareerAlignment.tsx`, `src/features/intelligence/HistoryChart.tsx`, `src/features/intelligence/LearningPlan.tsx` | Role cards, versioned visual history, schedule and progress |
| Updated | `src/features/institution/FacultyWorkspace.tsx`, `src/features/institution/InstitutionChart.tsx`, `src/features/institution/Training.tsx` | Staff filters and dashboards, publication chart, training sections |

## Documentation and visual verification

| Change | Files | Purpose |
| --- | --- | --- |
| Updated | `README.md` | Windows upgrade and backup, dependencies, tests and troubleshooting |
| Added | `docs/phase-6-reference.md` | Archived Phase 6 setup and organization administration |
| Added | `docs/deployment.md`, `docs/phase-7-design-system.md` | Production instructions and UI system |
| Added | `docs/project-report.md`, `docs/demo-and-viva.md` | Academic documentation and private demonstration workflow |
| Added | `docs/phase-7-release.md`, `docs/phase-7-files.md` | Release measurements, limitations and this inventory |
| Added | `docs/visual-preview/README.md`, `docs/visual-preview/*.jpg` | Index and 25 screenshots of synthetic verification states |
