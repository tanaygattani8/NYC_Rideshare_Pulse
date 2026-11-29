# NYC Rideshare Pulse — Project Summary

> Working repo name: **`nyc-rideshare-pulse`**. Authoritative design lives in
> [`docs/superpowers/specs/2026-07-09-nyc-rideshare-pulse-design.md`](docs/superpowers/specs/2026-07-09-nyc-rideshare-pulse-design.md).
> This file and `ARCHITECTURE_AND_PHASES.md` are the human-readable summary/plan;
> the spec is the source of truth if they ever disagree.

## What this project is
A free, open-source, portfolio-grade analytics-engineering project that takes **real** New York City ride-hailing data (NYC TLC High-Volume For-Hire Vehicle trip records — actual Uber/Lyft trips) and turns it into:

1. A cloud-hosted analytics warehouse with a proper layered data model (medallion architecture).
2. A machine learning model (fare prediction) built on top of that model.
3. A **live, code-based web dashboard** (Quarto on GitHub Pages), multi-page and consistently themed, that rebuilds itself every month.
4. An **automated monthly pipeline** (GitHub Actions) that ingests each newly published month, rebuilds the warehouse, and redeploys the dashboard — hands-off, indefinitely, at $0.

The goal is to demonstrate real analytics-engineering skill (warehouse modeling, transformation logic, automation/CI, ML integration, BI design) on *real, openly-licensed data* — not to produce another generic "Uber Power BI dashboard," of which there are many nearly identical examples already public on GitHub.

## Why this project, and why this approach
- The stack (cloud warehouse + dbt + medallion modeling + scheduled ELT + BI + ML) mirrors what real analytics-engineering / data-engineering teams use, which makes it relevant for job applications.
- Most public "Uber analysis" projects stop at CSV → BI tool, on **synthetic** data, with no warehouse, no transformation layer, no automation, and no live link. This project's differentiation is the full pipeline **on real data**, plus the fact that it keeps itself current.
- The data source publishes **monthly**, so a self-updating pipeline is nearly free to build — this is what turns a one-time analysis into a *living product* with a green pipeline badge and a clickable dashboard URL.

## Constraints (deliberately fixed)
- **Zero budget, permanently.** No paid cloud services, no paid BI licensing, no paid orchestration — and no trial-dependent foundations that expire. Standing free tiers only.
- **Open source.** Public repo, MIT license, everything-as-code (including the dashboard). No closed binary artifacts as core deliverables. Reproducible by a stranger with nothing but Python: no cloud account needed.
- **Solo, spare-time project.** Scope is deliberately phased so each phase runs end-to-end before the next begins — avoiding the common failure of six half-built subsystems.

## Core components
| Area | Choice | Why |
|---|---|---|
| Data source | **NYC TLC High-Volume FHV trip records** (real Uber/Lyft trips, monthly parquet) | Free, openly licensed, real fares/tips/tolls/**driver pay**, real timestamps and official zones. Insights and ML are true, not fabricated |
| Warehouse | **DuckDB** (in-process, open source), reading TLC's parquet files straight from their website | No server, no account, no bill, nothing that expires. Each run rebuilds every month from scratch in GitHub Actions; one month of ~20M trips loads in about a minute |
| Transformation | dbt Core (open source, not dbt Cloud) | Free, industry-standard, gives bronze → silver → gold structure with tests and docs |
| Data architecture | Medallion (bronze/raw → silver/cleaned+enriched → gold/business-level) | Standard, recognizable, demonstrates real modeling discipline |
| Data enrichment | Open-Meteo (free historical weather API) joined into silver by hour; **official TLC taxi-zone shapefile** for real geography | Weather effects on demand/fares are real because they join onto real timestamps and real places |
| Automation | **GitHub Actions** — CI on every push (the real pipeline code over a small committed sample, every dbt test, a full dashboard render, offline) and a **daily check** that rebuilds everything and redeploys the site whenever TLC publishes a new month | Free on public repos. Moves ingestion from a promise into a demonstrated, running pipeline. This is the project's headline differentiator |
| ML | Fare prediction regression on dynamically-priced HVFHV fares. Temporal split, leakage-audited. Model ladder: linear floor → XGBoost → **Google TabFM** zero-shot comparison | A real modeling problem (not relearning a taxi meter). Explainable baseline stays the anchor; TabFM shows awareness of a new technique without replacing it |
| BI / visualization | **Quarto** static site (Python + Plotly) deployed free to **GitHub Pages**; a **Power BI** report (PBIP, text-based) on the same gold tables as a showcase | Live public URL, open source, in-repo, fully CSS-themeable, rebuilt automatically by the pipeline; data fetched with the same per-query cost cap as everything else |
| Data observability | Elementary OSS (optional, Phase 7) — dbt-native, static HTML quality report | Free, sits on existing dbt tests, produces a shareable artifact |
| Cost guardrails | **Nothing to bill**: no cloud account, no secrets, no stored warehouse between runs. TLC's own files are the archive; gold aggregates (a few MB) are the only output, published with the site | Makes "this can never cost money" true by construction rather than by caps. Raw HVFHV is ~18–20M rows/month (~1 billion since 2022); history is kept as small gold aggregates, one month processed at a time |

## Visual identity
Styled after the *gist* of a clean enterprise BI look (reference: `parlhad/Uber_Power-BI_Project` — cover page, KPI-card strip, white rounded cards on grey, monochrome charts, time-slot heatmap), adapted to a black/white/grey palette with **taxi-yellow as the single accent**. Recognizably NYC, impersonating no company. The reference itself is a polished skin on synthetic data with no live link — this project matches its polish and beats it underneath with real data, a real warehouse, a running pipeline, and a clickable URL.

## Explicitly rejected or deferred choices, and why
- **Kaggle synthetic rideshare CSV** — rejected. Fabricated data yields meaningless insights, ML that learns a data generator, and unverifiable licenses (bad for open source); it's also the saturated genre this project exists to escape.
- **Snowflake** — rejected as the foundation. No standing free tier (30-day / $400 trial, then the account is suspended; re-verified July 2026). Incompatible with a *living* pipeline and with free stranger-reproducibility. Retained only as an optional Phase 7 side quest (deploy the same dbt project to a trial, publish a "same models, two warehouses" comparison, let the trial expire).
- **Looker (Google Cloud / LookML)** — rejected outright. No free tier at all; can't even be meaningfully practiced without a licensed instance.
- **Looker Studio as the primary BI layer** — rejected as primary. It gives a free live link, but it isn't in-repo, isn't open source, and can't match custom theming. Kept as an optional Phase 7 *bonus* report (second live link + resume keyword).
- **Power BI as the live dashboard** — not possible for free: the Power BI service rejects personal (Gmail) accounts, so there is no Publish to web, and it can't be refreshed from GitHub Actions. Kept as a **showcase** instead, saved in the text-based PBIP format so it lives in git.
- **Evidence.dev** — the original dashboard choice, dropped in October 2026 when Evidence moved to a paid hosted product (no free tier). Replaced by Quarto: actively maintained, Python like the rest of the project, still a static site on GitHub Pages.
- **Google BigQuery** — the original warehouse (Phases 1–3 and the dashboard were built on it). Dropped in November 2026 when the free-trial billing account closed: BigQuery's no-card "sandbox" allows only 10 GiB of *lifetime* storage that deleting data doesn't refund, no INSERT/DELETE/MERGE, and a 60-day expiry on every table, which a monthly load-then-delete pipeline can't live with. The dbt models moved to DuckDB with dialect changes only.
- **Databricks Free Edition / MotherDuck** — considered as no-card replacements. Databricks Free Edition restricts outbound internet and can shut compute off under a fair-use policy; MotherDuck's free tier is viable but needs a token secret and a vendor whose terms can change. Files plus DuckDB have neither problem.
- **Real-time / streaming ingestion** — deferred. The source publishes monthly; the monthly cron matches its real cadence and makes the batch story *demonstrated* rather than promised. Streaming would solve a problem the data doesn't pose.
- **Cloud Composer (managed Airflow)** — rejected. Fixed idle-time environment fee, incompatible with zero budget. GitHub Actions covers scheduling for free.
- **dbt Semantic Layer / MetricFlow** — rejected for v1. Solves multi-team metric drift a solo one-gold-layer project doesn't have.
- **dlt + Polars stack pivot** — rejected. A different project, not an enhancement to this one. (DuckDB itself was adopted in the BigQuery replacement above.)

## What "done" looks like for v1
- Real monthly TLC data, rebuilt from TLC's files with DuckDB and modeled bronze → silver → gold with dbt (tests + docs), enriched with real weather and zones.
- One clearly scoped ML use case (fare prediction) — temporal split, leakage-audited, baseline vs. TabFM — scored into the gold layer with an honest metrics table.
- A **live** multi-page Quarto dashboard on GitHub Pages, consistently themed, each page answering one stated analytical question, headlined by a real **platform take-rate** insight (rider fare vs. driver pay over time).
- A **monthly GitHub Actions pipeline** that has visibly run unattended, with a status badge.
- A README that reads like a real project write-up: architecture, true insights with numbers, model results, tool rationale, a "how this stays at $0" section, and a "run this yourself" guide.

## Known risks / where this could go wrong
- **TLC schema drift across months** — load-time schema checks + dbt tests gate the cron so a bad month fails loudly, not silently.
- **Run time grows with history** — every run recomputes every month (stateless by design, so TLC corrections are picked up automatically); about 1–2 minutes per month of history, well inside GitHub's job limits, and builds happen only when TLC publishes a new month.
- **TLC publishing lag/gaps** — cron is a no-op until a new month appears; the badge stays green.
- **TabFM immaturity/licensing** — the comparison is additive; if blocked, ship the explainable baseline ladder alone and say so.
- **Publishing** — solved: a Quarto static site on GitHub Pages is a genuinely free, open, live URL. (Evidence.dev, the first choice, went paid mid-project, which is why the dashboard is plain static files with no vendor in the loop.)
- **Scope creep** — this is effectively six sub-projects; the phased plan and the capped page list exist specifically to prevent stalling.
