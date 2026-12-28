import test from 'node:test';
import assert from 'node:assert/strict';
import {futureForecast,isUsableForecast,weatherKey,getForecast} from './farmWeather.js';
const now=Date.parse('2026-12-28T10:00:00Z');
const data={source_retrieved_at:'2026-12-28T09:55:00Z',planning:{},rows:[{forecast_valid_time:'2026-12-28T09:00:00Z',precipitation_mm:50},{forecast_valid_time:'2026-12-28T11:00:00Z',precipitation_mm:2,wind_speed_m_s:3},{forecast_valid_time:'2026-12-28T12:00:00Z',precipitation_mm:null}]};
test('weather retains retrieval time and excludes past or missing measurements',()=>{
 const f=futureForecast(data,now); assert.equal(f.rows.length,2);assert.equal(f.planning.rain_mm,2);assert.equal(f.planning.rain_hours,1);assert.equal(f.planning.max_wind_kmh,10.8);assert.equal(f.source_retrieved_at,data.source_retrieved_at);assert.equal(isUsableForecast({...data,source_retrieved_at:'2026-12-28T06:00:00Z'},now),false);
});
test('weather keys separate crops and locations',()=>{assert.notEqual(weatherKey({latitude:18,longitude:79},'paddy'),weatherKey({latitude:18,longitude:79},'maize'));assert.equal(weatherKey({},'paddy'),'')});
test('parallel requests for same farm are deduplicated',async()=>{const original=globalThis.fetch;let count=0;globalThis.fetch=async()=>{count++;return {ok:true,status:200,json:async()=>data}};try{const point={latitude:18.333,longitude:79.555};await Promise.all([getForecast(point,'paddy',true),getForecast(point,'paddy',true)]);assert.equal(count,1)}finally{globalThis.fetch=original}});
