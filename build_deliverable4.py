from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from pathlib import Path

ROOT = Path(__file__).parent
OUT = ROOT / "Completed_Deliverable_4_STRIDE_Traceability.docx"

def shade(cell, color):
    tcPr = cell._tc.get_or_add_tcPr(); shd = OxmlElement('w:shd'); shd.set(qn('w:fill'), color); tcPr.append(shd)
def style_table(table):
    table.alignment = WD_TABLE_ALIGNMENT.CENTER; table.style = 'Table Grid'
    for cell in table.rows[0].cells:
        shade(cell, '0D6E67')
        for run in cell.paragraphs[0].runs: run.font.color.rgb = RGBColor(255,255,255); run.font.bold = True
    for row in table.rows:
        for cell in row.cells:
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(2); p.paragraph_format.space_before = Pt(2)
                for run in p.runs: run.font.size = Pt(7)
def table(doc, headers, rows):
    t = doc.add_table(rows=1, cols=len(headers)); style_table(t)
    for cell, value in zip(t.rows[0].cells, headers): cell.text = value
    for row in rows:
        cells = t.add_row().cells
        for cell, value in zip(cells, row): cell.text = str(value)
    return t
def heading(doc, text, level=1): doc.add_heading(text, level=level)

doc = Document()
sec = doc.sections[0]; sec.orientation=WD_ORIENT.LANDSCAPE; sec.page_width,sec.page_height=Inches(11),Inches(8.5); sec.top_margin=Inches(.45); sec.bottom_margin=Inches(.45); sec.left_margin=Inches(.4); sec.right_margin=Inches(.4)
styles = doc.styles; styles['Normal'].font.name='Aptos'; styles['Normal'].font.size=Pt(8)
styles['Title'].font.name='Aptos Display'; styles['Title'].font.size=Pt(20); styles['Title'].font.color.rgb=RGBColor(0,0,0)
doc.add_heading('Deliverable 4 STRIDE Threat Modeling Final Traceability and Design Evidence', 0)
doc.add_paragraph('Secure Dental Clinic Management Platform', style='Subtitle')
doc.add_paragraph('Name: Ayoub Malki\nApplication / project idea: Secure Dental Clinic Management Platform\nStarting point: SR-C from Deliverable 3, with STRIDE changes below.')

heading(doc,'1. Sensitive assets')
table(doc,['Asset ID','Sensitive asset','Category','Why sensitive','Stored / processed / transmitted'],[
['A-01','Staff identities, password hashes and session tokens','Authentication data','Account takeover can expose protected clinic functions.','users table; API login; JWT in authenticated client session.'],
['A-02','Patient personal and clinical records','Personal and health data','Disclosure or alteration affects privacy and patient care.','patients table; protected API record endpoints.'],
['A-03','Appointments and dentist schedules','Operational integrity data','Unauthorised changes can disrupt care and clinic operations.','appointments table; scheduling endpoints.'],
['A-04','Medical documents, X-rays and prescriptions','Sensitive clinical documents','Files may reveal health information or affect treatment decisions.','Planned protected document store and API endpoints.'],
['A-05','Audit events, backup data and review flags','Security and recovery data','They support accountability, detection and recovery after an incident.','audit_events table; planned encrypted backup storage.'],
])
heading(doc,'2. STRIDE categories')
table(doc,['Category','Meaning','Security property','Applied question'],[
['S - Spoofing','Impersonating a legitimate user or component','Authentication','Can a stolen password or token be used as a staff identity?'],
['T - Tampering','Unauthorised modification of data or state','Integrity','Can appointments or clinical records be changed outside the workflow?'],
['R - Repudiation','Denying an action without sufficient proof','Accountability','Can a staff member deny an appointment or record change?'],
['I - Information disclosure','Unauthorised exposure of sensitive information','Confidentiality','Can a role or direct URL reveal a record or document?'],
['D - Denial of service','Preventing legitimate use','Availability','Can repeated attempts or ransomware block clinic work?'],
['E - Elevation of privilege','Obtaining permissions beyond those authorised','Authorization','Can a receptionist or dentist call an endpoint for a higher role?'],
])
heading(doc,'3. STRIDE threat analysis')
table(doc,['Threat','Asset','STRIDE','Scenario','Existing requirement(s)','Coverage before','Action'],[
['T-01','A-01','S','An external attacker uses repeated password guesses or compromised staff credentials.','SR-02, SR-07, SR-08','Partially','Modify SR-02'],
['T-02','A-02','T / E','A crafted request or wrong role reads or changes a patient record outside the permission boundary.','SR-01, FR-03','Partially','Modify SR-01'],
['T-03','A-02','I','A receptionist searches for a patient with no work-related reason.','FR-11, SR-12','Partially','Add SR-12'],
['T-04','A-03','T / R','A staff member changes an appointment and later denies making the change.','FR-05, SR-04','Partially','Modify FR-05 and SR-04'],
['T-05','A-04','I / E','A direct document URL bypasses record-level authorisation.','SR-01, SR-10','Partially','Modify SR-01'],
['T-06','A-05','T / R','An attacker changes or deletes audit evidence to conceal activity.','SR-04','Partially','Modify SR-04'],
['T-07','A-05','D / I','Ransomware or exposed backups makes clinic data unavailable or disclosed.','SR-06','Partially','Modify SR-06'],
])
heading(doc,'4. Requirements changed after STRIDE')
table(doc,['ID','Change','Requirement after STRIDE','Threat(s)','Justification'],[
['FR-05','Modified','The system shall allow receptionists to create, modify, reschedule and cancel appointments, record status, and record the user and time of each change.','T-04','Makes appointment tampering attributable.'],
['SR-01','Modified','The system shall enforce server-side role and record-level authorisation on every protected operation, including direct file retrieval, and deny otherwise.','T-02, T-05','A hidden UI element or changed URL is not access control.'],
['SR-04','Modified','The system shall record protected audit events with user, timestamp, action, affected record and relevant old/new values; logs are restricted and protected from modification/deletion.','T-04, T-06','Supports investigation and accountability.'],
['SR-06','Modified','The system shall create scheduled encrypted backups, restrict backup access and support a documented restoration test.','T-07','Backups need equivalent protection and recovery evidence.'],
['SR-12','Added','The system shall flag for administrator review a user whose patient searches or record views exceed a configurable threshold in a defined period.','T-03','Detects potential bulk collection or snooping without automatically blocking care.'],
])
heading(doc,'5. Final traceability record')
reqs=[
('FR-01','Baseline, STRIDE','A-01 staff accounts','T-01','Admin-only staff lifecycle routes','EV-03, EV-05'),('FR-02','Baseline, STRIDE','A-02 patient data','T-02','Receptionist/admin patient registration route','EV-03'),('FR-03','P2, MS-03','A-02 patient records','T-02, T-03','Basic profile route; clinical record scope gate','EV-01, EV-03, EV-05'),('FR-04','Baseline, AI-07','A-03 appointments','T-04','Conflict query before appointment creation','EV-03, EV-05'),('FR-05','P2, MS-04, STRIDE','A-03 appointments','T-04','Appointment status event with actor and old/new values','EV-03, EV-04'),('FR-06','Baseline','A-03 schedules','-','Dentist schedule UI planned','None'),('FR-07','Baseline','A-02 treatment records','T-02','Clinical record editor planned','None'),('FR-08','Baseline','A-04 prescriptions','T-02','Prescription workflow planned','None'),('FR-09','Baseline','A-04 documents','T-05','Secure document service planned','None'),('FR-10','Baseline','A-02 clinical history','T-02','Assigned-dentist clinical history route planned','None'),('FR-11','P1/P2, STRIDE','A-02 searches','T-03','Permission-aware patient search planned','None'),('FR-25','SR-B','A-03 appointments','T-04','Validated no_show appointment status','EV-03'),('FR-31','SR-B','A-03 statistics','-','Admin statistics view planned','None'),
('SR-01','AI-04, AI-06, STRIDE','A-02/A-04','T-02, T-05','Role and assigned-dentist checks on API','EV-01, EV-05'),('SR-02','P1, MS-01, STRIDE','A-01 login','T-01','Five failures lock account for 15 minutes','EV-03, EV-05'),('SR-03','P1, MS-02','API input','T-02','Pydantic schemas validate implemented writes','EV-03'),('SR-04','AI-08/09, STRIDE','A-05 audit','T-04, T-06','Audit model stores actor/action/target/old-new values','EV-03, EV-04'),('SR-05','SR-B','A-02/A-04','T-02, T-05','TLS and encryption-at-rest deployment planned','None'),('SR-06','AI-13, STRIDE','A-05 backups','T-07','Encrypted backup and restoration procedure planned','None'),('SR-07','AI-01','A-01 identities','T-01','JWT required on protected endpoints','EV-01, EV-02, EV-05'),('SR-08','AI-16','A-01 credentials','T-01','bcrypt password hashes','EV-02'),('SR-09','AI-02/03','A-01 sessions','T-01','15-minute JWT; logout revocation; inactive accounts denied','EV-02, EV-03, EV-05'),('SR-10','AI-05','A-04 uploads','T-05','Upload validation/storage planned','None'),('SR-11','AI-10','Error handling','I','Generic production error policy planned','None'),('SR-12','AI-11, STRIDE','A-02 searches','T-03','Threshold review flag planned','None'),
('NFR-01','Baseline','All sensitive assets','T-02, T-05','Security baseline and API controls','EV-01 to EV-05'),('NFR-02','Baseline','Performance','D','Performance acceptance test planned','None'),('NFR-03','Baseline','Usability','-','Role-specific React portals','EV-06'),('NFR-04','Baseline','Availability / integrity','T-07','Conflict prevention; recovery plan incomplete','EV-03'),('NFR-05','Baseline','Maintainability','-','Separate React, API, model and test modules','EV-01 to EV-06'),('NFR-06','Baseline','Scalability','D','Load/scalability plan pending','None')]
table(doc,['Requirement','Source','Asset / concern','Threat','Design decision','Evidence'],reqs)
heading(doc,'6. Design and verification evidence')
table(doc,['Requirement(s)','Evidence','Type','Artifact / location','What it demonstrates'],[
['SR-01, FR-03, SR-07','EV-01','Code','backend/app/dependencies.py','Server-side JWT, role and assigned-dentist access checks.'],
['SR-08, SR-09','EV-02','Code','backend/app/security.py','bcrypt hashing and signed expiring JWT creation.'],
['FR-01, FR-02, FR-04, FR-05, FR-25, SR-02, SR-03, SR-09','EV-03','Code','backend/app/main.py','Lockout, logout revocation, staff lifecycle, patient and appointment routes, input models and audit events.'],
['FR-05, SR-04','EV-04','Code','backend/app/models.py and services/audit.py','Persistent role, appointment, revoked-token and audit event fields.'],
['SR-01, SR-02, SR-09, FR-04','EV-05','Test','backend/tests/test_security_contract.py','Checks authentication, role denial, record-scope denial, lockout, logout and appointment conflict.'],
['NFR-03, NFR-05','EV-06','Code / UI','frontend/src/App.jsx','Authenticated, role-derived receptionist, dentist and administrator portals.'],
['SR-06, SR-10 to SR-12','EV-07','Design','backend/docs/security-design.md','Planned controls and authorized test scope; not implementation evidence.'],
])
heading(doc,'7. Requirements not addressed')
table(doc,['Requirement','Why not addressed / plan'],[
['FR-03 (update portion)','Basic profile access exists, but an authorised patient-update workflow is not implemented.'],['FR-06 to FR-11','Schedules, clinical records, prescriptions, documents, clinical-history and search workflows are UI/design placeholders or not implemented.'],['FR-31','Appointment-statistics endpoint and tests are not implemented.'],['SR-05','TLS and encryption at rest require deployment configuration and verification.'],['SR-06','Encrypted backup schedule and restoration exercise are designed but not implemented/tested.'],['SR-10','No upload API, file-type/content validation, malware scan or non-executable storage exists yet.'],['SR-11','Central generic-error response policy and tests are not implemented.'],['SR-12','Search/view counting, configurable threshold and admin review flags are not implemented.'],['NFR-02','No performance target or acceptance/load test exists.'],['NFR-06','No scalability plan or load-test evidence exists.'],
])
heading(doc,'8. Trade-off reflection')
table(doc,['Item','Answer'],[
['Trade-off','Account lockout security against staff usability and availability.'],
['User persona pushed for','Receptionists and dentists need rapid access during clinic work; accidental password mistakes should not cause an excessive disruption.'],
['Attacker persona pushed for','Dario can automate repeated login attempts. A weak or absent limit enables credential guessing; a long lockout could also be abused to inconvenience a staff member.'],
['AI review suggested','Limit repeated failed login attempts with a configurable threshold and a temporary delay or lockout, recording repeated failures for review (SR-02).'],
['Decision and why','The API locks an account for 15 minutes after five failed attempts and records the failed events. This materially reduces automated guesses while keeping a deliberate lockout temporary rather than disrupting a full working day.'],
['Supporting evidence','EV-03: backend/app/main.py; EV-05: backend/tests/test_security_contract.py.'],
])
doc.add_paragraph('Evidence locations are relative to this project folder.')
doc.save(OUT)
print(OUT)
