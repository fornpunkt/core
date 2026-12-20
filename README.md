# FornPunkt
 
This code repository holds the core monolith serving FornPunk.se.
 
### Development environment setup
 
If you are not familiar with Django, the easiest way to set up your environment is to use [just](https://just.systems/).  
 
```
just setup
just run
```
 
### Testing
 
```
python manage.py test
```
alternatively using coverage (only for identifying missing smoke tests)
 
```
pip install coverage
coverage run --source='.' manage.py test
coverage report
coverage html
```
 
### Local copy of KMR lämningar

KMR lämningar are copied from RAÄ:s Fornsök API, with changes detected through RAÄ:s [datauttag API](https://pub.raa.se/datauttag/swagger/index.html). Geometry is stored in WGS84; the unmodified Fornsök response (EPSG:3006) is kept in `raw_fornsok`.

 - `python manage.py kmr_harvest --out kmr-dump/` fetches every lämning from Fornsök into a dump (`manifest.json` plus gzipped JSONL parts). Takes about two days at the default 5 requests/second and can be resumed.
 - `python manage.py kmr_seed --from <path or https URL to manifest.json>` imports a dump. Every part is checked against its sha256 before import and imported parts are skipped on re-runs. `--limit` imports a sample. Set `KMR_SEED_AUTH` to send an `Authorization` header.
 - `python manage.py kmr_sync_changes` applies changes since the last run. Run it daily after 04:00, when RAÄ has published the previous day's changes.

The KMR lämning page, its comment feed, the type lists and the L-number/identifier resolvers read from the local copy. A lämning missing from it is fetched from Fornsök on first view and stored. L-number lookups and type lists only use the local copy, so seed before deploying to a new environment. The map still uses RAÄ:s WMS.

### Environment variables
 
All variables have default values suitable for development.
 
#### Production variables
 
 - `FP_ENVIRONMENT` - must be set to `production`
 - `DJANGO_ALLOWED_HOSTS`
 - `FP_SECRET_KEY`
 - `DISABLE_COLLECTSTATIC` - must be set to `1`
 - `DATABASE_URL`
 - `FP_EMAIL_USER` - SMTP username
 - `FP_EMAIL_PASSWORD` - SMTP password
 - `SENTRY_DSN_URI`
 - `SENTRY_SEND_DEFAULT_PII` - should only be set for debugging purposes
 - `ADMIN_PATH`
 - `HASHIDS_SALT`
 - `KMR_SEED_AUTH` - optional `Authorization` header value used by `kmr_seed` when fetching a dump from a URL
 - `FP_EMAIL_HOST` FornPunkt

