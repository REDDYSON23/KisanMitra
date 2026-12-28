import {useEffect,useRef,useState} from 'react';
const BASE=(import.meta.env?.VITE_API_BASE_URL??'').replace(/\/$/,'');
const cache=new Map(),pending=new Map();
const MINUTES=[15,30,60], MAX_AGE=2*60*60*1000;
export const weatherKey=(p,crop)=>Number.isFinite(p?.latitude)&&Number.isFinite(p?.longitude)?[p.latitude.toFixed(3),p.longitude.toFixed(3),crop].join(':'):'';
export const formatIST=(value,short=false)=>value?new Date(value).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',...(short?{hour:'numeric',minute:'2-digit'}:{dateStyle:'medium',timeStyle:'short'})}):'Not checked';
export const number=(v,suffix='')=>Number.isFinite(v)?Number(v.toFixed(1))+suffix:'Not supplied';
export async function farmApi(path,method='GET',body,token=''){
 const r=await fetch(BASE+'/api/v1/farm'+path,{method,headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},...(body?{body:JSON.stringify(body)}:{}),signal:AbortSignal.timeout(30000)});
 if(!r.ok){const j=await r.json().catch(()=>({}));const e=Error(r.status===429?'Too many requests. Please wait a few minutes before retrying.':r.status===503?'Weather source temporarily unavailable. Please retry later.':typeof j.detail==='string'?j.detail:'Could not complete this request.');e.status=r.status;throw e;}return r.status===204?null:r.json();
}
export function isUsableForecast(data,now=Date.now()){
 if(!data?.rows?.length)return false;
 const stamp=Date.parse(data.source_retrieved_at||data.issued_at||'');
 return Number.isFinite(stamp)&&now-stamp<=MAX_AGE&&stamp<=now+300000&&data.rows.some(r=>Date.parse(r.forecast_valid_time)>now);
}
export function futureForecast(data,now=Date.now()){
 if(!isUsableForecast(data,now))return null;
 const rows=data.rows.filter(r=>Date.parse(r.forecast_valid_time)>now);
 const rain=rows.map(r=>r.precipitation_mm).filter(Number.isFinite),wind=rows.map(r=>r.wind_speed_m_s).filter(Number.isFinite);
 return {...data,rows,planning:{...data.planning,forecast_hours:rows.length,rain_hours:rain.length,rain_mm:rain.length?Math.round(rain.reduce((a,b)=>a+b,0)*100)/100:null,max_wind_kmh:wind.length?Math.round(Math.max(...wind)*36)/10:null}};
}
export async function getForecast(point,crop,force=false){
 const key=weatherKey(point,crop);if(!key)throw Error('Choose a farm location first.');
 const old=cache.get(key);if(!force&&old&&Date.now()-old.checked<10*60000&&isUsableForecast(old.data))return old.data;
 if(pending.has(key))return pending.get(key);
 const p=farmApi('/forecast','POST',{latitude:point.latitude,longitude:point.longitude,crop}).then(data=>{cache.set(key,{data,checked:Date.now()});while(cache.size>40)cache.delete(cache.keys().next().value);return data;}).finally(()=>pending.delete(key));pending.set(key,p);return p;
}
function readInterval(){try{const v=Number(localStorage.getItem('km-weather-interval'));return MINUTES.includes(v)?v:15}catch{return 15}}
export function useFarmWeather(point,crop,enabled=true){
 const key=weatherKey(point,crop),[interval,setIntervalMinutes]=useState(readInterval),[value,setValue]=useState(null),[lastCheck,setLastCheck]=useState(0),[busy,setBusy]=useState(false),[error,setError]=useState(''),[clock,setClock]=useState(()=>Date.now()),[online,setOnline]=useState(()=>typeof navigator==='undefined'||navigator.onLine!==false);
 const id=useRef(0),lastAttempt=useRef(0),inFlight=useRef(false);
 const visible=()=>typeof document==='undefined'||!document.hidden;
 function changeInterval(n){if(!MINUTES.includes(n))return;setIntervalMinutes(n);try{localStorage.setItem('km-weather-interval',String(n))}catch{}}
 async function refresh(force=true){
  if(!enabled||!key||inFlight.current)return;
  const generation=++id.current;inFlight.current=true;lastAttempt.current=Date.now();setError('');setBusy(true);
  const prior=cache.get(key)?.data;if(prior&&isUsableForecast(prior))setValue({key,data:prior});
  try{const data=await getForecast(point,crop,force);if(id.current===generation){setValue({key,data});setLastCheck(Date.now());setClock(Date.now());if(data.data_status==='stale_fallback')setError('Weather providers did not return a new forecast. Showing the last verified forecast.');}}
  catch(e){if(id.current===generation){setError(prior&&isUsableForecast(prior)?'Refresh failed. Showing the last retrieved weather with its original time.':e.message);setLastCheck(Date.now());}}
  finally{if(id.current===generation){inFlight.current=false;setBusy(false);}}
 }
 useEffect(()=>{id.current++;inFlight.current=false;setBusy(false);setError('');setLastCheck(0);setValue(null);lastAttempt.current=0;if(enabled&&key&&navigator.onLine!==false)refresh(false);
  return()=>{id.current++;inFlight.current=false;};
 },[key,enabled]);
 useEffect(()=>{if(!enabled||!key)return;const tick=()=>{setClock(Date.now());if(visible()&&navigator.onLine!==false&&Date.now()-lastAttempt.current>=interval*60000)refresh(false);};const timer=window.setInterval(tick,30000);
 const onOnline=()=>{setOnline(true);if(visible())refresh(false)};const onOffline=()=>setOnline(false);const onVisible=()=>{if(visible())tick()};window.addEventListener('online',onOnline);window.addEventListener('offline',onOffline);document.addEventListener('visibilitychange',onVisible);return()=>{clearInterval(timer);window.removeEventListener('online',onOnline);window.removeEventListener('offline',onOffline);document.removeEventListener('visibilitychange',onVisible)};
 },[key,enabled,interval]);
 const forecast=value?.key===key?futureForecast(value.data,clock):null;
 return {forecast,busy,error,online,interval,changeInterval,refresh,lastCheck,nextCheck:lastCheck?lastCheck+interval*60000:null,ready:!!key};
}
