export function classifyLocationError(error) {
  if (error?.code === 1) return 'Location permission was denied. You can continue with a saved or manually entered farm location.';
  if (error?.code === 2) return 'GPS location is unavailable. Check device location services or enter coordinates manually.';
  if (error?.code === 3) return 'Location request timed out. Try again or use manual coordinates.';
  return error?.message || 'Location could not be determined. Manual location remains available.';
}

export function getBrowserPosition(options = {}) {
  return new Promise((resolve, reject) => {
    if (!globalThis.navigator?.geolocation) {
      reject(new Error('Browser geolocation is not available. Use HTTPS or localhost, or enter a location manually.'));
      return;
    }
    navigator.geolocation.getCurrentPosition(resolve, reject, {
      enableHighAccuracy: true,
      timeout: 15000,
      maximumAge: 60000,
      ...options,
    });
  });
}

export function watchBrowserPosition(onPosition, onError, options = {}) {
  if (!globalThis.navigator?.geolocation) {
    onError?.(new Error('Browser geolocation is not available. Use HTTPS or localhost, or enter a location manually.'));
    return () => {};
  }
  const watchId = navigator.geolocation.watchPosition(onPosition, onError, {
    enableHighAccuracy: false,
    timeout: 20000,
    maximumAge: 60000,
    ...options,
  });
  return () => navigator.geolocation.clearWatch(watchId);
}

export function validateCoordinates(latitude, longitude) {
  if (String(latitude ?? '').trim() === '') return {valid: false, message: 'Enter a latitude from −90 to 90.'};
  if (String(longitude ?? '').trim() === '') return {valid: false, message: 'Enter a longitude from −180 to 180.'};
  const lat = Number(latitude);
  const lon = Number(longitude);
  if (!Number.isFinite(lat) || lat < -90 || lat > 90) return {valid: false, message: 'Latitude must be from −90 to 90.'};
  if (!Number.isFinite(lon) || lon < -180 || lon > 180) return {valid: false, message: 'Longitude must be from −180 to 180.'};
  return {valid: true, latitude: lat, longitude: lon};
}

export function nearestGridRecord(records, latitude, longitude) {
  if (!Array.isArray(records) || !records.length || !Number.isFinite(latitude) || !Number.isFinite(longitude)) return null;
  return records.reduce((nearest, record) => {
    const distance = Math.hypot(Number(record.latitude) - latitude, Number(record.longitude) - longitude);
    return !nearest || distance < nearest.distance ? {record, distance} : nearest;
  }, null)?.record || null;
}

export function upsertSavedFarm(farms, farm) {
  return [...farms.filter(item => item.id !== farm.id), farm];
}

export function searchSavedFarms(farms, query) {
  const normalized = String(query || '').trim().toLowerCase();
  if (!normalized) return farms;
  return farms.filter(farm => `${farm.label || ''} ${farm.village || ''} ${farm.mandal || ''} ${farm.district || ''} ${farm.state || ''}`.toLowerCase().includes(normalized));
}
