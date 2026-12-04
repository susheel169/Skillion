# Phase 6 files

The paths below are relative to the extracted project root. All Phase 5 application files remain packaged. The Phase 5 README is retained in the documentation.

| Path | Change |
| --- | --- |
| `README.md` | Phase 6 Windows upgrade, provisioning, test and demonstration instructions |
| `docs/phase-5-reference.md` | Archived Phase 5 upgrade and usage guide |
| `docs/phase-6-methodology.md` | Architecture, permissions, privacy, definitions, endpoints, limitations and academic examples |
| `docs/phase-6-files.md` | This file inventory |
| `backend/app/main.py` | Registration of the Phase 6 API router |
| `backend/app/models/__init__.py` | Institutional ORM metadata registration |
| `backend/app/intelligence/evidence.py` | Batches existing evidence validation and includes objective elapsed time |
| `backend/app/institution/__init__.py` | Institutional package |
| `backend/app/institution/models.py` | Memberships, scopes, publications, initiatives, assignments and audit tables |
| `backend/app/institution/access.py` | Scope discovery and reusable authorization and auditing |
| `backend/app/institution/analytics.py` | Verified cohort data extraction, publication, privacy and metrics |
| `backend/app/institution/recommendations.py` | Deterministic priorities from published measures |
| `backend/app/institution/students.py` | Paginated directory and scoped preparation summaries |
| `backend/app/institution/training.py` | Initiative state, assignment, assessment linkage and comparison |
| `backend/app/institution/exports.py` | CSV rendering and spreadsheet cell protection |
| `backend/app/institution/routes.py` | Protected staff and student endpoints |
| `backend/app/cli/institution.py` | Idempotent database administration commands |
| `backend/app/cli/demo.py` | Guarded synthetic demonstration setup |
| `backend/migrations/versions/20261203_0005_add_institutional_preparation.py` | Additive institutional schema |
| `backend/tests/conftest.py` | Disposable test isolation for institutional data |
| `backend/tests/test_institution.py` | Access, privacy, training, export and cohort performance tests |
| `backend/tests/test_intelligence_migration.py` | Exercises the populated Phase 5 upgrade alongside the prior migration check |
| `backend/tests/institution_browser_data.py` | Isolated Chromium account and membership fixtures |
| `frontend/src/App.tsx` | Staff landing routes and student training routing |
| `frontend/src/navigation.ts` | Role-specific navigation |
| `frontend/src/components/layout/AppShell.tsx` | Role-scoped sidebars and home links |
| `frontend/src/features/dashboard/Dashboard.tsx` | Distinguishes assessed, sufficiently assessed and weighted evidence coverage |
| `frontend/src/main.tsx` | Loads institutional presentation styles |
| `frontend/src/institution.css` | Responsive institutional forms and print styles |
| `frontend/src/api/institution.ts` | Typed requests for the new APIs |
| `frontend/src/features/institution/FacultyWorkspace.tsx` | Staff workspaces, filters, reports and cohort comparisons |
| `frontend/src/features/institution/InstitutionChart.tsx` | Published aggregate percentage chart |
| `frontend/src/features/institution/StudentDirectory.tsx` | Staff learner lookup and printable preparation view |
| `frontend/src/features/institution/Training.tsx` | Staff initiative management and student participation |
| `frontend/e2e/institution.spec.ts` | Browser tests for staff, reports, training and role navigation |
