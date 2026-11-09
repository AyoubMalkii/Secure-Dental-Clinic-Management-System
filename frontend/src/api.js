const baseUrl = import.meta.env.VITE_API_URL ?? 'http://localhost:8001/api/v1';
// The access token lives only in this module's memory, never in localStorage or a readable cookie (D5 2.2).
// The refresh token is an HttpOnly cookie the browser sends to /auth/* only because of credentials: 'include'.
let accessToken = null;
let onSessionLost = () => {};
export function setSessionLostHandler(handler) { onSessionLost = handler; }
export async function health() { const response = await fetch(`${baseUrl}/health`); if (!response.ok) throw new Error('API is unavailable'); return response.json(); }
function errorMessage(detail) { return Array.isArray(detail) ? detail.map(item => item.msg).join('; ') : detail; }
async function request(path, options = {}, retry = true) {
  const headers = new Headers(options.headers);
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`);
  const response = await fetch(`${baseUrl}${path}`, { ...options, headers, credentials: path.startsWith('/auth/') ? 'include' : 'same-origin' });
  if (response.status === 401 && retry && accessToken && !path.startsWith('/auth/')) {
    if (await refreshSession()) return request(path, options, false);
    onSessionLost();
  }
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new Error(errorMessage(detail.detail) ?? 'The request could not be completed.');
  }
  return response.status === 204 ? null : response.json();
}
function keep(session) { accessToken = session.access_token; return session; }
export async function signIn(email, password, otp) {
  const form = new URLSearchParams({ username: email, password });
  if (otp) form.set('otp', otp);
  // The custom header proves the request comes from this app, not a cross-site form (login CSRF).
  return keep(await request('/auth/token', { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded', 'X-Requested-With': 'XMLHttpRequest' }, body: form }));
}
// The custom header is what the server checks to refuse cross-site requests on the cookie route.
export async function refreshSession() {
  try { keep(await request('/auth/refresh', { method: 'POST', headers: { 'X-Requested-With': 'XMLHttpRequest' } }, false)); return true; }
  catch { accessToken = null; return false; }
}
export function currentUser() { return request('/me'); }
export async function signOut() { try { await request('/auth/logout', { method: 'POST' }, false); } finally { accessToken = null; } }
export async function changePassword(currentPassword, newPassword) {
  await request('/auth/change-password', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }) });
  accessToken = null;
}
export function startMfaSetup() { return request('/auth/mfa/setup', { method: 'POST' }); }
export function verifyMfa(code) { return request('/auth/mfa/verify', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code }) }); }
export function createStaff(account) { return request('/admin/staff', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(account) }); }

// Generic helpers used by the role screens. Every authorization decision is made by the API;
// the screens only hide actions a role can never perform, they do not grant anything.
function query(params = {}) {
  const search = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== '' && value !== null && value !== undefined));
  return search.toString() ? `?${search}` : '';
}
export function get(path, params) { return request(`${path}${query(params)}`); }
export function send(method, path, body) { return request(path, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }); }
export function uploadDocument(patientId, file, category) {
  const form = new FormData(); form.append('file', file); form.append('category', category);
  return request(`/patients/${patientId}/documents`, { method: 'POST', body: form });
}
// Documents are fetched with the access token and saved from memory: there is no public file URL.
export async function downloadDocument(documentId) {
  const fetchFile = () => fetch(`${baseUrl}/documents/${documentId}`, { headers: { Authorization: `Bearer ${accessToken}` } });
  let response = await fetchFile();
  if (response.status === 401 && await refreshSession()) response = await fetchFile();
  if (!response.ok) { const detail = await response.json().catch(() => ({})); throw new Error(errorMessage(detail.detail) ?? 'The document could not be downloaded.'); }
  const name = /filename="?([^";]+)"?/.exec(response.headers.get('Content-Disposition') ?? '')?.[1] ?? `document-${documentId}`;
  const url = URL.createObjectURL(await response.blob());
  const link = Object.assign(document.createElement('a'), { href: url, download: name });
  document.body.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
}
