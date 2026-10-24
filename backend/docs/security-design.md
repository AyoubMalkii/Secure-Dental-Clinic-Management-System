# Backend security decisions

`dependencies.py` makes the API the authorization boundary. Every protected operation requires a signed token; patient detail is allowed only to an administrator or the assigned dentist, with default denial. Direct document endpoints must reuse this check.

Passwords use bcrypt hashes. Tokens expire after 15 minutes by default. Production refuses the development JWT secret. The audit service records logins and record views; database permissions must prevent the application role from changing audit rows. PostgreSQL backups require encryption and restoration exercises before production use.

Pentest only an environment you own or are authorized to test. Prioritize authorization, token handling, input validation, rate limits, upload/download paths, audit integrity, CORS and headers. Do not test live patient data.
