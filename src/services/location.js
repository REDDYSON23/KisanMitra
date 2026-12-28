export function classifyLocationError(error) {
  if (error?.code === 1) return 'Location permission was denied. Search for your village or use a saved place.';
  if (error?.code === 2) return 'GPS location is unavailable. Check device location services or search for your village.';
  if (error?.code === 3) return 'Location request timed out. Try again or search for your village.';
  return error?.message || 'Location could not be determined. Manual location remains available.';
}

export function getBrowserPosition(options = {}) {
  return new Promise((resolve, reject) => {
    if (!globalThis.navigator?.geolocation) {
      reject(new Error('Browser geolocation is not available. Search for your village instead.'));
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
    onError?.(new Error('Browser geolocation is not available. Search for your village instead.'));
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

export function distanceMeters(a,b){
 if(![a?.latitude,a?.longitude,b?.latitude,b?.longitude].every(Number.isFinite))return Infinity;
 const rad=x=>x*Math.PI/180;
 const h=Math.sin(rad(b.latitude-a.latitude)/2)**2+Math.cos(rad(a.latitude))*Math.cos(rad(b.latitude))*Math.sin(rad(b.longitude-a.longitude)/2)**2;
 return 6371000*2*Math.asin(Math.min(1,Math.sqrt(h)));
}

export async function getSmartPosition(fresh=false,get=getBrowserPosition){
 try{
  return await get({enableHighAccuracy:fresh,maximumAge:fresh?0:60000,timeout:fresh?15000:8000});
 }catch(error){
  if(error?.code===1)throw error;
  // Retry only unavailable/timeout errors, never a denied permission.
  if(error?.code===2||error?.code===3)return get({enableHighAccuracy:!fresh,maximumAge:60000,timeout:12000});
  throw error;
 }
}
