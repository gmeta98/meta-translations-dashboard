# Meta Translations Dashboard
Read-only Albanian-language operations dashboard for MT-14's version 1.0 JSON contract.

## Demo (no live data)
Deploy app.py on Streamlit Community Cloud, using Python 3.11 or 3.12.
In Advanced settings > Secrets, enter only:
```toml
[dashboard]
mode = "demo"
```
The demo uses entirely invented data and makes no network requests to MT-14.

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

Do not enter live credentials or publish MT-14 until the deployment is approved for
business data, sample records have been removed, workflow execution retention has been
reviewed, and authorized/unauthorized sign-in and API scenarios have passed.
Make sure the hosting provider and its processing/retention terms are suitable for the
firm's client data and confidentiality obligations. The public repo must contain only source code.

The app does not send writes, log raw payloads, expose the API key to the browser,
follow API redirects, or use a shared data cache. Data is held in an authenticated
session for at most 60 seconds between interactions (and cleared on sign-out).
It intentionally does not provide invoice approval or an AI assistant yet.
The outstanding balances view shows positive residuals on posted sales invoices,
separately by currency; this is not a net receivables ledger. The operational client
registry is not the complete AED partner registry.

## Local checks
```bash
python -m unittest test_dashboard_data
python -m compileall app.py dashboard_data.py
```
