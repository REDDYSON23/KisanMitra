import {useEffect,useRef,useState} from 'react';
const base=(import.meta.env?.VITE_API_BASE_URL??'').replace(/\/$/,'');
export const readyPoint=p=>Number.isFinite(p?.latitude)&&Number.isFinite(p?.longitude)&&Math.abs(p.latitude)<=85;
export function tilePoint(latitude,longitude,x,y,z=7){
 const n=2**z,lat=Math.min(85.05112878,Math.max(-85.05112878,latitude))*Math.PI/180;
 return [(longitude+180)/360*n-x,(1-Math.asinh(Math.tan(lat))/Math.PI)/2*n-y];
}
export const ageMinutes=(stamp,now=Date.now())=>Number.isFinite(Date.parse(stamp))?Math.max(0,Math.round((now-Date.parse(stamp))/60000)):null;
export const radarStatus=(data,now=Date.now())=>{if(!data?.latest_frame)return 'unavailable';const age=ageMinutes(data.latest_frame,now);return age===null||Date.parse(data.latest_frame)>now+120000?'unavailable':age<=20?'recent':age<=120?'delayed':'expired'};
export function trackPlot(points){
 if(!points?.length)return [];
 const lons=[points[0].longitude];for(let i=1;i<points.length;i++){let lon=points[i].longitude;while(lon-lons[i-1]>180)lon-=360;while(lon-lons[i-1]<-180)lon+=360;lons.push(lon)}
 const lats=points.map(p=>p.latitude),minX=Math.min(...lons),maxX=Math.max(...lons),minY=Math.min(...lats),maxY=Math.max(...lats),span=Math.max(maxX-minX,maxY-minY,1);
 return points.map((p,i)=>({...p,x:50+(lons[i]-(minX+maxX)/2)/span*78,y:50-(p.latitude-(minY+maxY)/2)/span*78}));
}
export function useLiveResource(path,interval=300000){
 const [state,setState]=useState({path:null,data:null,error:'',busy:false,checked:null}),[clock,setClock]=useState(()=>Date.now());
 const loadRef=useRef(()=>{});
 useEffect(()=>{
  let alive=true,controller=null,last=0;setState({path,data:null,error:'',busy:false,checked:null});
  const load=async()=>{if(!path||controller||!alive||navigator.onLine===false)return;
   controller=new AbortController();last=Date.now();setState(s=>({...s,busy:true,error:''}));
   try{const response=await fetch(base+'/api/v1/weather-live'+path,{signal:AbortSignal.any([controller.signal,AbortSignal.timeout(35000)])});const data=await response.json();if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'Source request failed');if(alive)setState({path,data,error:'',busy:false,checked:Date.now()})}
   catch(e){if(alive)setState(s=>({...s,busy:false,error:e.name==='TimeoutError'?'The provider took too long. Try again.':e.message||'Source unavailable'}))}
   finally{controller=null;if(alive)setClock(Date.now())}
  };
  loadRef.current=load;
  const tick=()=>{setClock(Date.now());if(!document.hidden&&Date.now()-last>=interval)load()};
  const online=()=>{if(!document.hidden)load()};
  const offline=()=>setState(s=>({...s,error:'Connection offline. Existing data keeps its original timestamp.'}));
  if(path)load();const timer=window.setInterval(tick,30000);document.addEventListener('visibilitychange',tick);window.addEventListener('online',online);window.addEventListener('offline',offline);
  return()=>{alive=false;controller?.abort();clearInterval(timer);document.removeEventListener('visibilitychange',tick);window.removeEventListener('online',online);window.removeEventListener('offline',offline);loadRef.current=()=>{}}
 },[path,interval]);
 return {...(state.path===path?state:{data:null,error:'',busy:!!path,checked:null}),clock,refresh:()=>loadRef.current()};
}
