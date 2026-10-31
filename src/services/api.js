// An empty base uses Vite's same-origin /api proxy. Set VITE_API_BASE_URL only
// when intentionally pointing at a separately hosted API.
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '');

async function request(path) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      headers: { Accept: 'application/json' },
    });
  } catch {
    throw new Error(`Could not reach the ${API_BASE_URL || 'configured'} API. Start the FastAPI server and try again.`);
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
  if (Number.isFinite(Number(coordinates.latitude)) && coordinates.latitude !== '') params.set('latitude', coordinates.latitude);
  if (Number.isFinite(Number(coordinates.longitude)) && coordinates.longitude !== '') params.set('longitude', coordinates.longitude);
  const suffix = params.size ? `?${params}` : '';
  return request(`/api/v1/observations/${encodeURIComponent(sourceType)}${suffix}`);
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

export async function getNowcast(location) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/nowcast`, {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify(location),
    });
  } catch {
    throw new Error(`Could not reach the ${API_BASE_URL || 'configured'} API. Start the FastAPI server and try again.`);
  }
  if (!response.ok) throw new Error(`API request failed (${response.status} ${response.statusText}).`);
  return response.json();
}
