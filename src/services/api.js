// An empty base uses Vite's same-origin /api proxy. Set VITE_API_BASE_URL only
// when intentionally pointing at a separately hosted API.
const REQUEST_TIMEOUT_MS = 15000;
const API_BASE_URL = (import.meta.env?.VITE_API_BASE_URL ?? '').replace(/\/$/, '');

async function request(path, options = {}) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      signal: controller.signal,
      headers: { Accept: 'application/json', ...(options.headers || {}) },
    });
  } catch (error) {
    throw new Error(error?.name === 'AbortError' ? 'API request timed out.' : `Could not reach the ${API_BASE_URL || 'configured'} API. Start the FastAPI server and try again.`);
  } finally {
    clearTimeout(timeout);
  }

  if (!response.ok) {
    throw new Error(`API request failed (${response.status} ${response.statusText}).`);
  }

  return response.json();
}

export function getDataStatus() {
  return request('/api/v1/sources/status');
}

export function getObservations(sourceType, coordinates = {}) {
  const params = new URLSearchParams();
  if (coordinates.latitude != null && Number.isFinite(Number(coordinates.latitude)) && coordinates.latitude !== '') params.set('latitude', coordinates.latitude);
  if (coordinates.longitude != null && Number.isFinite(Number(coordinates.longitude)) && coordinates.longitude !== '') params.set('longitude', coordinates.longitude);
  const suffix = params.size ? `?${params}` : '';
  if (!['weather', 'radar', 'satellite', 'lightning', 'nwp'].includes(sourceType)) throw new Error('Unknown observation source.');
  return request(`/api/v1/observations/${sourceType}${suffix}`);
}

export function getFusion(options = {}) {
  const params = new URLSearchParams({
    window_minutes: String(options.windowMinutes || 10),
    grid_size_degrees: String(options.gridSizeDegrees || 0.25),
  });
  return request(`/api/v1/fusion?${params}`);
}

export function getCropAdvisory(crop = 'paddy') {
  return request(`/api/v1/advisories?crop=${encodeURIComponent(crop)}`);
}

export function getNowcast(location) {
  return request('/api/v1/nowcast', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(location),
  });
}
