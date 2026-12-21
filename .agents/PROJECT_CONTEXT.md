# PROJECT_CONTEXT.md — Master Architecture and Domain Context · pytest-wallet-api-suite

> **Updated:** 2026-12-21 · Working rules: `AGENTS.md` · Status and backlog: `ROADMAP.md` · History: `LOGS.md`.
> **How to read:** hot up to `<!-- end-hot -->` (§1–§5) plus §10.0 `[HOT]`; the rest is cold, opened on demand through the **Map** below. Numbering preserved.

## Reading map (on demand)
> **Hot** = §1–§5 + §10.0 (index, `[HOT]`). **Cold** = §6–§9 and §10.1+; open with `Grep` (route, identifier, name, tag).

| Section (cold) | What it answers | Read when |
|---|---|---|
| §6 Business rules | domain rules, states, transitions | the task touches that rule; before stating the expected behavior |
| §7 Permissions and access | who can do what, by scope | a task/test ties a permission to a behavior |
| §8 Contracts per route / interface | measured status, fields, errors | **always** before writing against a route/interface: `Grep` the route |
| §9 Money and idempotency | cents arithmetic, `Idempotency-Key` semantics, concurrent transfers | the task touches Money and idempotency |
| §10.1+ Inventory | each test with its location and what it does | duplicates before creating; impact of an issue/PR; locating by symptom |

---

## 1. Overview and Canonical Count
Python + pytest QA suite for an own wallet & transfers API (FastAPI + PostgreSQL) with a minimal web UI. Purpose: a public portfolio repo covering pytest, Docker, Pact, Newman, Playwright a11y/visual and a written test strategy. **Status:** tools and releases decided; design doc pending (`ROADMAP.md` P0-01); no code yet.

| Test file / group | Qty | Scope | Notes |
|---|---|---|---|
| (fill in from the repository) | | | |
| **Total** | **0** | | |

Current state of exceptions (disabled, pending validation): see `ROADMAP.md` §1. History: `LOGS.md` §1.

---

## 2. Technology Stack
- Decided 2026-12-21 (operator): Python 3.13 + **uv** · **FastAPI** + **SQLAlchemy 2 async** + **Alembic** + **PostgreSQL 17** · UI **Jinja2 + HTMX** · antifraud microservice (FastAPI).
- Tests: **pytest** + httpx + **Testcontainers** · **Hypothesis** + **Schemathesis** · **Pact** (pact-python) + **Postman/Newman** · **Playwright for Python** + axe-core + visual snapshots · **Locust**.
- Gates: ruff (lint + format) + mypy strict + pytest-cov ≥ 90% + pre-commit · CI: GitHub Actions · report: **Allure** on GitHub Pages.

---

## 3. Directory Structure
```text
.agents/   # ACF memory (this folder)
(app/ and tests/ created in P1-01)
```

---

## 4. Environment Variables and Configuration
- Planned: `DATABASE_URL`, `JWT_SECRET` in a git-ignored `.env`; `.env.example` committed.

---

## 5. Architecture
- Planned: web UI (consumer) → FastAPI (provider) → PostgreSQL; tests run in their own compose service against the API.

---

<!-- end-hot -->

# On-demand sections (cold) — open through the Map; §10.0 is the only hot block below this point

## 6. Business and Domain Rules
### Wallets and transfers
- (no rules recorded yet — only what was measured/confirmed)

## 7. Permissions and Access
- (no records yet)

## 8. Contracts per Route / Interface `[ROUTE]`
| `[ROUTE]` | Contract | Source (PR/issue) |
|---|---|---|
| (no records yet) | | |

## 9. Money and idempotency
- (no records yet)

## 10. Canonical Inventory of tests
> **How to use:** Grep by route, PR, name or tag — the §10.0 index says where it is; each §10.x row has the location (`L:` checked by Grep), the name and what it does/validates. Sync: `AGENTS.md` `[R-SYNC]`.

### 10.0 Index `[HOT]`
| File · group | Identifiers | Qty | Area | Routes · PR |
|---|---|---|---|---|
| (fill in) | | | | |

### 10.1 (no test files yet)
| # | Location | Name | What it does/validates |
|---|---|---|---|
| (fill in) | | | |
