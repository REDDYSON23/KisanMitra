import test from 'node:test';
import assert from 'node:assert/strict';
import {classifyLocationError, getBrowserPosition, nearestGridRecord, searchSavedFarms, upsertSavedFarm, validateCoordinates, watchBrowserPosition} from './location.js';

test('coordinates are range checked and normalized to numbers', () => {
  assert.deepEqual(validateCoordinates('17.4', '78.5'), {valid: true, latitude: 17.4, longitude: 78.5});
  assert.equal(validateCoordinates('90.1', '0').valid, false);
  assert.equal(validateCoordinates('0', '181').valid, false);
  assert.equal(validateCoordinates('', '').valid, false);
});

test('nearest sample selector returns nearest point without claiming it is live', () => {
  const nearest = nearestGridRecord([{latitude: 17, longitude: 78, mode: 'demo'}, {latitude: 20, longitude: 80, mode: 'demo'}], 17.3, 78.2);
  assert.equal(nearest.mode, 'demo');
  assert.equal(nearestGridRecord([], 0, 0), null);
});

test('browser permission and provider errors remain understandable', () => {
  assert.match(classifyLocationError({code: 1}), /permission was denied/i);
  assert.match(classifyLocationError({code: 2}), /unavailable/i);
  assert.match(classifyLocationError({code: 3}), /timed out/i);
});

test('GPS position resolves only when browser geolocation returns an authorized fix', async () => {
  const original = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  Object.defineProperty(globalThis, 'navigator', {configurable:true,value:{geolocation:{getCurrentPosition:success=>success({coords:{latitude:17.4,longitude:78.5,accuracy:12},timestamp:10})}}});
  try {
    const position=await getBrowserPosition();
    assert.equal(position.coords.accuracy,12);
  } finally {
    if(original)Object.defineProperty(globalThis,'navigator',original);else delete globalThis.navigator;
  }
});

test('GPS denial and missing geolocation leave manual mode available', async () => {
  const original = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  Object.defineProperty(globalThis, 'navigator', {configurable:true,value:{geolocation:{getCurrentPosition:(_success,error)=>error({code:1})}}});
  try { await assert.rejects(getBrowserPosition(), error=>error.code===1); }
  finally { if(original)Object.defineProperty(globalThis,'navigator',original);else delete globalThis.navigator; }
  Object.defineProperty(globalThis, 'navigator', {configurable:true,value:{}});
  try { await assert.rejects(getBrowserPosition(),/not available/i); }
  finally { if(original)Object.defineProperty(globalThis,'navigator',original);else delete globalThis.navigator; }
});

test('foreground location watch propagates movement and stops when disabled', () => {
  const original = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  let movement, cleared;
  Object.defineProperty(globalThis, 'navigator', {configurable:true,value:{geolocation:{watchPosition:callback=>{movement=callback;return 7},clearWatch:id=>{cleared=id}}}});
  try {
    let location;
    const stop=watchBrowserPosition(position=>{location=position.coords.latitude});
    movement({coords:{latitude:18,longitude:79}});
    assert.equal(location,18);
    stop();
    assert.equal(cleared,7);
  } finally { if(original)Object.defineProperty(globalThis,'navigator',original);else delete globalThis.navigator; }
});

test('saved farms can be searched and updated by stable identifier', () => {
  const first={id:'1',label:'Dundigal, Medchal',village:'Dundigal',latitude:17.58,longitude:78.42};
  const second={id:'2',label:'Warangal',village:'Warangal',latitude:17.97,longitude:79.59};
  assert.deepEqual(searchSavedFarms([first,second],'medchal'),[first]);
  assert.deepEqual(upsertSavedFarm([first],{...first,label:'Dundigal farm'}),[{...first,label:'Dundigal farm'}]);
});

test('smart GPS retries timeout, but never prompts again after denial',async()=>{
 const {getSmartPosition,distanceMeters}=await import('./location.js');
 let attempts=0;
 const pos=await getSmartPosition(true,async opts=>{attempts++;if(attempts===1)throw {code:3};assert.equal(opts.enableHighAccuracy,false);return {coords:{latitude:18,longitude:79}}});
 assert.equal(pos.coords.latitude,18);assert.equal(attempts,2);
 attempts=0;await assert.rejects(getSmartPosition(false,async()=>{attempts++;throw {code:1}}));assert.equal(attempts,1);
 assert.ok(distanceMeters({latitude:18,longitude:79},{latitude:18.01,longitude:79})>1000);
});
