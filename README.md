# Job Application Assistant

A personal Django app that handles the slow parts of a job search (reading posts, checking fit, tailoring the CV, drafting a cover letter and tracking applications) while the final **Submit** click always stays with me.

It never applies to anything automatically, and it never invents experience: every CV and letter is built only from a stored profile, and anything uncertain is listed for review before sending.

## Features

| | |
|---|---|
| **Automatic job search** | Once a day (or on **Find jobs now**) the app queries official job APIs for each region, saves new posts, fit-checks them and lists the promising ones under **New matches**. Sources: Jooble (UAE), Adzuna and Arbeitnow (Germany), Remotive (remote roles open to the Middle East / worldwide). No site that forbids automated access is scraped. Search terms per region are editable in the admin. |
| **Job intake** | Paste a job post, or a link to it. Title, company and location are filled in automatically when possible. |
| **Fit check** | Hard blockers are checked first by deterministic rules: location and remote restrictions, visa / sponsorship / right to work, required years of experience, mandatory languages and certifications. The result is **Apply / Long shot / Skip** with short reasons, strengths and missing skills. |
| **Tailored CV (.docx)** | A one-page CV in two layouts: a two-column design (maroon accent, Verdana headings, Arial body, sidebar with skills, education, certifications and languages, clickable LinkedIn/GitHub links) and a classic single-column layout. The most relevant experience bullets are picked and ordered for each job. If LibreOffice is installed, the CV is rendered and trimmed until it fits on one page. |
| **Cover letter / email** | A draft grounded in the profile, with bracketed placeholders where only I can fill in the answer (for example, why this company). |
| **Regions** | Every job is sorted into **Dubai / UAE**, **Europe**, **Jordan** or **Other / remote**. Each region has its own visa rule and salary expectation, so a "no sponsorship" post is a blocker abroad but not at home. The tracker has a tab per region. |
| **Tracker** | One record per job: company, title, location, link, fit verdict, CV version, date applied, status (Saved / Applied / Interview / Rejected / Offer) and notes. |
| **REST API** | Everything above is also available through Django REST Framework. |

### Ground rules built into the code

- **No auto-submit.** The app produces documents; sending them is manual.
- **The profile is the single source of truth.** Experience bullets are used word for word and only selected or reordered. Profile items marked *unconfirmed* are never placed on a CV.
- **Uncertain items are surfaced.** Each generated document comes with a "check before sending" list.
- **Rules can't be overridden.** When the optional LLM is enabled, it can add blockers to the fit check but can never remove one found by the rules.

## How it works

```
                ┌──────────────┐
 paste / URL ──▶│  intake      │──▶ Job
                └──────────────┘
                       │
                ┌──────▼───────┐    rules: location, visa, years,
                │  fit check   │◀── languages, certifications, skills
                └──────┬───────┘    + optional LLM assessment
                       │
          ┌────────────┴────────────┐
   ┌──────▼───────┐          ┌──────▼───────┐
   │  tailoring   │          │ cover letter │
   │ (select and  │          │   drafting   │
   │  order only) │          └──────────────┘
   └──────┬───────┘
   ┌──────▼───────┐
   │  CV .docx    │──▶ one-page check (LibreOffice)
   └──────────────┘
```

| Path | What it holds |
|---|---|
| `profiles/` | Profile models (skills, experience bullets, credentials, languages, region preferences, facts) and the `seed_profile` command |
| `jobs/regions.py` | Region definitions and location-based region detection |
| `jobs/sources/` | One module per job API (Jooble, Adzuna, Arbeitnow, Remotive) returning a common `JobLead` |
| `jobs/services/discovery.py` | The daily search: query sources, de-duplicate, store and fit-check new jobs |
| `jobs/models.py` | `Job` (tracker record), `FitCheck`, `GeneratedDocument` |
| `jobs/services/fitcheck.py` | Rule-based hard-blocker checks and skill matching; merges the optional LLM result |
| `jobs/services/tailoring.py` | Picks and orders profile content for one job |
| `jobs/services/cv_docx.py` | python-docx renderers for both layouts and the one-page fitting loop |
| `jobs/services/cover_letter.py` | Template and LLM-drafted letters |
| `jobs/services/llm.py` | Small wrapper around the Anthropic API with structured JSON output |
| `jobs/api.py` | DRF viewsets |
| `tests/` | Unit and integration tests |

## Getting started

Requires Python 3.12+.

```bash
git clone https://github.com/Raghdsmadi/Job-application-assistant.git
cd Job-application-assistant
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env

python manage.py migrate
cp data/profile_seed.example.json data/profile_seed.json   # then edit it with your own details
python manage.py seed_profile
python manage.py createsuperuser                          # for the admin and the API
python manage.py runserver
```

Open http://127.0.0.1:8000/, add a job, and generate the documents.

The profile is edited in the Django admin (`/admin/`). `data/profile_seed.json` is git-ignored so personal details stay out of the repository.

### Optional: LLM features

Set `ANTHROPIC_API_KEY` in `.env` to turn on the richer fit check, the tailored summary and drafted letters. Without a key every feature still works using the rule-based fallback. `LLM_MODEL` and `LLM_EFFORT` can be changed in `.env`.

### Optional: automatic job search keys

Arbeitnow and Remotive need no key. For Dubai/UAE jobs get a free [Jooble API key](https://jooble.org/api/about) (`JOOBLE_KEY_UAE`); for more German jobs get a free [Adzuna key](https://developer.adzuna.com/) (`ADZUNA_APP_ID`, `ADZUNA_APP_KEY`). Run the search with `python manage.py discover_jobs`, and schedule that command daily (cron, or a PythonAnywhere scheduled task).

### Optional: one-page check

Install [LibreOffice](https://www.libreoffice.org/) so the CV can be rendered and trimmed to one page. Without it, the CV is generated with the default number of bullets.

## Deployment

Set `DJANGO_DEBUG=false`, a long random `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`, then:

```bash
python manage.py migrate
python manage.py collectstatic --noinput
gunicorn config.wsgi
```

On PythonAnywhere, clone the repository in a Bash console and run `bash scripts/pythonanywhere_setup.sh`; it creates the virtualenv, a production `.env`, the database and the WSGI file. Then add a web app with manual configuration (Python 3.13), point it at `~/.virtualenvs/jobs`, map `/static/` to `staticfiles/`, and reload.

With `DJANGO_DEBUG=false` every page requires a staff login, and generated CVs are only downloadable through a login-checked view (they are never served as public media). Static files are served by WhiteNoise. `DATABASE_URL` switches from SQLite to PostgreSQL.

## API

All endpoints need an authenticated user (session or basic auth).

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/jobs/?region=uae&status=applied&verdict=apply` | List jobs |
| `POST` | `/api/jobs/` | Create a job from `{"description": "..."}` and/or `{"url": "..."}`; runs the fit check |
| `GET` `PATCH` `DELETE` | `/api/jobs/{id}/` | Read or update tracker fields (`status`, `date_applied`, `notes`, ...) |
| `POST` | `/api/jobs/{id}/fit-check/` | Re-run the fit check |
| `POST` | `/api/jobs/{id}/cv/` | Generate a CV, `{"template": "two_column" \| "classic"}` |
| `POST` | `/api/jobs/{id}/cover-letter/` | Draft a letter, `{"kind": "letter" \| "email"}` |
| `GET` | `/api/jobs/{id}/documents/` | Generated files with their review lists |
| `GET` | `/api/profile/` | The profile, including unconfirmed items |

```bash
curl -u admin:password -X POST http://127.0.0.1:8000/api/jobs/ \
  -H "Content-Type: application/json" \
  -d '{"description": "Application Support Engineer, Dubai. 3+ years of ERP support, SQL, REST APIs..."}'
```

## Tests

```bash
python manage.py test
```

## Roadmap

- Read job-alert emails (LinkedIn, Indeed) and search official job APIs
- Weekly summary of new matching jobs
- Follow-up reminders for applications with no reply
- Interview preparation notes per job
- PostgreSQL and a React front end when needed

## License

MIT
