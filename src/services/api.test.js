import test from 'node:test';
import assert from 'node:assert/strict';
import {getObservations,getNowcast} from './api.js';
test('observation paths reject unknown source and omit null coordinates',async()=>{
 assert.throws(()=>getObservations('../private'),/Unknown/);
 const old=globalThis.fetch;
 try{
 globalThis.fetch=async(url)=>{assert.equal(url,'/api/v1/observations/weather');return {ok:true,json:async()=>({observations:[]})};};
 assert.deepEqual(await getObservations('weather',{latitude:null,longitude:null}),{observations:[]});
 }finally{globalThis.fetch=old;}
});
test('nowcast posts JSON and surfaces HTTP failure',async()=>{
 const old=globalThis.fetch;
 try{
 globalThis.fetch=async(url,options)=>{assert.equal(url,'/api/v1/nowcast');assert.equal(options.method,'POST');assert.equal(JSON.parse(options.body).latitude,17);return {ok:false,status:503,statusText:'Unavailable'};};
 await assert.rejects(getNowcast({latitude:17,longitude:78}),error=>error.status===503 && /data service/.test(error.message));
 }finally{globalThis.fetch=old;}
});
