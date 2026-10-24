# Deliverable 4 evidence map

Use this as the source for sections 5 to 7 of the STRIDE form. Do not claim evidence that is marked partial or pending.

| Requirement | Evidence | Current status |
| --- | --- | --- |
| FR-01 | `backend/app/main.py` admin staff create/deactivate routes | Implemented |
| FR-02 | `POST /api/v1/patients` with receptionist/admin role gate | Implemented |
| FR-03 | `GET /api/v1/patients/{id}/basic` provides basic information; clinical route rejects receptionists | Partial: update workflow still needed |
| FR-04 | `POST /api/v1/appointments` conflict query returns 409 | Implemented |
| FR-05 | Appointment update records actor, old status and new status | Implemented |
| FR-25 | Appointment update accepts `no_show` status | Implemented |
| SR-01 | `backend/app/dependencies.py` role and assigned-dentist checks | Partial: document endpoints still need the same guard |
| SR-02 | Login counts failures and locks an account for 15 minutes after five failed attempts | Implemented |
| SR-03 | Pydantic request schemas constrain the implemented write endpoints | Partial: add validation to every future endpoint |
| SR-04 | `audit_events` stores actor, action, target, old/new values and timestamp | Partial: database permissions/immutability still need deployment configuration |
| SR-07 | Authenticated JWT required by protected endpoint dependencies | Implemented |
| SR-08 | bcrypt password hashing in `backend/app/security.py` | Implemented |
| SR-09 | JWT expiry is 15 minutes; `POST /api/v1/auth/logout` revokes the token and deactivated accounts are denied on every request | Implemented |

## Still list in Requirements not addressed

FR-03 update capability, FR-06 to FR-11, FR-31, SR-05, SR-06, SR-10 to SR-12, NFR-02 and NFR-06 do not yet have sufficient implementation evidence. NFR-01, NFR-03 to NFR-05 are partially supported but should not be marked complete without tests/deployment evidence.

## Evidence IDs you can use

- EV-01: `backend/app/dependencies.py` - server-side role and record authorization.
- EV-02: `backend/app/security.py` - bcrypt hashing and expiring JWT creation.
- EV-03: `backend/app/main.py` - lockout, staff lifecycle, patient registration, appointment conflict and status/audit logic.
- EV-04: `backend/app/models.py` - persistent roles, audit old/new values, appointment data.
- EV-05: `backend/tests/test_security_contract.py` - authentication, role denial, record-scope denial, lockout, logout invalidation and appointment-conflict contracts.
- EV-06: `frontend/src/App.jsx` - distinct role workflows mapped to the use-case diagram.
