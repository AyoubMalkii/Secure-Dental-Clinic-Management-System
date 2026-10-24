from copy import deepcopy
from pathlib import Path
from docx import Document

ROOT=Path(__file__).parent.parent
SOURCE=ROOT/'Deliverable 4 STRIDE threat modeling, final traceability and design evidence.docx'
OUT=Path(__file__).parent/'Deliverable 4 completed from template.docx'

def add_rows(table, count):
    template=table.rows[-1]._tr
    for _ in range(count): table._tbl.append(deepcopy(template))
def put(row, values):
    for cell,value in zip(row.cells,values): cell.text=str(value)
def set_rows(table, rows):
    while len(table.rows)-1 < len(rows): add_rows(table,1)
    for row,values in zip(table.rows[1:],rows): put(row,values)

d=Document(SOURCE)
put(d.tables[0].rows[1],['Name','Ayoub Malki'])
put(d.tables[0].rows[2],['Application / project idea','Secure Dental Clinic Management Platform'])

set_rows(d.tables[1],[
['A-01','Staff identities, password hashes and session tokens','Authentication data','Account takeover can expose protected clinic functions.','users table; login API; authenticated client session.'],
['A-02','Patient personal and clinical records','Personal and health data','Disclosure or alteration affects privacy and patient care.','patients table; protected API record endpoints.'],
['A-03','Appointments and dentist schedules','Operational integrity data','Unauthorised changes can disrupt care and clinic operations.','appointments table; scheduling endpoints.'],
['A-04','Medical documents, X-rays and prescriptions','Sensitive clinical documents','Files may reveal health information or affect treatment decisions.','Planned protected document store and API endpoints.'],
['A-05','Audit events, backup data and review flags','Security and recovery data','They support accountability, detection and recovery.','audit_events table; planned encrypted backup storage.'],
])

set_rows(d.tables[3],[
['T-01','A-01','Spoofing','External attacker uses repeated password guesses or compromised staff credentials.','SR-02, SR-07, SR-08','Partially','Modify existing'],
['T-02','A-02','Tampering / Elevation of privilege','Crafted request or wrong role reads or changes a record outside the permission boundary.','SR-01, FR-03','Partially','Modify existing'],
['T-03','A-02','Information disclosure','Receptionist searches for a patient with no work-related reason.','FR-11, SR-12','Partially','Add new'],
['T-04','A-03','Tampering / Repudiation','Staff member changes an appointment and later denies making the change.','FR-05, SR-04','Partially','Modify existing'],
['T-05','A-04','Information disclosure / Elevation of privilege','Direct document URL bypasses record-level authorisation.','SR-01, SR-10','Partially','Modify existing'],
['T-06','A-05','Tampering / Repudiation','Attacker changes or deletes audit evidence to conceal activity.','SR-04','Partially','Modify existing'],
['T-07','A-05','Denial of service / Information disclosure','Ransomware or exposed backups makes data unavailable or disclosed.','SR-06','Partially','Modify existing'],
])

set_rows(d.tables[4],[
['FR-05','Modified','Allow receptionists to manage appointments and current status.','Allow receptionists to manage appointments, record status, and record the user and time of every change.','T-04','Makes appointment tampering attributable.'],
['SR-01','Modified','Enforce server-side authorisation on protected operations.','Enforce server-side role and record-level authorisation on every protected operation, including direct file retrieval; deny otherwise.','T-02, T-05','A hidden UI element or changed URL is not access control.'],
['SR-04','Modified','Log authentication, record access and appointment changes.','Record audit events with user, timestamp, action, target and relevant old/new values; restrict and protect logs.','T-04, T-06','Supports investigation and accountability.'],
['SR-06','Modified','Create scheduled backups and support restoration test.','Create scheduled encrypted backups, restrict access, and support a documented restoration test.','T-07','Backups need equivalent protection and recovery evidence.'],
['SR-12','Added','N/A','Flag for administrator review a user whose patient searches or record views exceed a configurable threshold in a defined period.','T-03','Detects potential snooping without automatically blocking care.'],
])

trace=[
['FR-01','Baseline, STRIDE','A-01 staff accounts','T-01','Admin-only staff lifecycle routes','EV-03, EV-05'],['FR-02','Baseline, STRIDE','A-02 patient data','T-02','Receptionist/admin patient registration','EV-03'],['FR-03','P2, MS-03','A-02 patient records','T-02, T-03','Basic-profile route; clinical scope gate','EV-01, EV-03, EV-05'],['FR-04','Baseline, AI-07','A-03 appointments','T-04','Conflict query before creation','EV-03, EV-05'],['FR-05','P2, MS-04, STRIDE','A-03 appointments','T-04','Status event has actor and old/new values','EV-03, EV-04'],['FR-06','Baseline','A-03 schedules','-','Dentist schedule UI planned','None'],['FR-07','Baseline','A-02 treatment records','T-02','Clinical record editor planned','None'],['FR-08','Baseline','A-04 prescriptions','T-02','Prescription workflow planned','None'],['FR-09','Baseline','A-04 documents','T-05','Secure document service planned','None'],['FR-10','Baseline','A-02 clinical history','T-02','Assigned-dentist clinical-history route planned','None'],['FR-11','P1/P2, STRIDE','A-02 searches','T-03','Permission-aware search planned','None'],['FR-25','SR-B','A-03 appointments','T-04','Validated no_show status','EV-03'],['FR-31','SR-B','A-03 statistics','-','Admin statistics route planned','None'],
['SR-01','AI-04/06, STRIDE','A-02/A-04','T-02, T-05','Role and assigned-dentist API checks','EV-01, EV-05'],['SR-02','P1, MS-01, STRIDE','A-01 login','T-01','Five failures lock account for 15 minutes','EV-03, EV-05'],['SR-03','P1, MS-02','API input','T-02','Pydantic validation for implemented writes','EV-03'],['SR-04','AI-08/09, STRIDE','A-05 audit','T-04, T-06','Audit stores actor/action/target/old-new','EV-03, EV-04'],['SR-05','SR-B','A-02/A-04','T-02, T-05','TLS and encryption-at-rest planned','None'],['SR-06','AI-13, STRIDE','A-05 backups','T-07','Encrypted backup/recovery procedure planned','None'],['SR-07','AI-01','A-01 identities','T-01','JWT required for protected endpoints','EV-01, EV-02, EV-05'],['SR-08','AI-16','A-01 credentials','T-01','bcrypt password hashes','EV-02'],['SR-09','AI-02/03','A-01 sessions','T-01','15-minute JWT; logout revocation; deactivated accounts denied','EV-02, EV-03, EV-05'],['SR-10','AI-05','A-04 uploads','T-05','Upload validation/storage planned','None'],['SR-11','AI-10','Error handling','I','Generic production error policy planned','None'],['SR-12','AI-11, STRIDE','A-02 searches','T-03','Threshold review flag planned','None'],
['NFR-01','Baseline','All assets','T-02, T-05','Security baseline and API controls','EV-01 to EV-05'],['NFR-02','Baseline','Performance','D','Performance test planned','None'],['NFR-03','Baseline','Usability','-','Role-specific React portals','EV-06'],['NFR-04','Baseline','Availability/integrity','T-07','Conflict prevention; recovery incomplete','EV-03'],['NFR-05','Baseline','Maintainability','-','Separate React, API, model and test modules','EV-01 to EV-06'],['NFR-06','Baseline','Scalability','D','Load/scalability plan pending','None']]
set_rows(d.tables[5],trace)

set_rows(d.tables[6],[
['SR-01, FR-03, SR-07','EV-01','Code','backend/app/dependencies.py','JWT, role and assigned-dentist server-side checks.'],
['SR-08, SR-09','EV-02','Code','backend/app/security.py','bcrypt hashing and signed expiring JWTs.'],
['FR-01, FR-02, FR-04, FR-05, FR-25, SR-02, SR-03, SR-09','EV-03','Code','backend/app/main.py','Lockout, logout, staff, patient, appointment and audit logic.'],
['FR-05, SR-04','EV-04','Code','backend/app/models.py and services/audit.py','Roles, appointments, token revocation and audit values.'],
['SR-01, SR-02, SR-09, FR-04','EV-05','Test','backend/tests/test_security_contract.py','Authentication, role denial, record scope, lockout, logout and conflict contracts.'],
['NFR-03, NFR-05','EV-06','Code / UI','frontend/src/App.jsx','Authenticated role-derived portals.'],
['SR-06, SR-10 to SR-12','EV-07','Design','backend/docs/security-design.md','Planned controls, not implementation evidence.'],
])

set_rows(d.tables[7],[
['FR-03 update portion','Basic-profile access exists, but authorised patient update workflow is not implemented.'],['FR-06 to FR-11','Schedules, clinical records, prescriptions, documents, clinical history and search are incomplete or placeholders.'],['FR-31','Appointment-statistics endpoint and tests are not implemented.'],['SR-05','TLS and encryption at rest require deployment configuration and verification.'],['SR-06','Encrypted backup schedule and restoration exercise are designed but not implemented/tested.'],['SR-10','No upload API, validation, malware scan or protected storage exists.'],['SR-11','Central generic error policy and tests are not implemented.'],['SR-12','Search/view counting, configurable threshold and review flags are not implemented.'],['NFR-02','No performance target or load test exists.'],['NFR-06','No scalability plan or load-test evidence exists.'],
])

put(d.tables[8].rows[1],['The trade-off (for example security against usability or functionality)','Account lockout security against staff usability and availability.'])
put(d.tables[8].rows[2],['What your user persona pushed for','Receptionists and dentists need rapid access during clinic work; password mistakes should not cause excessive disruption.'])
put(d.tables[8].rows[3],['What your attacker persona pushed for','Dario can automate repeated login attempts. A weak limit enables guessing; a long lockout can also inconvenience staff.'])
put(d.tables[8].rows[4],['What the AI review suggested','Limit repeated failed attempts with a configurable threshold and temporary lockout, recording failures for review (SR-02).'])
put(d.tables[8].rows[5],['The decision you made, and why','Lock an account for 15 minutes after five failed attempts and record the events. This reduces automated guesses while keeping an intentional lockout temporary.'])
put(d.tables[8].rows[6],['Evidence that supports the decision (Evidence ID)','EV-03: backend/app/main.py; EV-05: backend/tests/test_security_contract.py.'])
d.save(OUT)
print(OUT)
