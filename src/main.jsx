import LocationPicker from './LocationPicker';
import MarketWorkspace from './MarketWorkspace';
import RainfallWorkspace from './RainfallWorkspace';
import StormWorkspace from './StormWorkspace';
import FarmWorkspace from './FarmWorkspace';
import React, {useEffect, useState, useRef} from 'react';
import {createRoot} from 'react-dom/client';
import {Activity, AlertTriangle, Bell, CloudLightning, CloudRain, CloudSun, Compass, Droplets, Gauge, Globe2, Home, Layers, Leaf, MapPin, Menu, Navigation, Search, Settings, Shield, Sprout, Wind, X, Zap, Radio, Satellite, Waves, ChevronDown, Clock3, Volume2, Tractor, BarChart3} from 'lucide-react';
import {AreaChart, Area, BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer} from 'recharts';
import {getCropAdvisory, getDataStatus, getObservations, getNowcast, getFusion} from './services/api';
import {getActiveLabel, routeByLabel, titleByLabel} from './routing';
import {classifyLocationError, getBrowserPosition, nearestGridRecord, searchSavedFarms, upsertSavedFarm, validateCoordinates, watchBrowserPosition} from './services/location';
import {demoWeatherGrid} from './data/demo-weather-grid';
import './style.css';
import './api-status.css';

const nav=[['Home',Home],['Live Weather Map',MapPin],['Multi-Radar',Radio],['Satellite Data',Satellite],['Lightning Data',Zap],['NWP Model Data',Globe2],['AI Nowcasting',Activity],['Storm Tracking',Navigation],['Forecast & Timeline',Clock3],['Farmer Advisory',Sprout],['Crop Management',Leaf],['Irrigation Guide',Droplets],['Market Prices',BarChart3],['Livestock Care',Shield],['Alerts & Notifications',Bell],['Community Reports',Waves],['Expert Analysis',Compass],['Data Sources',Gauge],['Reports & Download',Gauge],['Settings',Settings]];
function activeLabelFromPath(){return getActiveLabel(window.location.pathname)}
const hourly=[{t:'10 AM',rain:75},{t:'11 AM',rain:63},{t:'12 PM',rain:54},{t:'1 PM',rain:38},{t:'2 PM',rain:22},{t:'3 PM',rain:16},{t:'4 PM',rain:12}];
const strikes=[{t:'09:20',v:16},{t:'09:30',v:32},{t:'09:40',v:54},{t:'09:50',v:49},{t:'10:00',v:28},{t:'10:10',v:20},{t:'10:20',v:26}];
const warnings=[['Thunderstorm warning','Heavy rain with lightning expected in next 1–2 hours.','10:15 AM','red'],['High lightning activity','128 strikes detected in last 30 minutes.','09:50 AM','amber'],['Strong wind alert','Wind speeds up to 40 km/h expected.','09:30 AM','blue'],['Hail possibility','Hail likely in nearby areas.','08:45 AM','blue']];
const observationTypes=['weather','radar','satellite','lightning','nwp'];
const formatTimestamp=value=>value?new Date(value).toLocaleString(): 'Not available';
const savedFarmsFromStorage=()=>{try{return JSON.parse(window.localStorage.getItem('kisanmitra.savedFarms')||'[]')}catch{return []}};
function App(){const [active,setActive]=useState(activeLabelFromPath),[mobileMenu,setMobileMenu]=useState(false),[layer,setLayer]=useState('Radar'),[tab,setTab]=useState('Thunderstorm'),[telugu,setTelugu]=useState(false),[loc,setLoc]=useState('');
const [weatherPoint,setWeatherPoint]=useState({});
const locationRequest=useRef(0);
const [marketState,setMarketState]=useState(null);
const [savedFarms,setSavedFarms]=useState(savedFarmsFromStorage);
const [shareLocation,setShareLocation]=useState(false);
const [trackLocation,setTrackLocation]=useState(false);
const [pageVisible,setPageVisible]=useState(()=>!document.hidden);
const [locationInterval,setLocationInterval]=useState(60);
const [locationMeta,setLocationMeta]=useState({source:'manual',accuracy:null,updatedAt:null,error:'',status:'No GPS permission requested. Manual location is available.'});
const [sourceState,setSourceState]=useState({loading:true,error:'',data:null});
const [advisoryState,setAdvisoryState]=useState({loading:true,error:'',data:null});
const [observationState,setObservationState]=useState(()=>Object.fromEntries(observationTypes.map(type=>[type,{loading:true,error:'',data:null}])));
useEffect(()=>{
  if(active!=='Expert Analysis')return;
  let cancelled=false;
  const loadSourceStatus=()=>getDataStatus().then(data=>{if(!cancelled)setSourceState({loading:false,error:'',data})}).catch(error=>{if(!cancelled)setSourceState({loading:false,error:error.message,data:null})});
  loadSourceStatus();
  getCropAdvisory('paddy').then(data=>{if(!cancelled)setAdvisoryState({loading:false,error:'',data})}).catch(error=>{if(!cancelled)setAdvisoryState({loading:false,error:error.message,data:null})});
  const refreshObservations=()=>Promise.all(observationTypes.map(async type=>{
    try {
      const data=await getObservations(type,shareLocation?weatherPoint:{});
      if(!cancelled)setObservationState(current=>({...current,[type]:{loading:false,error:'',data}}));
    } catch(error) {
      if(!cancelled)setObservationState(current=>({...current,[type]:{loading:false,error:error.message,data:null}}));
    }
  }));
  refreshObservations().then(()=>loadSourceStatus());
  // The API applies provider-specific polling intervals and returns cached data
  // between allowed updates; this timer only refreshes the dashboard display.
  const refreshTimer=window.setInterval(()=>{loadSourceStatus();refreshObservations()},60_000);
  return()=>{cancelled=true;window.clearInterval(refreshTimer)};
},[active,weatherPoint.latitude,weatherPoint.longitude,shareLocation]);
useEffect(()=>{
  const updateVisibility=()=>setPageVisible(!document.hidden);
  document.addEventListener('visibilitychange',updateVisibility);
  return()=>document.removeEventListener('visibilitychange',updateVisibility);
},[]);
useEffect(()=>{
  if(!trackLocation||!pageVisible)return;
  if(!navigator.geolocation){const message='Browser geolocation is unavailable. Manual location still works.';setTrackLocation(false);setLocationMeta(current=>({...current,error:message,status:message}));return;}
  let lastAccepted=0;
  const stop=watchBrowserPosition(position=>{
    const now=Date.now();
    if(now-lastAccepted<Number(locationInterval)*1000)return;
    lastAccepted=now;
    const point={latitude:position.coords.latitude,longitude:position.coords.longitude};
    setWeatherPoint(previous=>Math.abs((previous.latitude??999)-point.latitude)<.005&&Math.abs((previous.longitude??999)-point.longitude)<.005?previous:point);
    setLoc('Current GPS location');
    setLocationMeta({source:'gps',accuracy:position.coords.accuracy,updatedAt:new Date(position.timestamp||now).toISOString(),error:'',status:'Foreground GPS updates active.'});
  },error=>{
    const message=classifyLocationError(error);
    setTrackLocation(false);
    setLocationMeta(current=>({...current,error:message,status:message}));
  },{enableHighAccuracy:false,maximumAge:Number(locationInterval)*1000,timeout:20000});
  return stop;
},[trackLocation,locationInterval,pageVisible]);
useEffect(()=>{const syncRoute=()=>setActive(activeLabelFromPath());window.addEventListener('popstate',syncRoute);return()=>window.removeEventListener('popstate',syncRoute)},[]);
const choose=(n)=>{window.history.pushState({},'',routeByLabel[n]||'/');setActive(n);setMobileMenu(false)};
const hasSelectedPoint=Number.isFinite(Number(weatherPoint.latitude))&&Number.isFinite(Number(weatherPoint.longitude));
const mapMarkerStyle=hasSelectedPoint?{left:`${Math.min(88,Math.max(12,((Number(weatherPoint.longitude)-77.3)/(80-77.3))*100))}%`,top:`${Math.min(82,Math.max(12,(1-(Number(weatherPoint.latitude)-16.8)/(18.7-16.8))*100))}%`}:undefined;
const displayedPoint=hasSelectedPoint?weatherPoint:{latitude:17.385,longitude:78.4867};
const demoWeather=nearestGridRecord(demoWeatherGrid,Number(displayedPoint.latitude),Number(displayedPoint.longitude));
const displayedWarnings=[["Location demo alert",demoWeather.alert,'DEMO','red'],["Lightning demo",demoWeather.lightning,'DEMO','amber'],["Wind example",`${demoWeather.windKmh} km/h · DEMO only`,'DEMO','blue'],["Rainfall example",`${demoWeather.rainfallMm} mm · DEMO only`,'DEMO','blue']];
const detectLocation=async()=>{const id=++locationRequest.current;setLocationMeta(current=>({...current,error:'',status:'Requesting location permission…'}));try{const position=await getBrowserPosition();if(id!==locationRequest.current)return;setWeatherPoint({latitude:position.coords.latitude,longitude:position.coords.longitude});setShareLocation(true);setMarketState(null);setLoc('Current GPS location');setLocationMeta({source:'gps',accuracy:position.coords.accuracy,updatedAt:new Date(position.timestamp||Date.now()).toISOString(),error:'',status:'Current location detected in this browser.'});try{const base=(import.meta.env.VITE_API_BASE_URL??'').replace(/\/$/,'');const r=await fetch(base+'/api/v1/locations/reverse?'+new URLSearchParams({latitude:position.coords.latitude.toFixed(2),longitude:position.coords.longitude.toFixed(2)}),{signal:AbortSignal.timeout(10000)});if(r.ok&&id===locationRequest.current){const data=await r.json();if(id!==locationRequest.current)return;setLoc(data.label+' (GPS area)');setMarketState(data.state);}}catch{}}catch(error){if(id!==locationRequest.current)return;const message=classifyLocationError(error);setLocationMeta(current=>({...current,error:message,status:message}))}};
useEffect(()=>{detectLocation();return()=>{locationRequest.current++}},[]);
const selectPlace=p=>{locationRequest.current++;setTrackLocation(false);setWeatherPoint({latitude:p.latitude,longitude:p.longitude});setLoc(p.label);setShareLocation(true);setMarketState(p.state);setLocationMeta({source:'search',accuracy:null,updatedAt:null,error:'',status:'Selected place'});};
const saveFarm=record=>{locationRequest.current++;setTrackLocation(false);setShareLocation(true);const next=upsertSavedFarm(savedFarms,record);setSavedFarms(next);window.localStorage.setItem('kisanmitra.savedFarms',JSON.stringify(next));setWeatherPoint({latitude:record.latitude,longitude:record.longitude});setLoc(record.label);setLocationMeta({source:'manual',accuracy:null,updatedAt:null,error:'',status:'Saved farm location selected; no GPS permission is needed.'})};
const selectFarm=record=>{locationRequest.current++;setTrackLocation(false);setShareLocation(true);setWeatherPoint({latitude:record.latitude,longitude:record.longitude});setLoc(record.label);setLocationMeta({source:'manual',accuracy:null,updatedAt:null,error:'',status:'Saved farm selected; no GPS permission is needed.'})};
const clearLocation=()=>{locationRequest.current++;setMarketState(null);setTrackLocation(false);setShareLocation(false);setWeatherPoint({});setSavedFarms([]);setLoc('');setLocationMeta({source:'manual',accuracy:null,updatedAt:null,error:'',status:'Location data cleared. GPS permission has not been revoked.'});window.localStorage.removeItem('kisanmitra.savedFarms');window.localStorage.removeItem('kisanmitra.weatherPoint')};
return <div className="app"><aside className={'sidebar '+(mobileMenu?'opened':'')}><div className="brand"><div className="brandmark"><Sprout size={33}/></div><div><b>KisanMitra AI</b><small>Weather Ready, Better Harvests</small></div><button className="close-menu" onClick={()=>setMobileMenu(false)}><X/></button></div><div className="nav-label">WEATHER & FARMING</div><nav>{nav.map(([n,I])=><button key={n} className={active===n?'selected':''} onClick={()=>choose(n)}><I size={17}/><span>{n}</span></button>)}</nav><div className="sidebar-bottom"><div className="farm-motto"><Sprout size={19}/><span>Stronger Farmers<br/>Safer Villages</span></div><small>FORECAST PLANNING · VERIFY OFFICIAL WARNINGS</small></div></aside>
<main className="main"><header className="topbar"><button className="hamb" onClick={()=>setMobileMenu(true)}><Menu/></button><div className="head-brand"><span className="leaf-logo"><Sprout/></span><div><b>KisanMitra AI</b><small>Weather and farm planning</small></div></div><div className="title-block"><b>Weather intelligence and farm planning</b><small>Atmospheric observations · radar · satellite · lightning · model data</small></div><div className="head-location"><MapPin size={16}/><span>{loc||"Choose location below"}</span></div><div className="head-actions"><button className="lang" onClick={()=>setTelugu(!telugu)}>{telugu?'తెలుగు':'English'} <ChevronDown size={13}/></button><button className="iconbtn" onClick={()=>choose('Alerts & Notifications')} aria-label="Open alerts"><Bell/></button><button className="avatar" onClick={()=>choose('Settings')} aria-label="Open settings">MK</button></div></header>
<div className="page"><div className="welcome"><div><div className="eyebrow">KISANMITRA AI <span className="demo-pill">● {active==='Home'?'FORECAST PLANNING':'DATA STATUS SHOWN PER SOURCE'}</span></div><h1>{titleByLabel[active]||active}</h1><p>Localized storm intelligence for farmers and forecasters.</p></div><div className="updated"><span className="live-dot"/> {active==='Home'?'Farmer workspace':'Source status shown on each panel'}</div></div>
<LocationPicker location={loc} point={weatherPoint} meta={locationMeta} onGPS={detectLocation} onSelect={selectPlace}/>
{active==='Market Prices'?<MarketWorkspace selectedState={marketState}/>:active==='Storm Tracking'?<StormWorkspace/>:active==='AI Nowcasting'?<RainfallWorkspace point={shareLocation?weatherPoint:{}} location={loc}/>:['Home','Forecast & Timeline','Farmer Advisory','Crop Management','Irrigation Guide','Alerts & Notifications','Community Reports','Reports & Download'].includes(active)?<FarmWorkspace active={active} point={shareLocation?weatherPoint:{}} location={loc}/>:<ModulePage active={active} location={loc} setLocation={setLoc} telugu={telugu} setTelugu={setTelugu} choose={choose} observationState={observationState} weatherPoint={shareLocation?weatherPoint:{}} setWeatherPoint={setWeatherPoint} locationMeta={locationMeta} setLocationMeta={setLocationMeta} detectLocation={detectLocation} shareLocation={shareLocation} setShareLocation={setShareLocation} trackLocation={trackLocation} setTrackLocation={setTrackLocation} locationInterval={locationInterval} setLocationInterval={setLocationInterval} savedFarms={savedFarms} saveFarm={saveFarm} selectFarm={selectFarm} clearLocation={clearLocation}/>}
</div></main></div>}
const observationPageType={
  'Live Weather Map':'weather','Satellite Data':'satellite',
  'Lightning Data':'lightning','NWP Model Data':'nwp','Forecast & Timeline':'nwp',
};
const pageDescriptions={
  'Live Weather Map':'Location-focused weather observations. The current map surface is illustrative; observation records below come from the configured API.',
  'Multi-Radar':'Radar products from configured radar endpoints, with per-record source, product, timestamp and quality details.',
  'Satellite Data':'Satellite observation records and product metadata. Imagery is unavailable until a provider and renderer are configured.',
  'Lightning Data':'Observed lightning event records only. This page does not convert observed flashes into a future risk estimate.',
  'NWP Model Data':'Numerical weather model fields returned by configured providers. Model forecasts are not surface observations.',
  'Forecast & Timeline':'Forecast timeline inputs from NWP observations. No synthesized timeline is shown when the NWP feed is unavailable.',
  'Storm Tracking':'Storm tracks require validated radar or satellite observations and a tracking service.',
  'Alerts & Notifications':'Operational alerts require a verified warning source and explicit delivery preferences.',
  'Market Prices':'Market-price data requires a verified market source; example dashboard values remain marked DEMO.',
  'Community Reports':'Community reports are not yet backed by a report-submission and moderation API.',
  'Expert Analysis':'Observation availability and quality summary. No meteorological conclusion or risk score is inferred from missing data.',
  'Reports & Download':'Exportable data is available only after authenticated provider observations have been stored.',
  'Irrigation Guide':'No irrigation schedule is generated without verified local weather, soil and crop-stage inputs.',
  'Livestock Care':'Safety information is a general educational reference; location-specific alerts are unavailable until a verified warning feed is connected.',
  'Crop Management':'Choose a crop to view the API response. Current advisory examples are unverified DEMO content.',
};
function ModulePage({active,location,setLocation,telugu,setTelugu,choose,observationState,weatherPoint,setWeatherPoint,locationMeta,setLocationMeta,detectLocation,shareLocation,setShareLocation,trackLocation,setTrackLocation,locationInterval,setLocationInterval,savedFarms,saveFarm,selectFarm,clearLocation}){
  const [state,setState]=useState({loading:false,error:'',data:null});
  const [crop,setCrop]=useState('paddy');
  const [latitude,setLatitude]=useState('');
  const [longitude,setLongitude]=useState('');
  const [alertsEnabled,setAlertsEnabled]=useState(false);
  const type=observationPageType[active];
  useEffect(()=>{
    let cancelled=false;
    const update=(promise)=>{
      setState({loading:true,error:'',data:null});
      promise.then(data=>{if(!cancelled)setState({loading:false,error:'',data})})
        .catch(error=>{if(!cancelled)setState({loading:false,error:error.message,data:null})});
    };
    if(type) update(getObservations(type,weatherPoint));
    else if(active==='Multi-Radar') update(getFusion());
    else if(active==='Data Sources'||active==='Expert Analysis') update(getDataStatus());
    else if(active==='Farmer Advisory'||active==='Crop Management') update(getCropAdvisory(crop));
    return()=>{cancelled=true};
  },[active,type,crop,weatherPoint]);
  const nowcast=async(event)=>{
    event.preventDefault();
    if(latitude===''||longitude===''){setState({loading:false,error:'Enter latitude and longitude to request a nowcast status.',data:null});return}
    const lat=Number(latitude),lon=Number(longitude);
    if(!Number.isFinite(lat)||lat < -90||lat > 90||!Number.isFinite(lon)||lon < -180||lon > 180){setState({loading:false,error:'Latitude must be from −90 to 90 and longitude from −180 to 180.',data:null});return}
    setState({loading:true,error:'',data:null});
    try{setState({loading:false,error:'',data:await getNowcast({latitude:lat,longitude:lon,name:location||'Selected location'})})}
    catch(error){setState({loading:false,error:error.message,data:null})}
  };
  const statusPill=(value)=> <span className="module-status">{value}</span>;
  const observationPanel=()=>{
    const payload=state.data, status=payload?.provider_status, rows=payload?.observations||[];
    return <><div className="module-grid"><div className="card module-card"><h2>Source and coverage</h2><dl><dt>Provider</dt><dd>{status?.provider_name||'—'}</dd><dt>Connection</dt><dd>{statusPill((status?.connection_status||'unavailable').toUpperCase())}</dd><dt>Coverage</dt><dd>{status?.geographic_coverage?.description||'Not reported by provider'}</dd><dt>Last successful update</dt><dd>{formatTimestamp(status?.last_successful_update)}</dd><dt>Observation time</dt><dd>{formatTimestamp(status?.observation_timestamp)}</dd><dt>Available records</dt><dd>{rows.length}</dd></dl>{status?.error_information&&<p className="api-error">{status.error_information}</p>}</div><div className="card module-card"><h2>Data quality</h2>{payload?.quality?<><p>{payload.quality.records_accepted} accepted · {payload.quality.records_rejected} rejected · {payload.quality.duplicates_removed} duplicates removed</p><p>{payload.quality.warnings.length?payload.quality.warnings.join(' '):'No ingestion warnings reported.'}</p></>:<EmptyState state={state}/>}</div></div>{rows.length>0?<div className="card module-card"><h2>Observation records</h2><div className="table-scroll"><table><thead><tr><th>Timestamp</th><th>Provider</th><th>Latitude</th><th>Longitude</th><th>Measurements</th></tr></thead><tbody>{rows.map((row,index)=><tr key={`${row.source}-${row.timestamp}-${index}`}><td>{formatTimestamp(row.timestamp)}</td><td>{row.source}</td><td>{row.latitude}</td><td>{row.longitude}</td><td>{Object.entries(row).filter(([key,value])=>!['timestamp','source','latitude','longitude','units'].includes(key)&&value!==null&&typeof value!=='object').map(([key,value])=><span key={key}>{key.replaceAll('_',' ')}: {value} {row.units?.[key]||''} </span>)}</td></tr>)}</tbody></table></div></div>:<div className="card module-card"><h2>Observation records</h2><EmptyState state={state} detail={status?.error_information||'No observation records are available. No demo data was substituted.'}/></div>}</>;
  };
  const sourcePanel=()=>{
    const sources=state.data?.sources||[];
    return <div className="module-grid">{sources.map(source=><div className="card module-card source-module-card" key={source.source_type}><div className="card-head"><h2>{source.source_type.toUpperCase()}</h2>{statusPill(source.connection_status.toUpperCase())}</div><dl><dt>Provider</dt><dd>{source.provider_name}</dd><dt>Source</dt><dd>{source.data_source}</dd><dt>Last successful update</dt><dd>{formatTimestamp(source.last_successful_update)}</dd><dt>Observation time</dt><dd>{formatTimestamp(source.observation_timestamp)}</dd><dt>Format</dt><dd>{source.data_format}</dd><dt>Coverage</dt><dd>{source.geographic_coverage?.description||'Not reported'}</dd></dl>{source.error_information&&<p className="api-error">{source.error_information}</p>}</div>)}{state.error&&<div className="card module-card"><EmptyState state={state}/></div>}</div>;
  };
  const analysisPanel=()=> <div className="card module-card"><h2>Observation availability and quality</h2><p>This is an operational completeness summary, not an atmospheric diagnosis.</p><div className="table-scroll"><table><thead><tr><th>Source category</th><th>Connection</th><th>Records received</th><th>Rejected</th><th>Duplicates</th><th>Observation time</th></tr></thead><tbody>{observationTypes.map(source=>{const payload=observationState[source]?.data;return <tr key={source}><td>{source.toUpperCase()}</td><td>{payload?.provider_status?.connection_status?.toUpperCase()|| (observationState[source]?.error?'ERROR':'UNAVAILABLE')}</td><td>{payload?.quality?.records_received??'—'}</td><td>{payload?.quality?.records_rejected??'—'}</td><td>{payload?.quality?.duplicates_removed??'—'}</td><td>{formatTimestamp(payload?.provider_status?.observation_timestamp)}</td></tr>})}</tbody></table></div><p>Fusion, detection, risk and forecast metrics are not calculated on this page.</p></div>;
  const fusionPanel=()=>{
    const fusion=state.data,cells=fusion?.cells||[];
    return <><div className="module-grid"><div className="card module-card"><h2>Fusion inputs</h2><dl><dt>Fusion status</dt><dd>{statusPill(fusion?.mode?.toUpperCase()||'UNAVAILABLE')}</dd><dt>Grid</dt><dd>{fusion?.grid_size_degrees??'—'}° WGS84</dd><dt>Time window</dt><dd>{fusion?.temporal_window_minutes??'—'} minutes UTC</dd><dt>Aligned cells</dt><dd>{cells.length}</dd><dt>Interpolation</dt><dd>Not applied</dd><dt>Reprojection</dt><dd>Not applied</dd></dl><p>{fusion?.message||'Fusion service is loading.'}</p></div><div className="card module-card"><h2>Source coverage and quality</h2>{fusion?.sources?.map(source=><p key={source.source_type}><b>{source.source_type.toUpperCase()}</b> · {source.connection_status.toUpperCase()} · {source.geographic_coverage?.description||'coverage not reported'} {source.error_information&&<span className="api-error">{source.error_information}</span>}</p>)}{fusion?.quality?.warnings?.map((warning,index)=><p className="api-feedback" key={index}>{warning}</p>)}</div></div>{cells.length>0?<div className="card module-card"><h2>Aligned observation cells</h2><div className="table-scroll"><table><thead><tr><th>UTC window</th><th>Cell center</th><th>Sources present</th><th>Sources missing</th><th>Observations</th><th>Features</th></tr></thead><tbody>{cells.map((cell,index)=><tr key={`${cell.window_start}-${index}`}><td>{formatTimestamp(cell.window_start)} – {formatTimestamp(cell.window_end)}</td><td>{cell.latitude.toFixed(3)}, {cell.longitude.toFixed(3)}</td><td>{cell.available_source_types.join(', ')}</td><td>{cell.missing_source_types.join(', ')||'None'}</td><td>{cell.observation_count} · {cell.quality_status}</td><td>{Object.entries(cell.numeric_features).map(([key,values])=><span key={key}>{key}: {values.join(', ')} {cell.units_by_feature[key]||''}; </span>)}</td></tr>)}</tbody></table></div></div>:<div className="card module-card"><h2>Fused features</h2><EmptyState state={state} detail={fusion?.message}/></div>}</>;
  };
  return <section className="module-page" aria-live="polite">
    <div className="card module-intro"><span className="eyebrow">KISANMITRA AI · {type?'OBSERVATION DATA':active==='Multi-Radar'?'MULTI-SOURCE FUSION':'SERVICE STATUS'}</span><h2>{titleByLabel[active]||active}</h2><p>{pageDescriptions[active]||'This workspace is reserved for this feature. It remains clearly marked unavailable until its data service and validation are implemented.'}</p></div>
    {active==='Multi-Radar'&&<>{state.loading&&<div className="card module-card"><EmptyState state={state}/></div>}{state.error&&<div className="card module-card"><EmptyState state={state}/></div>}{!state.loading&&!state.error&&fusionPanel()}</>}
    {type&&<>{state.loading&&<div className="card module-card"><EmptyState state={state}/></div>}{state.error&&<div className="card module-card"><EmptyState state={state}/></div>}{!state.loading&&!state.error&&observationPanel()}</>}
    {active==='Data Sources'&&<>{state.loading&&<div className="card module-card"><EmptyState state={state}/></div>}{state.error&&<div className="card module-card"><EmptyState state={state}/></div>}{!state.loading&&!state.error&&sourcePanel()}</>}
    {active==='Expert Analysis'&&analysisPanel()}
    {(active==='Farmer Advisory'||active==='Crop Management')&&<><div className="card module-card"><label className="module-filter">Crop<select value={crop} onChange={event=>setCrop(event.target.value)}>{['paddy','cotton','maize','chilli'].map(item=><option key={item} value={item}>{item[0].toUpperCase()+item.slice(1)}</option>)}</select></label><span className="demo-label">API RESPONSES ARE DEMO / UNVERIFIED</span>{state.loading&&<EmptyState state={state}/ >}{state.error&&<EmptyState state={state}/ >}{state.data&&<><p>Advisory status: {state.data.mode?.toUpperCase()||'DEMO'}</p>{state.data.items?.map((item,index)=><p className="api-advisory" key={`${item.type}-${index}`}>{item.text} {!item.verified&&<span className="demo-label">UNVERIFIED</span>}</p>)}</>}</div></>}
    {active==='AI Nowcasting'&&<><form className="card module-card location-form" onSubmit={nowcast}><h2>Check model service and request status</h2><p>The API returns unavailable/demo status until a validated model and live inputs are configured. This request does not generate a prediction.</p><label>Latitude<input inputMode="decimal" value={latitude} onChange={event=>setLatitude(event.target.value)} placeholder="e.g. 17.4"/></label><label>Longitude<input inputMode="decimal" value={longitude} onChange={event=>setLongitude(event.target.value)} placeholder="e.g. 78.5"/></label><button className="primary-btn" type="submit" disabled={state.loading}>{state.loading?'Checking…':'Check nowcast availability'}</button>{state.error&&<p className="api-error">{state.error}</p>}{state.data&&<p className="api-feedback">{state.data.mode?.toUpperCase()} · {state.data.message}</p>}</form></>}
    {active==='Settings'&&<><LocationSettings location={location} setLocation={setLocation} point={weatherPoint} setPoint={setWeatherPoint} meta={locationMeta} setMeta={setLocationMeta} detect={detectLocation} sharing={shareLocation} setSharing={setShareLocation} tracking={trackLocation} setTracking={setTrackLocation} interval={locationInterval} setIntervalSeconds={setLocationInterval} farms={savedFarms} saveFarm={saveFarm} selectFarm={selectFarm} clearLocation={clearLocation}/><div className="card module-card settings-form"><h2>Dashboard preferences</h2><label className="toggle-row">Interface language<select value={telugu?'te':'en'} onChange={event=>setTelugu(event.target.value==='te')}><option value="en">English</option><option value="te">Telugu</option></select></label><label className="toggle-row">Enable local notification preference<input type="checkbox" checked={alertsEnabled} onChange={event=>setAlertsEnabled(event.target.checked)} /></label><p>Preferences are currently stored in this browser. Alert delivery is not configured.</p></div></>}
    {['Alerts & Notifications','Market Prices','Community Reports','Storm Tracking','Irrigation Guide','Livestock Care'].includes(active)&&<div className="card module-card unavailable-panel"><h2>{titleByLabel[active]}</h2><span className="module-status">UNAVAILABLE</span><p>{pageDescriptions[active]||'This feature is not backed by a verified source or application service yet.'}</p><p>No sample alerts, prices, reports or storm tracks are presented as live data.</p>{active==='Storm Tracking'&&<button className="secondary-btn" onClick={()=>choose('Multi-Radar')}>View radar source status</button>}{active==='Alerts & Notifications'&&<button className="secondary-btn" onClick={()=>choose('Data Sources')}>Review data source status</button>}</div>}
    {active==='Reports & Download'&&<div className="card module-card"><h2>API documentation</h2><p>Explore available observation and source endpoints in the backend API documentation.</p><a className="secondary-btn" href="http://127.0.0.1:8000/docs" target="_blank" rel="noreferrer">Open API documentation</a></div>}
    {active==='Not Found'&&<div className="card module-card"><h2>Page not found</h2><p>This URL does not match a KisanMitra page.</p><button className="secondary-btn" onClick={()=>choose('Home')}>Return to Overview</button></div>}
  </section>;
}
function EmptyState({state,detail}){if(state?.loading)return <p className="api-feedback">Loading page data…</p>;if(state?.error)return <p className="api-error">{state.error}</p>;return <p className="api-feedback">{detail||'No data is available from this source.'}</p>}
function ObservationPanel({title,state}){const payload=state?.data;const status=payload?.provider_status;const rows=payload?.observations||[];const first=rows[0];const values=first?Object.entries(first).filter(([key,value])=>!['latitude','longitude','timestamp','source','units'].includes(key)&&value!==null&&value!==undefined).slice(0,3):[];return <div className="card observation-card"><div className="card-head"><div><h2>{title}</h2><small>{state?.loading?'Fetching provider data…':state?.error?'Observation request failed':`${rows.length} records available · ${status?.data_kind||'unknown data'}`}</small></div><span className="offline-tag">{state?.loading?'LOADING':state?.error?'ERROR':(status?.connection_status||'unavailable').replaceAll('_',' ').toUpperCase()}</span></div>{state?.loading&&<p className="api-feedback">Requesting data from the configured source…</p>}{state?.error&&<p className="api-error">{state.error}</p>}{status&&<div className="observation-meta"><span>Provider <b>{status.provider_name}</b></span><span>{status.data_kind==='forecast'?'Forecast valid time':'Data time'} <b>{formatTimestamp(status.observation_timestamp)}</b></span><span>Last success <b>{formatTimestamp(status.last_successful_update)}</b></span><span>Freshness <b>{status.is_fresh===null?'Unknown':status.is_fresh?'Fresh':'Stale'}</b></span></div>}{!state?.loading&&!state?.error&&!rows.length&&<p className="api-feedback">{status?.error_information||'No data available. No demo records were substituted.'}</p>}{status?.error_information&&<p className="api-error">{status.error_information}</p>}{first&&<div className="observation-values">{values.map(([key,value])=><span key={key}>{key.replaceAll('_',' ')} <b>{value} {first.units?.[key]||''}</b></span>)}</div>}{payload?.quality&&<div className="quality-line">Quality · {payload.quality.records_accepted} accepted · {payload.quality.records_persisted} persisted · {payload.quality.records_already_stored} already stored · {payload.quality.records_rejected} rejected · {payload.quality.duplicates_removed} duplicates removed</div>}</div>}
function ObservationFeedStatus({state}){const payload=state?.data;const status=payload?.provider_status;const count=payload?.observations?.length||0;if(state?.loading)return <p className="observation-feed">Checking lightning observation feed…</p>;if(state?.error)return <p className="observation-feed error">Lightning API unavailable: {state.error}</p>;if(!count)return <p className="observation-feed">{status?.provider_name||'No provider'} · {status?.connection_status?.replaceAll('_',' ')||'unavailable'} · last success {formatTimestamp(status?.last_successful_update)} · {status?.error_information||'No observations; no sample strikes substituted.'}</p>;return <p className="observation-feed">{status?.provider_name} · {count} observed lightning records · latest {formatTimestamp(status?.observation_timestamp)} · last success {formatTimestamp(status?.last_successful_update)}</p>}
function LocationSettings({location,setLocation,point,setPoint,meta,setMeta,detect,sharing,setSharing,tracking,setTracking,interval,setIntervalSeconds,farms,saveFarm,selectFarm,clearLocation}){
  const [manual,setManual]=useState({label:'',village:'',mandal:'',district:'',state:'Telangana',latitude:'',longitude:''});
  const [query,setQuery]=useState('');
  const validation=validateCoordinates(manual.latitude,manual.longitude);
  const farmLabel=[manual.village,manual.mandal,manual.district,manual.state].filter(Boolean).join(', ')||manual.label||'Saved farm';
  const matchingFarms=searchSavedFarms(farms,query);
  const applyManual=()=>{if(!validation.valid)return;setPoint({latitude:validation.latitude,longitude:validation.longitude});setLocation(farmLabel);setMeta({source:'manual',accuracy:null,updatedAt:null,error:'',status:'Manual location active; no GPS permission is needed.'});};
  const saveManual=()=>{if(!validation.valid)return;saveFarm({...manual,id:`${validation.latitude},${validation.longitude}`,label:farmLabel,latitude:validation.latitude,longitude:validation.longitude});};
  return <div className="card module-card location-settings"><h2>Location and farm points</h2><p>GPS is requested on app entry, or when you press “Detect my location”. Search for a village, town or district above if you prefer not to grant permission.</p><div className="location-actions"><button className="secondary-btn" type="button" onClick={detect}>Detect my location</button><button className="secondary-btn" type="button" onClick={()=>setTracking(!tracking)}>{tracking?'Stop foreground updates':'Enable foreground updates'}</button><label>Update interval<select value={interval} onChange={event=>setIntervalSeconds(Number(event.target.value))}><option value="30">30 seconds</option><option value="60">1 minute</option><option value="300">5 minutes</option><option value="900">15 minutes</option></select></label></div><div className="location-state"><b>{location||'No location selected'}</b><span>{Number.isFinite(point.latitude)?`${Number(point.latitude).toFixed(5)}, ${Number(point.longitude).toFixed(5)}`:'No coordinates selected'}</span><span>{meta.status}</span>{meta.accuracy!=null&&<span>Accuracy ±{Math.round(meta.accuracy)} m</span>}{meta.updatedAt&&<span>Last location update {formatTimestamp(meta.updatedAt)}</span>}{meta.error&&<span className="api-error">{meta.error}</span>}</div><label className="toggle-row location-toggle"><span>Share selected coordinates with the configured weather provider</span><input type="checkbox" checked={sharing} onChange={event=>setSharing(event.target.checked)}/></label><p>When enabled, coordinates are sent to the backend and may be forwarded to the provider configured by the operator (for example Open-Meteo). Server-side coordinates configured in the backend environment are independent of this browser toggle.</p><div className="location-manual"><h3>Manual village / farm selection</h3><label>Search saved farms<input value={query} onChange={event=>setQuery(event.target.value)} placeholder="Search saved village, mandal or district" /></label>{matchingFarms.length>0&&<div className="saved-farm-list">{matchingFarms.map(farm=><button type="button" key={farm.id} onClick={()=>selectFarm(farm)}>{farm.label}<small>{farm.latitude.toFixed(4)}, {farm.longitude.toFixed(4)}</small></button>)}</div>}<details><summary>Advanced: enter a known farm point (optional)</summary><div className="location-form-grid">{[['village','Village'],['mandal','Mandal'],['district','District'],['state','State'],['latitude','Latitude'],['longitude','Longitude']].map(([key,label])=><label key={key}>{label}<input inputMode={key==='latitude'||key==='longitude'?'decimal':'text'} value={manual[key]} onChange={event=>setManual({...manual,[key]:event.target.value})} /></label>)}</div>{manual.latitude!==''&&manual.longitude!==''&&!validation.valid&&<p className="api-error">{validation.message}</p>}<div className="location-actions"><button className="secondary-btn" type="button" disabled={!validation.valid} onClick={applyManual}>Use manual point</button><button className="primary-btn" type="button" disabled={!validation.valid} onClick={saveManual}>Save farm location</button></div></details></div><button className="clear-location" type="button" onClick={clearLocation}>Clear location data and saved farms</button></div>;
}
function MetricBar({label,value}){return <div className="metric-bar"><div><span>{label}</span><b>{value}%</b></div><i><em style={{width:value+'%'}}/></i></div>}
createRoot(document.getElementById('root')).render(<App/>);
