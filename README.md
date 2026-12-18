# Meta Translations Dashboard
Albanian-language operations workspace for Meta Translations, connected to MT-14's summary and MT-17's authenticated operational catalog.

## Demo (no live data)
Deploy app.py on Streamlit Community Cloud, using Python 3.11 or 3.12.
In Advanced settings > Secrets, enter only:
```toml
[dashboard]
mode = "demo"
```
The demo uses entirely invented data and makes no network requests to MT-14, MT-17 or OpenAI. The auth_test mode requires Microsoft authentication but also uses invented data.

## Live mode (only after a controlled security test)
Configure a single-tenant Microsoft Entra ID web app registration, with a redirect URI
matching your deployed URL followed by /oauth2callback. Use its application client ID,
client secret, directory tenant ID, and the object IDs of the individually authorized
users in the same Entra tenant. Do not use email addresses as access-control identifiers.
The app checks Microsoft's stable tenant/object ID claims and token expiry before any API call.
Authentication can be configured via a secret file locally or Community Cloud's Secrets page.
Never commit the actual secret file. Use values below only as placeholders.

```toml
[auth]
redirect_uri = "https://YOUR-APP.streamlit.app/oauth2callback"
cookie_secret = "REPLACE_WITH_A_LONG_RANDOM_SECRET"
client_id = "APPLICATION_CLIENT_ID"
client_secret = "APPLICATION_CLIENT_SECRET"
server_metadata_url = "https://login.microsoftonline.com/DIRECTORY_TENANT_ID/v2.0/.well-known/openid-configuration"

[dashboard]
mode = "live"
tenant_id = "DIRECTORY_TENANT_ID"
allowed_object_ids = ["AUTHORIZED_USER_OBJECT_ID"]
api_url = "https://YOUR-N8N-HOST/webhook/mt-dashboard-data"
api_key = "PRIVATE_MT_DASHBOARD_KEY"
```

Do not enter live credentials or enable business-data access until the deployment is approved for
business data, sample records have been removed, workflow execution retention has been
reviewed, and authorized/unauthorized sign-in and API scenarios have passed.
Make sure the hosting provider and its processing/retention terms are suitable for the
firm's client data and confidentiality obligations. The public repo must contain only source code.

The app does not send writes, log raw payloads, expose the API key to the browser,
follow API redirects, or use a shared data cache. Data is held in an authenticated
session for at most 60 seconds between interactions (and cleared on sign-out).
It does not provide invoice approval or write access. The read-only assistant is described below. MT-17 uses the same server-side header credential and host as MT-14; no second API key or endpoint configuration is required.
The outstanding balances view shows positive residuals on posted sales invoices,
separately by currency; this is not a net receivables ledger. The operational client
registry is not the complete AED partner registry.

## Local checks
```bash
python -m unittest discover
python -m compileall -q .
```

## Operations workspace and database assistant (v2.0)

The **Asistenti AI** menu contains quick reports that work without an AI key.
Reports are derived locally from the same authorized MT-14 snapshot. Available
reports cover positive receivable residuals, overdue and open invoices,
delivered jobs requiring verification, active deadlines, amounts invoiced
(including tax, less credit notes), period comparisons and pending reviews.
Job and client coverage may still be incomplete; a missing link does not
establish that a job is unbilled.

The **Bazat e të dhënave** explorer provides paginated search and column selection across
16 allowlisted operational datasets: jobs, clients, AED client mirror, client matching,
job candidates, invoices, invoice lines, invoice links, reconciliation, email metadata,
AI email analysis metadata, translators, translator events, Yahoo history staging and
Yahoo review, and quotations. The central verification queue brings the exception lists together.
Raw email bodies, raw evidence and attachment contents are not exposed. Staging data
remains separate from operational records until the approved import workflow runs.
QA/test datasets and unrestricted table IDs are intentionally excluded.

The AI query lab supports both a manual query builder (without an API key) and
natural-language structured query planning: filters, counts, sums, averages,
min/max, groupings, ordering and up to two predefined many-to-one joins. Every query
is validated against the allowlisted schema, evaluated on the dashboard server, and
returns at most 200 rows. Full-dataset analysis stops rather than displaying partial
totals when a dataset exceeds 15,000 rows or pagination detects count drift/duplicate
IDs. Currency amounts are never combined in a single aggregate across currencies.
A generic sum is raw arithmetic, not an accounting measure; use the fixed finance
reports for defined invoice/receivable calculations. Separate datasets are read
independently, not inside a transactional snapshot. No write actions or autonomous
approval tools are exposed; existing controlled n8n approval workflows remain in use.

To enable natural-language routing and query planning, first approve use of OpenAI for questions
and review its API processing and retention terms. Then add this separate
section to Streamlit Secrets, not to the public repository:

```toml
[assistant]
enabled = true
api_key = "PRIVATE_OPENAI_API_KEY"
model = "gpt-5.4-mini"
```

The AI receives only the question, business date (for financial reports), allowed
field names, table relationships and report/query schema, not company rows, document
contents or query/report results. Users must opt in for each question
and should not enter confidential document text, secrets or personal data.
The API request sets store=false; this is not a guarantee of zero retention.
All amounts are calculated locally using Decimal. No arbitrary operations,
SQL, email sends, changes to AED/n8n, or tools are exposed to the model.
The feature is unavailable in demo and auth_test modes. API use is billed separately.

Run tests with `python -m unittest discover`.

## Quotation pipeline (v2.1)
The **Ofertat** page uses the authenticated MT-17 quotations catalog populated by
MT-18 from operational email analysis. It displays inquiry, sent, accepted, converted,
closed and ambiguous records; test-marked quotations are hidden by default. Follow-up
flags use 24 elapsed hours after an unanswered request and 72 elapsed hours after a
sent quotation. The displayed potential value includes only sent, priced,
non-review quotes, separated by currency. These are not realized revenue.
No reminders, pricing, or emails are automatically sent. Existing controlled job
approval remains the only job-creation path. Ambiguous threads require verification;
only a human should mark a quote declined or expired through the manual disposition
field in n8n. Superseded projection records are excluded from the dashboard.
