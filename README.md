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
 - `FP_CLIENT_IP_HEADER` - (optional) the request header in which the proxy puts the client's IP address, for example `do-connecting-ip` on DigitalOcean App Platform. Signups and password resets are only limited per IP address when it's set. Only use a header that clients can't forge.
 - `FP_EMAIL_HOST` FornPunkt

