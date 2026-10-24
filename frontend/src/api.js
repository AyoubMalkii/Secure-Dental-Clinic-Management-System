const baseUrl = import.meta.env.VITE_API_URL ?? 'http://localhost:8001/api/v1';
export async function health() { const response = await fetch(`${baseUrl}/health`); if (!response.ok) throw new Error('API is unavailable'); return response.json(); }
async function request(path, options = {}, token) {
  const headers = new Headers(options.headers);
  if (token) headers.set('Authorization', `Bearer ${token}`);
  const response = await fetch(`${baseUrl}${path}`, { ...options, headers });
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new Error(detail.detail ?? 'The request could not be completed.');
  }
  return response.status === 204 ? null : response.json();
}
export async function signIn(email, password) {
  const form = new URLSearchParams({ username: email, password });
  return request('/auth/token', { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: form });
}
export function currentUser(token) { return request('/me', {}, token); }
export function signOut(token) { return request('/auth/logout', { method: 'POST' }, token); }
export function createStaff(token, account) { return request('/admin/staff', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(account) }, token); }
