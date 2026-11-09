# Backend security design: D5 decision → code → test

Every row of Deliverable 5 Section 2 and every boundary of Section 1, with where it is implemented and which test checks it.
Tests are in `backend/tests/test_d5_design.py` unless marked D4 (`test_security_contract.py`).

## 2.1 Authentication

| D5 decision | Code | Test |
|---|---|---|
| bcrypt cost 12; passwords 14–64 chars, no composition rules, not in the 10,000 most common, no clinic/role words (SR-07, SR-08) | `app/security.py` `hash_password`, `password_policy_error`; list in `app/data/common_passwords.txt` (SecLists 10k) | `test_password_hash_is_bcrypt_and_never_plaintext`, `test_weak_passwords_are_rejected` |
| 5 failures lock 15 min; same 401 text and same lockout for unknown emails; 20 logins per IP per minute (SR-02) | `app/routers/auth.py` `login`; `app/services/throttle.py` | D4 `test_fifth_failed_login_locks_account`, `test_unknown_email_gets_same_message_and_same_lockout`, `test_lockout_is_recorded`, `test_per_ip_login_rate_limit` |
| Admin password reset: random temporary password, shown once, 24 h, single use, must be changed; all sessions revoked; own change needs current password (FR-01, SR-09) | `app/routers/admin.py` `reset_password`; `auth.py` `change_password`; `dependencies.py` `PASSWORD_CHANGE_ROUTES` | `test_admin_password_reset_temporary_password_flow`, `test_expired_temporary_password_is_refused` |
| TOTP MFA for administrators, each code usable once; admin functions locked until enrolled | `app/security.py` `verify_totp`; `auth.py` `mfa_setup`, `mfa_verify`, `login`; `dependencies.py` `require_admin` | `test_admin_functions_require_mfa_enrollment`, `test_enrolled_admin_needs_a_fresh_totp_code` |

## 2.2 Sessions

| D5 decision | Code | Test |
|---|---|---|
| 15-min JWT (HS256 pinned, `sub`, `ver`, `jti`, `iat`, `exp`) kept in memory by the SPA | `app/security.py`; `frontend/src/api.js` | `test_access_token_signed_with_none_or_other_key_is_rejected` |
| Opaque refresh token, SHA-256 hash stored, rotated every use; reuse revokes the whole session family | `app/models.py` `RefreshToken`; `auth.py` `refresh` | `test_refresh_cookie_flags_and_rotation`, `test_reused_refresh_token_revokes_the_session_family` |
| Cookie `__Host-oc_refresh`: HttpOnly, Secure, SameSite=Strict, Path=/ | `auth.py` `set_refresh_cookie`; `config.py` `refresh_cookie_name` | `test_refresh_cookie_flags_and_rotation` |
| 30-min idle, 10-hour absolute limit | `auth.py` `refresh` | `test_idle_and_absolute_session_limits` |
| Logout revokes the access token (`jti`) and the refresh family; deactivation, reset and password change raise `token_version` | `auth.py` `logout`, `revoke_all_sessions`; `dependencies.py` `current_user` | D4 `test_logout_invalidates_token`, `test_logout_revokes_access_and_refresh_tokens`, `test_deactivated_user_is_rejected_immediately` |

## 2.3 Access control (Key Decision 1)

| D5 decision | Code | Test |
|---|---|---|
| Deny by default: only `/health`, `/auth/token`, `/auth/refresh` are public; every router carries `current_user` | `app/main.py` `PUBLIC_ROUTES`; `dependencies=[Depends(current_user)]` on every router | `test_every_non_public_route_requires_authentication`, D4 `test_protected_routes_require_authentication` |
| Role from the database, never the client; admin router requires admin + MFA | `dependencies.py` `require_roles`, `require_admin`; `app/routers/admin.py` | D4 `test_admin_route_rejects_receptionist`, `test_role_in_request_body_is_ignored` |
| One `PatientAccessPolicy` for every patient, clinical, prescription, document and search query; dentists only own patients (assigned or with an appointment); receptionists basic fields only; administrators no clinical data | `app/policies.py`; used in `routers/patients.py`, `routers/documents.py` | D4 `test_record_scope_rejects_unassigned_dentist`, D4 `test_receptionist_sees_basic_patient_details_not_clinical_history`, `test_administrator_cannot_read_clinical_data`, `test_dentist_gains_access_through_an_appointment`, `test_clinical_records_and_prescriptions_are_assigned_dentist_only`, `test_search_is_filtered_by_the_access_policy` |
| Every denial is a 403 plus an `access_denied` audit row | `dependencies.py` `deny` | `test_denied_access_is_logged` |
| SR-12 snooping flag: more than 40 views/searches per user per hour creates one review flag | `app/services/audit.py` `check_snooping`; `GET /api/v1/admin/review-flags` | `test_snooping_threshold_creates_one_review_flag` |

## 2.4 Input and output

| D5 decision | Code | Test |
|---|---|---|
| Pydantic schemas with `extra="forbid"` and limits; 422 responses never echo submitted values (SR-03) | `app/schemas.py`; `main.py` `validation_error` | `test_unknown_fields_and_bad_types_are_rejected_without_echoing_input`, `test_role_in_request_body_is_ignored` |
| SQLAlchemy bound parameters only | all routers | `test_search_is_filtered_by_the_access_policy` (injection string returns nothing) |
| CSP, nosniff, X-Frame-Options on the API; full CSP and HSTS at Nginx | `main.py` `SECURITY_HEADERS`; `deploy/nginx/oralcare.conf` | `test_security_headers_and_request_id` |
| CSRF: API uses Bearer header; the two cookie routes (sign-in sets the cookie, refresh uses it) need `X-Requested-With` and an allowlisted Origin | `auth.py` `require_same_site_request` | `test_refresh_requires_csrf_header_and_allowed_origin`, D6 `test_cross_site_login_form_is_rejected` |
| Uploads: PDF/JPEG/PNG, magic bytes, 10 MB, images re-encoded, PDF active content refused, ClamAV (fail closed in production), UUID names outside any web root, download only through the policy as an attachment (FR-09, SR-10, T-05) | `app/services/files.py`; `app/routers/documents.py` | `test_upload_rejects_renamed_html_wrong_type_and_oversized_files`, `test_upload_stores_reencoded_image_and_downloads_only_through_the_policy`, `test_production_refuses_unscanned_uploads` |
| No double booking: overlap and working-hours check after locking the dentist row; dentist must be an active dentist (FR-04, FR-05, FR-06) | `app/routers/appointments.py` `check_slot` | D4 `test_appointment_conflict_is_rejected`, `test_overlapping_appointment_is_rejected`, `test_working_hours_are_enforced`, `test_appointment_must_be_future_and_with_an_active_dentist`, `test_reschedule_and_no_show_are_audited_and_final` |

## 2.5 Secrets

| D5 decision | Code | Test |
|---|---|---|
| `.env` gitignored; production reads `JWT_SECRET_FILE` / `DATABASE_URL_FILE` (Docker secrets); refuses the default or short JWT secret, insecure cookies and unscanned uploads | `app/config.py`; `.gitignore`; `docker-compose.yml` | `test_production_refuses_default_secret` |
| Database roles: `oralcare_app` cannot UPDATE/DELETE `audit_events` or run DDL; read-only backup role | `deploy/postgres/roles.sql` | manual check in the SQL file (PostgreSQL only) |
| TLS 1.2+ and HSTS; database port not exposed | `deploy/nginx/oralcare.conf`; `docker-compose.yml` (127.0.0.1 only) | manual: testssl.sh |
| Nightly age-encrypted backup over SFTP, monthly restore test (SR-06) | `deploy/backup/backup.sh`, `restore-test.md` | monthly restore log |

## 2.6 Logging and errors

| D5 decision | Code | Test |
|---|---|---|
| Audit rows: actor, role, action, target, old/new values, outcome, UTC time, request ID, client IP (SR-04) | `app/services/audit.py`; `app/models.py` `AuditEvent` | `test_clinical_change_records_old_and_new_values`, `test_reschedule_and_no_show_are_audited_and_final` |
| JSON application log on stdout with redaction; path only, no query strings | `app/logging_config.py`; `main.py` `request_context` | `test_log_redaction_removes_secrets` |
| Generic 500 with request ID; stack trace only in the server log (SR-11) | `main.py` `unexpected_error` | `test_unexpected_errors_return_a_generic_message` |
| FR-31 statistics: counts only, administrators only | `admin.py` `appointment_statistics` | `test_statistics_are_admin_only_and_contain_no_patient_data` |

## Known limits

- Login throttling is kept in the API process memory; running several API workers would need a shared store (for example Redis).
- `initialize_schema` creates tables and adds new columns on SQLite; a PostgreSQL deployment should use a migration tool such as Alembic.
- SQLite ignores the row lock used against double booking; PostgreSQL enforces it.

Pentest only an environment you own or are authorized to test, and never with live patient data.
