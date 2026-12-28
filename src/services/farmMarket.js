import {cropMatches} from '../data/farmCrops.js';
export const MARKET_REFRESH_MS=3600000;
export function stateForFarm(selectedState,location,states=[]){
 if(selectedState&&states.includes(selectedState))return selectedState;
 const normalized=String(location||'').toLowerCase();
 return states.find(s=>normalized.includes(s.toLowerCase()))||'';
}
export function filterMarketRows(records,{crop='all',district='',commodity='',query='',sort='recent'}={}){
 const q=query.trim().toLowerCase();
 return records.filter(r=>(crop==='all'||cropMatches(crop,r.commodity))&&(!district||r.district===district)&&(!commodity||r.commodity===commodity)&&[r.commodity,r.market,r.variety,r.grade,r.district].join(' ').toLowerCase().includes(q)).sort((a,b)=>sort==='high'?b.modal_price-a.modal_price||b.arrival_date.localeCompare(a.arrival_date):sort==='low'?a.modal_price-b.modal_price||b.arrival_date.localeCompare(a.arrival_date):b.arrival_date.localeCompare(a.arrival_date)||a.commodity.localeCompare(b.commodity)||a.market.localeCompare(b.market));
}
export function marketStatus(data,error='',busy=false){
 if(!data?.records?.length)return busy?'Checking published market prices…':'No published prices received';
 return error||data.status!=='available'?'Last verified published prices':'Published government prices';
}
export function validMarketRecords(data,state){
 if(!Array.isArray(data?.records)||data.state!==state)throw Error('Market response did not match the selected state.');
 return data.records.filter(r=>r.state===state&&typeof r.commodity==='string'&&typeof r.market==='string'&&typeof r.district==='string'&&typeof r.arrival_date==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(r.arrival_date)&&[r.min_price,r.modal_price,r.max_price].every(x=>Number.isFinite(x)&&x>0)&&r.min_price<=r.modal_price&&r.modal_price<=r.max_price);
}
