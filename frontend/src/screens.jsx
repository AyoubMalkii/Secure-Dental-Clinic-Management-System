import { useCallback, useEffect, useState } from 'react';
import { createStaff, downloadDocument, get, send, uploadDocument } from './api.js';

// ---------------------------------------------------------------- shared helpers

const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const STATUSES = ['scheduled', 'completed', 'cancelled', 'no_show'];
const CATEGORIES = [['xray', 'X-ray'], ['medical_report', 'Medical report'], ['prescription', 'Prescription'], ['other', 'Other']];

const today = () => new Date().toISOString().slice(0, 10);
const label = value => (value ?? '').toString().replaceAll('_', ' ');
const dateTime = value => value ? new Date(value).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : '';
const timeOnly = value => value ? new Date(value).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '';
// datetime-local inputs are in the user's local time; the API expects an ISO time with a zone.
const toIso = local => local ? new Date(local).toISOString() : '';
const toLocalInput = iso => { const d = new Date(iso); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 16); };
const bytes = size => size > 1048576 ? `${(size / 1048576).toFixed(1)} MB` : `${Math.ceil(size / 1024)} KB`;

function useLoad(loader, deps) {
  const [data, setData] = useState(null); const [error, setError] = useState(''); const [loading, setLoading] = useState(true);
  const reload = useCallback(() => {
    setLoading(true); setError('');
    return loader().then(setData).catch(reason => setError(reason.message)).finally(() => setLoading(false));
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { reload(); }, [reload]);
  return { data, error, loading, reload };
}

function Feedback({ error, message }) {
  if (error) return <p className="form-error" role="alert">{error}</p>;
  if (message) return <p className="form-message" role="status">{message}</p>;
  return null;
}

function Panel({ eyebrow, title, children, actions }) {
  return <section className="panel">
    <header className="panel-head"><div>{eyebrow && <p className="eyebrow">{eyebrow}</p>}<h2>{title}</h2></div>{actions}</header>
    {children}
  </section>;
}

function Badge({ value }) { return <span className={`badge badge-${value}`}>{label(value)}</span>; }

function Empty({ children }) { return <p className="empty">{children}</p>; }

// Runs an API action, shows its result, and reports success to the caller.
function useAction() {
  const [error, setError] = useState(''); const [message, setMessage] = useState(''); const [busy, setBusy] = useState(false);
  async function run(action, success) {
    setBusy(true); setError(''); setMessage('');
    try { const result = await action(); if (success) setMessage(typeof success === 'function' ? success(result) : success); return result; }
    catch (reason) { setError(reason.message); return null; }
    finally { setBusy(false); }
  }
  return { error, message, busy, run, setMessage, setError };
}

// ---------------------------------------------------------------- patient search and selection

function PatientSearch({ user, onSelect, selectedId, title = 'Find a patient' }) {
  const [filters, setFilters] = useState({ name: '', appointment_date: '', appointment_status: '' });
  const [results, setResults] = useState(null); const [error, setError] = useState('');
  async function search(event) {
    event?.preventDefault(); setError('');
    try { setResults(await get('/patients/search', filters)); } catch (reason) { setError(reason.message); }
  }
  useEffect(() => { search(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const set = key => event => setFilters({ ...filters, [key]: event.target.value });
  return <Panel eyebrow={user.role === 'dentist' ? 'YOUR PATIENTS ONLY' : 'ALL PATIENTS'} title={title}>
    <form className="grid-form four" onSubmit={search}>
      <label>Name<input value={filters.name} onChange={set('name')} minLength="2" maxLength="100" placeholder="At least 2 letters" /></label>
      <label>Appointment date<input type="date" value={filters.appointment_date} onChange={set('appointment_date')} /></label>
      <label>Status<select value={filters.appointment_status} onChange={set('appointment_status')}><option value="">Any</option>{STATUSES.map(s => <option key={s} value={s}>{label(s)}</option>)}</select></label>
      <button className="sign-in">Search</button>
    </form>
    <Feedback error={error} />
    {results && (results.length === 0 ? <Empty>No patients match.</Empty> :
      <div className="table-wrap"><table><thead><tr><th>Patient</th><th>Date of birth</th><th>Phone</th><th>Next appointment</th><th></th></tr></thead>
        <tbody>{results.map(p => {
          const next = p.appointments.find(a => a.status === 'scheduled' && new Date(a.starts_at) > new Date());
          return <tr key={p.id} className={p.id === selectedId ? 'selected-row' : ''}>
            <td><b>{p.full_name}</b></td><td>{p.date_of_birth ?? '—'}</td><td>{p.phone ?? '—'}</td>
            <td>{next ? dateTime(next.starts_at) : '—'}</td>
            <td><button className="link-button" onClick={() => onSelect(p)}>Open</button></td>
          </tr>;
        })}</tbody></table></div>)}
    <p className="muted small">Searches are recorded. Unusually high numbers of record views are flagged for administrator review.</p>
  </Panel>;
}

function RegisterPatient({ onCreated, dentists }) {
  const empty = { full_name: '', date_of_birth: '', phone: '', email: '', assigned_dentist_id: '' };
  const [form, setForm] = useState(empty); const action = useAction();
  const set = key => event => setForm({ ...form, [key]: event.target.value });
  async function submit(event) {
    event.preventDefault();
    const body = Object.fromEntries(Object.entries(form).filter(([, v]) => v !== ''));
    if (body.assigned_dentist_id) body.assigned_dentist_id = Number(body.assigned_dentist_id);
    const created = await action.run(() => send('POST', '/patients', body), p => `${p.full_name} was registered.`);
    if (created) { setForm(empty); onCreated(created); }
  }
  return <Panel eyebrow="FR-02" title="Register a new patient">
    <form className="grid-form" onSubmit={submit}>
      <label>Full name<input value={form.full_name} onChange={set('full_name')} minLength="2" maxLength="180" required /></label>
      <label>Date of birth<input type="date" value={form.date_of_birth} onChange={set('date_of_birth')} max={today()} /></label>
      <label>Phone<input type="tel" value={form.phone} onChange={set('phone')} maxLength="20" /></label>
      <label>Email<input type="email" value={form.email} onChange={set('email')} /></label>
      <label>Assigned dentist<select value={form.assigned_dentist_id} onChange={set('assigned_dentist_id')}><option value="">Not assigned yet</option>{dentists.map(d => <option key={d.id} value={d.id}>{d.email}</option>)}</select></label>
      <div className="form-actions"><button className="sign-in" disabled={action.busy}>Register patient</button></div>
    </form>
    <Feedback error={action.error} message={action.message} />
  </Panel>;
}

function BasicProfile({ patient, onSaved }) {
  const [form, setForm] = useState(null); const action = useAction();
  useEffect(() => { setForm({ full_name: patient.full_name, date_of_birth: patient.date_of_birth ?? '', phone: patient.phone ?? '', email: patient.email ?? '' }); action.setMessage(''); action.setError(''); }, [patient.id]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!form) return null;
  const set = key => event => setForm({ ...form, [key]: event.target.value });
  async function submit(event) {
    event.preventDefault();
    const body = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v === '' ? null : v]));
    const saved = await action.run(() => send('PATCH', `/patients/${patient.id}/basic`, body), 'Profile saved. The change was recorded in the audit log.');
    if (saved) onSaved(saved);
  }
  return <Panel eyebrow="BASIC PROFILE" title={patient.full_name}>
    <form className="grid-form" onSubmit={submit}>
      <label>Full name<input value={form.full_name} onChange={set('full_name')} minLength="2" maxLength="180" required /></label>
      <label>Date of birth<input type="date" value={form.date_of_birth} onChange={set('date_of_birth')} max={today()} /></label>
      <label>Phone<input value={form.phone} onChange={set('phone')} /></label>
      <label>Email<input type="email" value={form.email} onChange={set('email')} /></label>
      <div className="form-actions"><button className="sign-in" disabled={action.busy}>Save profile</button></div>
    </form>
    <Feedback error={action.error} message={action.message} />
  </Panel>;
}

// ---------------------------------------------------------------- front desk: patients, appointments, documents

export function PatientsScreen({ user }) {
  const [selected, setSelected] = useState(null); const [refresh, setRefresh] = useState(0);
  const dentists = useLoad(() => get('/dentists'), []);
  return <div className="stack">
    {user.role !== 'dentist' && <RegisterPatient dentists={dentists.data ?? []} onCreated={patient => { setSelected(patient); setRefresh(refresh + 1); }} />}
    <PatientSearch key={refresh} user={user} selectedId={selected?.id} onSelect={setSelected} />
    {selected && <BasicProfile patient={selected} onSaved={setSelected} />}
    {selected && user.role === 'dentist' && <ClinicalWorkspace patient={selected} />}
    {selected && user.role !== 'dentist' && <p className="muted small">Medical history, treatment records and documents are visible only to the patient’s dentist.</p>}
  </div>;
}

function AppointmentForm({ dentists, onCreated }) {
  const [patient, setPatient] = useState(null); const [picking, setPicking] = useState(false);
  const [form, setForm] = useState({ dentist_id: '', starts_at: '', duration_minutes: 30 }); const action = useAction();
  const set = key => event => setForm({ ...form, [key]: event.target.value });
  async function submit(event) {
    event.preventDefault();
    if (!patient) { action.setError('Choose a patient first.'); return; }
    const body = { patient_id: patient.id, dentist_id: Number(form.dentist_id), starts_at: toIso(form.starts_at), duration_minutes: Number(form.duration_minutes) };
    const created = await action.run(() => send('POST', '/appointments', body), 'Appointment booked. Availability and conflicts were checked by the server.');
    if (created) { setForm({ ...form, starts_at: '' }); onCreated(); }
  }
  return <Panel eyebrow="FR-04" title="Book an appointment">
    <div className="picked">{patient ? <><span>Patient</span><b>{patient.full_name}</b></> : <span>No patient selected</span>}<button type="button" className="link-button" onClick={() => setPicking(!picking)}>{picking ? 'Close search' : patient ? 'Change' : 'Choose patient'}</button></div>
    {picking && <PatientSearch user={{ role: 'receptionist' }} title="Choose the patient" selectedId={patient?.id} onSelect={p => { setPatient(p); setPicking(false); }} />}
    <form className="grid-form four" onSubmit={submit}>
      <label>Dentist<select value={form.dentist_id} onChange={set('dentist_id')} required><option value="">Choose…</option>{dentists.map(d => <option key={d.id} value={d.id}>{d.email}</option>)}</select></label>
      <label>Date and time<input type="datetime-local" value={form.starts_at} onChange={set('starts_at')} required /></label>
      <label>Duration (minutes)<input type="number" min="15" max="240" step="5" value={form.duration_minutes} onChange={set('duration_minutes')} required /></label>
      <button className="sign-in" disabled={action.busy}>Book</button>
    </form>
    <Feedback error={action.error} message={action.message} />
  </Panel>;
}

function AppointmentRowActions({ appointment, onChanged }) {
  const [moving, setMoving] = useState(false); const [when, setWhen] = useState(toLocalInput(appointment.starts_at)); const action = useAction();
  const change = (body, text) => action.run(() => send('PATCH', `/appointments/${appointment.id}`, body), text).then(result => { if (result) { setMoving(false); onChanged(); } });
  if (appointment.status !== 'scheduled') return <span className="muted small">Final</span>;
  return <div className="row-actions">
    {moving
      ? <><input type="datetime-local" value={when} onChange={e => setWhen(e.target.value)} /><button className="mini" onClick={() => change({ starts_at: toIso(when) }, 'Rescheduled.')}>Save</button><button className="mini ghost" onClick={() => setMoving(false)}>Cancel</button></>
      : <><button className="mini ghost" onClick={() => setMoving(true)}>Reschedule</button>
          <button className="mini ghost" onClick={() => change({ status: 'completed' }, 'Marked completed.')}>Completed</button>
          <button className="mini ghost" onClick={() => change({ status: 'no_show' }, 'No-show recorded.')}>No-show</button>
          <button className="mini danger" onClick={() => window.confirm('Cancel this appointment?') && change({ status: 'cancelled' }, 'Cancelled.')}>Cancel</button></>}
    {action.error && <span className="inline-error">{action.error}</span>}
  </div>;
}

export function AppointmentsScreen({ user }) {
  const frontDesk = user.role !== 'dentist';
  const [day, setDay] = useState(today()); const [dentistId, setDentistId] = useState('');
  const dentists = useLoad(() => get('/dentists'), []);
  const appointments = useLoad(() => get('/appointments', { day, dentist_id: dentistId }), [day, dentistId]);
  const dentistNames = Object.fromEntries((dentists.data ?? []).map(d => [d.id, d.email]));
  return <div className="stack">
    {frontDesk && <AppointmentForm dentists={dentists.data ?? []} onCreated={appointments.reload} />}
    <Panel eyebrow={frontDesk ? 'FR-05 · FR-25' : 'FR-06 · YOUR SCHEDULE'} title="Appointments"
      actions={<div className="toolbar">
        <label>Day<input type="date" value={day} onChange={e => setDay(e.target.value)} /></label>
        {frontDesk && <label>Dentist<select value={dentistId} onChange={e => setDentistId(e.target.value)}><option value="">All</option>{(dentists.data ?? []).map(d => <option key={d.id} value={d.id}>{d.email}</option>)}</select></label>}
      </div>}>
      <Feedback error={appointments.error} />
      {appointments.data && (appointments.data.length === 0 ? <Empty>No appointments on this day.</Empty> :
        <div className="table-wrap"><table><thead><tr><th>Time</th><th>Patient</th>{frontDesk && <th>Dentist</th>}<th>Length</th><th>Status</th>{frontDesk && <th>Change</th>}</tr></thead>
          <tbody>{appointments.data.map(a => <tr key={a.id}>
            <td><b>{timeOnly(a.starts_at)}</b></td><td>{a.patient_name ?? `Patient #${a.patient_id}`}</td>
            {frontDesk && <td>{dentistNames[a.dentist_id] ?? `#${a.dentist_id}`}</td>}
            <td>{a.duration_minutes} min</td><td><Badge value={a.status} /></td>
            {frontDesk && <td><AppointmentRowActions appointment={a} onChanged={appointments.reload} /></td>}
          </tr>)}</tbody></table></div>)}
      <p className="muted small">Every change records who made it, when, and the old and new values.</p>
    </Panel>
  </div>;
}

function UploadForm({ patient, onUploaded }) {
  const [file, setFile] = useState(null); const [category, setCategory] = useState('xray'); const [key, setKey] = useState(0); const action = useAction();
  async function submit(event) {
    event.preventDefault();
    const uploaded = await action.run(() => uploadDocument(patient.id, file, category), d => `${d.original_name} uploaded${d.scan_status === 'clean' ? ' and scanned clean' : ''}.`);
    if (uploaded) { setFile(null); setKey(key + 1); onUploaded?.(); }
  }
  return <form className="grid-form four" onSubmit={submit}>
    <label>Type<select value={category} onChange={e => setCategory(e.target.value)}>{CATEGORIES.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></label>
    <label className="wide">File (PDF, JPEG or PNG, up to 10 MB)<input key={key} type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png" onChange={e => setFile(e.target.files[0] ?? null)} required /></label>
    <button className="sign-in" disabled={action.busy || !file}>{action.busy ? 'Uploading…' : 'Upload'}</button>
    <div className="full"><Feedback error={action.error} message={action.message} /></div>
  </form>;
}

export function DocumentsScreen({ user }) {
  const [patient, setPatient] = useState(null);
  return <div className="stack">
    <PatientSearch user={user} title="Choose the patient the document belongs to" selectedId={patient?.id} onSelect={setPatient} />
    {patient && <Panel eyebrow="FR-09 · DOCUMENT INTAKE" title={`Upload for ${patient.full_name}`}>
      <UploadForm patient={patient} />
      <p className="muted small">Files are checked for type and size, images are re-encoded and every file is scanned before it is stored. Once uploaded, only the patient’s dentist can open it.</p>
    </Panel>}
  </div>;
}

// ---------------------------------------------------------------- dentist: clinical work

function ClinicalSummary({ patient }) {
  const record = useLoad(() => get(`/patients/${patient.id}/clinical`), [patient.id]);
  const [form, setForm] = useState(null); const action = useAction();
  useEffect(() => { if (record.data) setForm({ medical_summary: record.data.medical_summary ?? '', allergies: record.data.allergies ?? '', conditions: record.data.conditions ?? '' }); }, [record.data]);
  if (record.error) return <Feedback error={record.error} />;
  if (!form) return null;
  const set = key => event => setForm({ ...form, [key]: event.target.value });
  return <form className="grid-form three" onSubmit={e => { e.preventDefault(); action.run(() => send('PATCH', `/patients/${patient.id}/clinical`, form), 'Medical history saved.'); }}>
    <label>Medical history<textarea rows="4" maxLength="5000" value={form.medical_summary} onChange={set('medical_summary')} /></label>
    <label>Allergies<textarea rows="4" maxLength="5000" value={form.allergies} onChange={set('allergies')} /></label>
    <label>Existing conditions<textarea rows="4" maxLength="5000" value={form.conditions} onChange={set('conditions')} /></label>
    <div className="form-actions full"><button className="sign-in" disabled={action.busy}>Save medical history</button><Feedback error={action.error} message={action.message} /></div>
  </form>;
}

function TreatmentRecords({ patient, records }) {
  const empty = { visit_date: today(), examination: '', diagnosis: '', treatment: '', notes: '' };
  const [form, setForm] = useState(empty); const [editing, setEditing] = useState(null); const action = useAction();
  const set = key => event => setForm({ ...form, [key]: event.target.value });
  async function submit(event) {
    event.preventDefault();
    const result = editing
      ? await action.run(() => send('PATCH', `/treatment-records/${editing}`, { examination: form.examination, diagnosis: form.diagnosis, treatment: form.treatment, notes: form.notes }), 'Treatment record updated.')
      : await action.run(() => send('POST', `/patients/${patient.id}/treatment-records`, form), 'Treatment record added.');
    if (result) { setForm(empty); setEditing(null); records.reload(); }
  }
  function edit(record) { setEditing(record.id); setForm({ visit_date: record.visit_date, examination: record.examination ?? '', diagnosis: record.diagnosis ?? '', treatment: record.treatment ?? '', notes: record.notes ?? '' }); }
  return <>
    <form className="grid-form" onSubmit={submit}>
      <label>Visit date<input type="date" value={form.visit_date} onChange={set('visit_date')} max={today()} disabled={!!editing} required /></label>
      <label>Diagnosis<input value={form.diagnosis} onChange={set('diagnosis')} maxLength="5000" /></label>
      <label>Examination<textarea rows="3" value={form.examination} onChange={set('examination')} maxLength="5000" /></label>
      <label>Treatment<textarea rows="3" value={form.treatment} onChange={set('treatment')} maxLength="5000" /></label>
      <label className="full">Consultation notes<textarea rows="2" value={form.notes} onChange={set('notes')} maxLength="5000" /></label>
      <div className="form-actions full"><button className="sign-in" disabled={action.busy}>{editing ? 'Save changes' : 'Add treatment record'}</button>{editing && <button type="button" className="mini ghost" onClick={() => { setEditing(null); setForm(empty); }}>Stop editing</button>}<Feedback error={action.error} message={action.message} /></div>
    </form>
    {records.data && (records.data.length === 0 ? <Empty>No treatment records yet.</Empty> :
      <div className="timeline">{records.data.map(r => <article key={r.id}>
        <header><b>{r.visit_date}</b><span>{r.diagnosis || 'No diagnosis recorded'}</span><button className="link-button" onClick={() => edit(r)}>Edit</button></header>
        {r.examination && <p><i>Examination.</i> {r.examination}</p>}
        {r.treatment && <p><i>Treatment.</i> {r.treatment}</p>}
        {r.notes && <p><i>Notes.</i> {r.notes}</p>}
      </article>)}</div>)}
  </>;
}

function Prescriptions({ patient, records }) {
  const prescriptions = useLoad(() => get(`/patients/${patient.id}/prescriptions`), [patient.id]);
  const [form, setForm] = useState({ treatment_record_id: '', medication: '', dosage: '', instructions: '' }); const action = useAction();
  const set = key => event => setForm({ ...form, [key]: event.target.value });
  async function submit(event) {
    event.preventDefault();
    const body = { ...form, treatment_record_id: Number(form.treatment_record_id) }; if (!body.instructions) delete body.instructions;
    if (await action.run(() => send('POST', `/patients/${patient.id}/prescriptions`, body), 'Prescription issued.')) { setForm({ ...form, medication: '', dosage: '', instructions: '' }); prescriptions.reload(); }
  }
  const cancel = id => window.confirm('Cancel this prescription?') && action.run(() => send('PATCH', `/prescriptions/${id}`, { status: 'cancelled' }), 'Prescription cancelled.').then(r => r && prescriptions.reload());
  const visits = records.data ?? [];
  return <>
    {visits.length === 0 ? <Empty>Add a treatment record first: every prescription belongs to a visit.</Empty> :
      <form className="grid-form four" onSubmit={submit}>
        <label>Visit<select value={form.treatment_record_id} onChange={set('treatment_record_id')} required><option value="">Choose…</option>{visits.map(r => <option key={r.id} value={r.id}>{r.visit_date} · {r.diagnosis || 'visit'}</option>)}</select></label>
        <label>Medication<input value={form.medication} onChange={set('medication')} minLength="2" maxLength="200" required /></label>
        <label>Dosage<input value={form.dosage} onChange={set('dosage')} maxLength="200" required /></label>
        <button className="sign-in" disabled={action.busy}>Issue</button>
        <label className="full">Instructions<input value={form.instructions} onChange={set('instructions')} maxLength="2000" /></label>
      </form>}
    <Feedback error={action.error || prescriptions.error} message={action.message} />
    {prescriptions.data && prescriptions.data.length > 0 &&
      <div className="table-wrap"><table><thead><tr><th>Issued</th><th>Medication</th><th>Dosage</th><th>Instructions</th><th>Status</th><th></th></tr></thead>
        <tbody>{prescriptions.data.map(p => <tr key={p.id}><td>{dateTime(p.issued_at)}</td><td><b>{p.medication}</b></td><td>{p.dosage}</td><td>{p.instructions ?? '—'}</td><td><Badge value={p.status} /></td>
          <td>{p.status === 'active' && <button className="mini danger" onClick={() => cancel(p.id)}>Cancel</button>}</td></tr>)}</tbody></table></div>}
  </>;
}

function PatientDocuments({ patient }) {
  const documents = useLoad(() => get(`/patients/${patient.id}/documents`), [patient.id]); const action = useAction();
  return <>
    <UploadForm patient={patient} onUploaded={documents.reload} />
    <Feedback error={documents.error || action.error} />
    {documents.data && (documents.data.length === 0 ? <Empty>No documents for this patient.</Empty> :
      <div className="table-wrap"><table><thead><tr><th>Uploaded</th><th>Type</th><th>Name</th><th>Size</th><th>Scan</th><th></th></tr></thead>
        <tbody>{documents.data.map(d => <tr key={d.id}><td>{dateTime(d.uploaded_at)}</td><td>{label(d.category)}</td><td>{d.original_name}</td><td>{bytes(d.size_bytes)}</td><td><Badge value={d.scan_status} /></td>
          <td><button className="mini ghost" onClick={() => action.run(() => downloadDocument(d.id))}>Download</button></td></tr>)}</tbody></table></div>)}
  </>;
}

function ClinicalWorkspace({ patient, initialTab = 'history' }) {
  const [tab, setTab] = useState(initialTab);
  const records = useLoad(() => get(`/patients/${patient.id}/treatment-records`), [patient.id]);
  const tabs = [['history', 'Medical history'], ['records', 'Treatment records'], ['prescriptions', 'Prescriptions'], ['documents', 'Documents & X-rays']];
  return <Panel eyebrow="CLINICAL RECORD · ASSIGNED DENTIST ONLY" title={patient.full_name}>
    <div className="tabs" role="tablist">{tabs.map(([key, text]) => <button key={key} role="tab" aria-selected={tab === key} className={tab === key ? 'active' : ''} onClick={() => setTab(key)}>{text}</button>)}</div>
    {tab === 'history' && <ClinicalSummary patient={patient} />}
    {tab === 'records' && <TreatmentRecords patient={patient} records={records} />}
    {tab === 'prescriptions' && <Prescriptions patient={patient} records={records} />}
    {tab === 'documents' && <PatientDocuments patient={patient} />}
  </Panel>;
}

export function ClinicalScreen({ user, initialTab }) {
  const [patient, setPatient] = useState(null);
  return <div className="stack">
    <PatientSearch user={user} selectedId={patient?.id} onSelect={setPatient} title="Choose one of your patients" />
    {patient ? <ClinicalWorkspace key={`${patient.id}-${initialTab}`} patient={patient} initialTab={initialTab} /> : <Empty>Choose a patient to open their clinical record.</Empty>}
  </div>;
}

export function ScheduleScreen({ user }) {
  const availability = useLoad(() => get(`/dentists/${user.id}/availability`), [user.id]);
  const [slots, setSlots] = useState([]); const action = useAction();
  useEffect(() => { if (availability.data) setSlots(availability.data.map(s => ({ ...s, start_time: s.start_time.slice(0, 5), end_time: s.end_time.slice(0, 5) }))); }, [availability.data]);
  const update = (index, key) => event => setSlots(slots.map((slot, i) => i === index ? { ...slot, [key]: key === 'weekday' ? Number(event.target.value) : event.target.value } : slot));
  async function save() {
    const saved = await action.run(() => send('PUT', `/dentists/${user.id}/availability`, { slots }), 'Working hours saved. New appointments must fit inside them.');
    if (saved) availability.reload();
  }
  return <Panel eyebrow="FR-06" title="Working hours" actions={<button className="mini ghost" onClick={() => setSlots([...slots, { weekday: 0, start_time: '09:00', end_time: '17:00' }])}>Add time slot</button>}>
    {slots.length === 0 ? <Empty>No working hours set: appointments can be booked at any time until you add some.</Empty> :
      <div className="table-wrap"><table><thead><tr><th>Day</th><th>From</th><th>To</th><th></th></tr></thead><tbody>{slots.map((slot, i) => <tr key={i}>
        <td><select value={slot.weekday} onChange={update(i, 'weekday')}>{WEEKDAYS.map((d, n) => <option key={d} value={n}>{d}</option>)}</select></td>
        <td><input type="time" value={slot.start_time} onChange={update(i, 'start_time')} /></td>
        <td><input type="time" value={slot.end_time} onChange={update(i, 'end_time')} /></td>
        <td><button className="mini danger" onClick={() => setSlots(slots.filter((_, n) => n !== i))}>Remove</button></td>
      </tr>)}</tbody></table></div>}
    <div className="form-actions"><button className="sign-in" onClick={save} disabled={action.busy}>Save working hours</button></div>
    <Feedback error={action.error || availability.error} message={action.message} />
    <p className="muted small">Times are in UTC, the same as the server’s availability check.</p>
  </Panel>;
}

// ---------------------------------------------------------------- administrator

function StaffRow({ account, onChanged, onTemporaryPassword }) {
  const action = useAction();
  const act = (method, path, body, text) => action.run(() => send(method, path, body), text).then(result => { if (result) onChanged(); return result; });
  async function reset() {
    if (!window.confirm(`Reset the password of ${account.email}? All of their sessions will end.`)) return;
    const result = await act('POST', `/admin/staff/${account.id}/reset-password`, undefined, null);
    if (result) onTemporaryPassword({ email: account.email, password: result.temporary_password, hours: result.expires_in_hours });
  }
  if (account.role === 'admin') return <tr><td>{account.email}</td><td><Badge value="admin" /></td><td><Badge value="active" /></td><td>{account.mfa_enabled ? 'Enabled' : 'Not enrolled'}</td><td className="muted small">Managed on the server</td></tr>;
  return <tr>
    <td>{account.email}</td>
    <td><select value={account.role} disabled={!account.is_active || action.busy} onChange={e => window.confirm(`Change ${account.email} to ${e.target.value}? Their sessions will end.`) && act('PATCH', `/admin/staff/${account.id}`, { role: e.target.value })}><option value="receptionist">receptionist</option><option value="dentist">dentist</option></select></td>
    <td>{account.is_active ? <Badge value={account.locked ? 'locked' : 'active'} /> : <Badge value="inactive" />}</td>
    <td>—</td>
    <td><div className="row-actions">
      {account.is_active && account.locked && <button className="mini ghost" onClick={() => act('POST', `/admin/staff/${account.id}/unlock`, undefined)}>Unlock</button>}
      {account.is_active && <button className="mini ghost" onClick={reset}>Reset password</button>}
      {account.is_active && <button className="mini danger" onClick={() => window.confirm(`Deactivate ${account.email}? They are signed out at once.`) && act('PATCH', `/admin/staff/${account.id}/deactivate`, undefined)}>Deactivate</button>}
      {action.error && <span className="inline-error">{action.error}</span>}
    </div></td>
  </tr>;
}

export function StaffScreen() {
  const staff = useLoad(() => get('/admin/staff'), []);
  const [form, setForm] = useState({ email: '', password: '', role: 'receptionist' }); const [temporary, setTemporary] = useState(null); const action = useAction();
  const set = key => event => setForm({ ...form, [key]: event.target.value });
  async function submit(event) {
    event.preventDefault();
    const account = await action.run(() => createStaff(form), a => `${a.email} was created as ${a.role}. They must choose their own password at first sign-in.`);
    if (account) { setForm({ ...form, email: '', password: '' }); staff.reload(); }
  }
  return <div className="stack">
    <Panel eyebrow="FR-01" title="Create a staff account">
      <form className="grid-form four" onSubmit={submit}>
        <label>Email<input type="email" value={form.email} onChange={set('email')} required /></label>
        <label>Initial password<input type="password" value={form.password} onChange={set('password')} minLength="14" maxLength="64" autoComplete="new-password" required /></label>
        <label>Role<select value={form.role} onChange={set('role')}><option value="receptionist">Receptionist</option><option value="dentist">Dentist</option></select></label>
        <button className="sign-in" disabled={action.busy}>Create account</button>
      </form>
      <Feedback error={action.error} message={action.message} />
    </Panel>
    {temporary && <div className="secret-box" role="alert">
      <div><b>Temporary password for {temporary.email}</b><p>Give it to the staff member in person. It is shown only once, works for {temporary.hours} hours and must be changed at first sign-in.</p></div>
      <code>{temporary.password}</code><button className="mini ghost" onClick={() => setTemporary(null)}>I have handed it over</button>
    </div>}
    <Panel eyebrow="STAFF" title="Accounts">
      <Feedback error={staff.error} />
      {staff.data && <div className="table-wrap"><table><thead><tr><th>Email</th><th>Role</th><th>Status</th><th>MFA</th><th>Actions</th></tr></thead>
        <tbody>{staff.data.map(account => <StaffRow key={account.id} account={account} onChanged={staff.reload} onTemporaryPassword={setTemporary} />)}</tbody></table></div>}
    </Panel>
  </div>;
}

export function SearchScreen({ user }) {
  const [selected, setSelected] = useState(null);
  return <div className="stack">
    <PatientSearch user={user} selectedId={selected?.id} onSelect={setSelected} title="Search patients and appointments" />
    {selected && <BasicProfile patient={selected} onSaved={setSelected} />}
  </div>;
}

export function SecurityReviewScreen() {
  const flags = useLoad(() => get('/admin/review-flags'), []);
  const events = useLoad(() => get('/admin/audit-events', { limit: 100 }), []);
  const staff = useLoad(() => get('/admin/staff'), []);
  const [filter, setFilter] = useState(''); const action = useAction();
  const emails = Object.fromEntries((staff.data ?? []).map(s => [s.id, s.email]));
  const shown = (events.data ?? []).filter(e => !filter || e.outcome === filter);
  const close = id => action.run(() => send('PATCH', `/admin/review-flags/${id}`, { status: 'reviewed' }), 'Flag marked as reviewed.').then(r => r && flags.reload());
  return <div className="stack">
    <Panel eyebrow="SR-12" title="Review flags">
      <Feedback error={flags.error || action.error} message={action.message} />
      {flags.data && (flags.data.length === 0 ? <Empty>No account has exceeded the hourly record-view threshold.</Empty> :
        <div className="table-wrap"><table><thead><tr><th>Raised</th><th>Staff member</th><th>Views / searches in one hour</th><th>Status</th><th></th></tr></thead>
          <tbody>{flags.data.map(f => <tr key={f.id}><td>{dateTime(f.created_at)}</td><td>{emails[f.user_id] ?? `#${f.user_id}`}</td><td>{f.event_count}</td><td><Badge value={f.status} /></td>
            <td>{f.status === 'open' && <button className="mini ghost" onClick={() => close(f.id)}>Mark reviewed</button>}</td></tr>)}</tbody></table></div>)}
    </Panel>
    <Panel eyebrow="SR-04 · READ ONLY" title="Audit log" actions={<div className="toolbar"><label>Outcome<select value={filter} onChange={e => setFilter(e.target.value)}><option value="">All</option><option value="success">Success</option><option value="failure">Failure</option><option value="denied">Denied</option></select></label><button className="mini ghost" onClick={events.reload}>Refresh</button></div>}>
      <Feedback error={events.error} />
      <div className="table-wrap"><table className="dense"><thead><tr><th>Time</th><th>Who</th><th>Action</th><th>Target</th><th>Change</th><th>Outcome</th></tr></thead>
        <tbody>{shown.map(e => <tr key={e.id}><td>{dateTime(e.occurred_at)}</td><td>{e.actor_id ? emails[e.actor_id] ?? `#${e.actor_id}` : 'system / anonymous'}<br /><span className="muted small">{e.actor_role ?? ''} {e.client_ip ?? ''}</span></td>
          <td>{label(e.action)}</td><td>{e.target_type} {e.target_id}</td><td className="change">{e.old_value && <span>from {e.old_value}</span>}{e.new_value && <span>to {e.new_value}</span>}</td><td><Badge value={e.outcome} /></td></tr>)}</tbody></table></div>
      <p className="muted small">Audit events cannot be edited or deleted from the application.</p>
    </Panel>
  </div>;
}

export function StatisticsScreen() {
  const start = new Date(); start.setDate(1);
  const [range, setRange] = useState({ start: start.toISOString().slice(0, 10), end: today() });
  const stats = useLoad(() => get('/admin/statistics/appointments', range), [range.start, range.end]);
  const staff = useLoad(() => get('/admin/staff'), []);
  const emails = Object.fromEntries((staff.data ?? []).map(s => [s.id, s.email]));
  const byDentist = {};
  for (const row of stats.data?.by_dentist ?? []) byDentist[row.dentist_id] = { ...(byDentist[row.dentist_id] ?? {}), [row.status]: row.count };
  return <Panel eyebrow="FR-31" title="Appointment statistics" actions={<div className="toolbar">
    <label>From<input type="date" value={range.start} onChange={e => setRange({ ...range, start: e.target.value })} /></label>
    <label>To<input type="date" value={range.end} onChange={e => setRange({ ...range, end: e.target.value })} /></label></div>}>
    <Feedback error={stats.error} />
    {stats.data && <>
      <section className="metric-strip">{STATUSES.map(s => <article key={s}><span>{label(s)}</span><strong>{stats.data.by_status[s] ?? 0}</strong></article>)}</section>
      <div className="table-wrap"><table><thead><tr><th>Dentist</th>{STATUSES.map(s => <th key={s}>{label(s)}</th>)}</tr></thead>
        <tbody>{Object.entries(byDentist).map(([id, counts]) => <tr key={id}><td>{emails[id] ?? `#${id}`}</td>{STATUSES.map(s => <td key={s}>{counts[s] ?? 0}</td>)}</tr>)}</tbody></table></div>
      <p className="muted small">Counts only: no patient names or clinical data are included.</p>
    </>}
  </Panel>;
}

// ---------------------------------------------------------------- overview (real data)

export function Overview({ user }) {
  const isAdmin = user.role === 'admin';
  const appointments = useLoad(() => get('/appointments', { day: today() }), []);
  const flags = useLoad(() => isAdmin ? get('/admin/review-flags') : Promise.resolve([]), []);
  const staff = useLoad(() => isAdmin ? get('/admin/staff') : Promise.resolve([]), []);
  const list = appointments.data ?? [];
  const upcoming = list.filter(a => a.status === 'scheduled');
  const metrics = isAdmin
    ? [['Active staff', (staff.data ?? []).filter(s => s.is_active).length], ['Open review flags', (flags.data ?? []).filter(f => f.status === 'open').length], ['Appointments today', list.length]]
    : [['Appointments today', list.length], ['Still to come', upcoming.filter(a => new Date(a.starts_at) > new Date()).length], ['Completed', list.filter(a => a.status === 'completed').length]];
  return <>
    <section className="metric-strip">{metrics.map(([name, value]) => <article key={name}><span>{name}</span><strong>{value}</strong></article>)}</section>
    <section className="workspace realistic">
      <article><p className="eyebrow">TODAY</p><h2>{user.role === 'dentist' ? 'Your schedule' : 'Clinic schedule'}</h2>
        <Feedback error={appointments.error} />
        {list.length === 0 ? <Empty>No appointments today.</Empty> : list.map(a => <div className="appointment-row" key={a.id}>
          <time>{timeOnly(a.starts_at)}</time><div><b>{a.patient_name ?? `Patient #${a.patient_id}`}</b><span>{a.duration_minutes} minutes</span></div><em>{label(a.status)}</em></div>)}
      </article>
      <article><p className="eyebrow">ACCOUNT STATUS</p><h2>Session and audit</h2>
        <p className="audit"><i></i>Signed in as {user.email}</p>
        <p className="audit"><i></i>Protected actions are recorded</p>
        <p className="audit"><i></i>Session ends after 30 minutes without activity</p>
        {isAdmin && <p className="audit"><i></i>Two-step sign-in is enabled</p>}
        <p className="muted panel-note">Role and patient-level authorization are enforced by the API for every request.</p>
      </article>
    </section>
  </>;
}
