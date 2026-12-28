import React,{useEffect,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {Activity, Bell, CloudRain, Compass, Droplets, Gauge, Globe2, Home, Leaf, MapPin, Menu, Navigation, Radio, Satellite, Settings, Shield, Sprout, Waves, X, Zap, Clock3, BarChart3, FileText, ChevronDown, UserRound} from 'lucide-react';
import LocationPicker from './LocationPicker';
import MarketWorkspace from './MarketWorkspace';
import RainfallWorkspace from './RainfallWorkspace';
import StormWorkspace from './StormWorkspace';
import FarmWorkspace from './FarmWorkspace';
import MyFarms from './MyFarms';
import TechnicalWorkspace from './TechnicalWorkspace';
import {getActiveLabel,routeByLabel,titleByLabel} from './routing';
import {classifyLocationError,getSmartPosition,distanceMeters,upsertSavedFarm,watchBrowserPosition} from './services/location';
import './api-status.css';
import './farm-workspace.css';
import './friendly.css';

const primary=[['Home',Home],['Forecast & Timeline',CloudRain],['Farmer Advisory',Sprout],['Crop Management',Leaf],['Irrigation Guide',Droplets],['Market Prices',BarChart3]];
const personal=[['Alerts & Notifications',Bell],['Community Reports',FileText],['Reports & Download',Gauge],['Livestock Care',Shield],['Settings',Settings]];
const research=[['Live Weather Map',MapPin],['Multi-Radar',Radio],['Satellite Data',Satellite],['Lightning Data',Zap],['NWP Model Data',Globe2],['AI Nowcasting',Activity],['Storm Tracking',Navigation],['Expert Analysis',Compass],['Data Sources',Gauge]];
const descriptions={
 Home:'Your weather, field planning and mandi prices in one place.',
 'Forecast & Timeline':'See expected rain, temperature and wind over the next 24 hours.',
 'Farmer Advisory':'Weather-based field checks for your selected crop.',
 'Crop Management':'Save your farms and check their forecast.',
 'Irrigation Guide':'Check forecast rain and soil moisture before watering.',
 'Market Prices':'Compare published wholesale prices by location and crop.',
 'Alerts & Notifications':'Review saved farm planning flags and official warnings.',
 'Community Reports':'Keep a private diary of your field observations.',
 'Reports & Download':'Export your personal farm records.',
 'Livestock Care':'General preparation for changing weather.',
 'Settings':'Manage language, location and privacy preferences.',
 'Live Weather Map':'View your selected farm location and local forecast.',
 'Multi-Radar':'Research radar inputs and coverage.',
 'Satellite Data':'Satellite observations and official imagery links.',
 'Lightning Data':'Lightning observation feed and official weather resources.',
 'NWP Model Data':'Numerical model data and provenance.',
 'AI Nowcasting':'Experimental rainfall research model and evaluation.',
 'Storm Tracking':'Experimental radar echo tracking.',
 'Expert Analysis':'Technical overview of data availability.',
 'Data Sources':'Check connected and pending weather data providers.'
};
const shortNames={'Home':'Overview','Forecast & Timeline':'Weather forecast','Farmer Advisory':'Farm advice','Crop Management':'My farms','Irrigation Guide':'Irrigation','Market Prices':'Mandi prices','Alerts & Notifications':'Planning alerts','Community Reports':'Field diary','Reports & Download':'Downloads'};
const translations={
 te:{Home:'అవలోకనం','Forecast & Timeline':'వాతావరణం','Farmer Advisory':'వ్యవసాయ సూచనలు','Crop Management':'నా పొలాలు','Irrigation Guide':'నీటి పారుదల','Market Prices':'మార్కెట్ ధరలు','Alerts & Notifications':'హెచ్చరికలు','Community Reports':'పొలం డైరీ','Reports & Download':'నివేదికలు','Livestock Care':'పశువుల సంరక్షణ',Settings:'సెట్టింగ్‌లు'},
 hi:{Home:'अवलोकन','Forecast & Timeline':'मौसम पूर्वानुमान','Farmer Advisory':'खेती के सुझाव','Crop Management':'मेरे खेत','Irrigation Guide':'सिंचाई','Market Prices':'मंडी भाव','Alerts & Notifications':'सूचनाएं','Community Reports':'खेत डायरी','Reports & Download':'रिपोर्ट','Livestock Care':'पशु देखभाल',Settings:'सेटिंग्स'}
};
const farmPages=new Set([...primary.map(x=>x[0]),'Live Weather Map','Alerts & Notifications','Community Reports','Reports & Download'].filter(x=>x!=='Market Prices'));
const readFarms=()=>{try{return JSON.parse(localStorage.getItem('kisanmitra.savedFarms')||'[]')}catch{return[]}};
const readLanguage=()=>{try{const v=localStorage.getItem('km-language');return ['en','te','hi'].includes(v)?v:'en'}catch{return'en'}};
const initialMeta={source:'manual',accuracy:null,updatedAt:null,error:'',status:'Choose GPS or search for your village.'};
const base=(import.meta.env.VITE_API_BASE_URL??'').replace(/\/$/,'');
function App(){
 const [active,setActive]=useState(()=>getActiveLabel(window.location.pathname)),[mobileMenu,setMobileMenu]=useState(false),[researchOpen,setResearchOpen]=useState(()=>research.some(([n])=>n===getActiveLabel(window.location.pathname)));
 const [language,setLanguage]=useState(readLanguage),[point,setPoint]=useState({}),[loc,setLoc]=useState(''),[locationMeta,setLocationMeta]=useState(initialMeta),[marketState,setMarketState]=useState(null),[sharing,setSharing]=useState(false),[tracking,setTracking]=useState(false),[visible,setVisible]=useState(()=>!document.hidden),[savedFarms,setSavedFarms]=useState(readFarms);
 const requestId=useRef(0),lookedUp=useRef(''),reverseAttempt=useRef({key:'',time:0}),lastPoint=useRef({}),mainRef=useRef(null);
 const ready=Number.isFinite(point.latitude)&&Number.isFinite(point.longitude);
 const name=n=>translations[language]?.[n]||shortNames[n]||titleByLabel[n]||n;
 function choose(n){window.history.pushState({},'',routeByLabel[n]||'/');setActive(n);setMobileMenu(false);window.scrollTo({top:0,behavior:'instant'});}
 useEffect(()=>{const sync=()=>{const n=getActiveLabel(window.location.pathname);setActive(n);if(research.some(([x])=>x===n))setResearchOpen(true)};window.addEventListener('popstate',sync);return()=>window.removeEventListener('popstate',sync)},[]);
 useEffect(()=>{if(research.some(([x])=>x===active))setResearchOpen(true);document.title=name(active)+' | KisanMitra AI'},[active,language]);
 useEffect(()=>{try{localStorage.setItem('km-language',language)}catch{}document.documentElement.lang=language},[language]);
 async function reverse(p,id){
  const rounded=p.latitude.toFixed(2)+','+p.longitude.toFixed(2);
  if(lookedUp.current===rounded||(reverseAttempt.current.key===rounded&&Date.now()-reverseAttempt.current.time<60000))return;
  reverseAttempt.current={key:rounded,time:Date.now()};
  try{const r=await fetch(base+'/api/v1/locations/reverse?'+new URLSearchParams({latitude:p.latitude.toFixed(2),longitude:p.longitude.toFixed(2)}),{signal:AbortSignal.timeout(10000)});if(!r.ok)return;const d=await r.json();if(id===requestId.current&&d.label&&lastPoint.current.latitude?.toFixed(2)+','+lastPoint.current.longitude?.toFixed(2)===rounded){lookedUp.current=rounded;setLoc(d.label+' (GPS area)');setMarketState(d.state||null)}}catch{}
 }
 async function detectLocation(fresh=true){
  const id=++requestId.current;setTracking(false);setLocationMeta(m=>({...m,error:'',status:'Waiting for GPS permission…',acquiring:true}));
  try{const pos=await getSmartPosition(fresh);if(id!==requestId.current)return;const p={latitude:pos.coords.latitude,longitude:pos.coords.longitude};lookedUp.current='';reverseAttempt.current={key:'',time:0};lastPoint.current=p;setPoint(p);setLoc('Current GPS location');setMarketState(null);setSharing(true);setLocationMeta({source:'gps',accuracy:pos.coords.accuracy,updatedAt:new Date(pos.timestamp||Date.now()).toISOString(),error:'',status:'GPS location selected.'});reverse(p,id);}
  catch(e){if(id===requestId.current)setLocationMeta(m=>({...m,error:classifyLocationError(e),status:'Search for your location instead.',acquiring:false}));}
 }
 useEffect(()=>{detectLocation(false);return()=>{requestId.current++}},[]);
 useEffect(()=>{const update=()=>setVisible(!document.hidden);document.addEventListener('visibilitychange',update);return()=>document.removeEventListener('visibilitychange',update)},[]);
 useEffect(()=>{if(!tracking||!sharing||!visible)return;let last=0;const stop=watchBrowserPosition(pos=>{if(Date.now()-last<60000)return;last=Date.now();const p={latitude:pos.coords.latitude,longitude:pos.coords.longitude};const changed=distanceMeters(lastPoint.current,p)>=Math.max(300,Math.min(pos.coords.accuracy||300,1000));if(changed){lastPoint.current=p;setPoint(p);setLoc('Current GPS location');setMarketState(null);}setLocationMeta({source:'gps',accuracy:pos.coords.accuracy,updatedAt:new Date(pos.timestamp||Date.now()).toISOString(),error:'',status:'GPS updates active.'});reverse(lastPoint.current,requestId.current);},e=>{setTracking(false);setLocationMeta(m=>({...m,error:classifyLocationError(e),status:'GPS tracking stopped.'}))},{enableHighAccuracy:false,maximumAge:60000,timeout:20000});return stop;},[tracking,sharing,visible]);
 function toggleTracking(){if(tracking){setTracking(false);return;}if(!ready||locationMeta.source!=='gps'){detectLocation(true).then(()=>{});return;}setTracking(true);}
 function selectPlace(p){requestId.current++;setTracking(false);lastPoint.current={latitude:p.latitude,longitude:p.longitude};setPoint(lastPoint.current);setLoc(p.label);setMarketState(p.state||null);setSharing(true);setLocationMeta({source:'search',accuracy:null,updatedAt:null,error:'',status:'Selected place'});}
 function savePoint(){if(!ready)return;const record={id:point.latitude+','+point.longitude,label:loc||'Saved farm',latitude:point.latitude,longitude:point.longitude,state:marketState};const next=upsertSavedFarm(savedFarms,record);setSavedFarms(next);try{localStorage.setItem('kisanmitra.savedFarms',JSON.stringify(next))}catch{}}
 function clear(){requestId.current++;setTracking(false);setPoint({});lastPoint.current={};setLoc('');setSharing(false);setMarketState(null);setSavedFarms([]);setLocationMeta(initialMeta);try{localStorage.removeItem('kisanmitra.savedFarms');localStorage.removeItem('kisanmitra.weatherPoint')}catch{}}
 const menuGroup=items=>items.map(([n,I])=><button key={n} type="button" className={active===n?'selected':''} aria-current={active===n?'page':undefined} onClick={()=>choose(n)}><I size={19}/><span>{name(n)}</span></button>);
 const weatherPoint=sharing?point:{};
 const [adviceSelection,setAdviceSelection]=useState({crop:'paddy',stage:'unknown'});
 return <div className="app km-app">
 <a href="#main-content" className="km-skip">Skip to content</a>
 {mobileMenu&&<button className="km-overlay" aria-label="Close menu" onClick={()=>setMobileMenu(false)}/>}
 <aside className={'sidebar '+(mobileMenu?'opened':'')}><div className="brand"><span className="brandmark"><Sprout size={31}/></span><div><b>KisanMitra AI</b><small>Weather-ready farms</small></div><button className="close-menu" aria-label="Close menu" onClick={()=>setMobileMenu(false)}><X/></button></div>
 <nav aria-label="Main navigation"><div className="nav-label">DAILY FARMING</div>{menuGroup(primary)}<div className="nav-label">YOUR FARM</div>{menuGroup(personal)}<button className="km-nav-expand" type="button" aria-expanded={researchOpen} onClick={()=>setResearchOpen(v=>!v)}><Compass size={19}/><span>Advanced weather tools</span><ChevronDown size={16} className={researchOpen?'rotated':''}/></button>{researchOpen&&<div className="km-advanced-nav">{menuGroup(research)}</div>}</nav><div className="sidebar-bottom"><Sprout size={18}/> <span>Plan with trusted data</span></div></aside>
 <main className="main" id="main-content" ref={mainRef}><header className="topbar"><button className="hamb" aria-label="Open menu" aria-expanded={mobileMenu} onClick={()=>setMobileMenu(true)}><Menu/></button><div className="head-brand"><Sprout/><b>KisanMitra AI</b></div><div className="km-header-label">Farm workspace</div><div className="head-actions"><label className="km-language"><span>Language</span><select aria-label="Language" value={language} onChange={e=>setLanguage(e.target.value)}><option value="en">English</option><option value="te">తెలుగు</option><option value="hi">हिन्दी</option></select></label><button className="iconbtn" aria-label="Planning alerts" onClick={()=>choose('Alerts & Notifications')}><Bell/></button><button className="iconbtn" aria-label="Account and farms" onClick={()=>choose('Crop Management')}><UserRound/></button></div></header>
 <div className="page"><div className="welcome"><div><h1>{name(active)}</h1><p>{descriptions[active]||'Choose a page from the navigation.'}</p></div></div>
 {active!=='Not Found'&&<LocationPicker location={loc} point={point} meta={locationMeta} onGPS={detectLocation} onSelect={selectPlace} sharing={sharing} tracking={tracking} onTracking={toggleTracking} onSave={savePoint} savedPlaces={savedFarms}/>}
 {active==='Crop Management'?<MyFarms point={point} location={loc} sharing={sharing} choose={choose} onUseFarm={selectPlace} language={language} selectedState={marketState} onAdvice={(field)=>{setAdviceSelection({crop:field?.crop||'paddy',stage:field?.crop_stage||'unknown'});if(field&&Number.isFinite(field.latitude)&&Number.isFinite(field.longitude))selectPlace({...field,label:field.location_label||field.name});choose('Farmer Advisory');}}/>:active==='Market Prices'?<MarketWorkspace selectedState={marketState}/>:active==='Storm Tracking'?<StormWorkspace point={weatherPoint} location={loc} choose={choose}/>:active==='AI Nowcasting'?<RainfallWorkspace point={weatherPoint} location={loc} choose={choose}/>:farmPages.has(active)?<FarmWorkspace active={active} point={weatherPoint} location={loc} choose={choose} language={language} selectedState={marketState} initialCrop={adviceSelection.crop} initialStage={adviceSelection.stage}/>:active==='Settings'?<section className="card fw-card km-settings"><h2>Location and privacy</h2><p>Location is used only for your selected weather request. GPS requires browser permission. Search works without GPS access.</p><label className="km-toggle"><span>Share selected location with weather services</span><input type="checkbox" checked={sharing} onChange={e=>{setSharing(e.target.checked);if(!e.target.checked)setTracking(false)}}/></label><label className="km-toggle"><span>Update GPS while this page is open</span><input type="checkbox" checked={tracking} disabled={!sharing||locationMeta.source!=='gps'} onChange={e=>setTracking(e.target.checked)}/></label><div className="fw-actions"><button onClick={savePoint} disabled={!ready}>Save selected location in this browser</button><button className="km-secondary" onClick={clear}>Clear location data</button></div><h3>Saved places</h3>{savedFarms.length?savedFarms.map(f=><button key={f.id} type="button" className="km-secondary" onClick={()=>selectPlace(f)}>{f.label}</button>):<p>No places saved yet.</p>}<p>Language selection translates main navigation and key headings. Some technical content remains in English.</p></section>:active==='Livestock Care'?<section className="card fw-card"><h2>Weather preparation for livestock</h2><div className="km-quick-grid">{[['Heat','Provide clean drinking water, shade and ventilation.'],['Rain and wind','Check drainage and secure shelter before unstable weather.'],['Thunderstorms','Follow official warnings and use appropriate shelter.']].map(([h,d])=><div className="km-metric" key={h}><Shield size={23}/><div><strong>{h}</strong><small>{d}</small></div></div>)}</div><p>These are general preparedness tips, not veterinary treatment instructions.</p><button onClick={()=>choose('Forecast & Timeline')}>View local weather</button></section>:active==='Not Found'?<section className="card fw-card"><h2>We couldn't find that page</h2><button onClick={()=>choose('Home')}>Return to overview</button></section>:<TechnicalWorkspace active={active} point={weatherPoint} location={loc} choose={choose}/>}
 </div></main>
 <nav className="km-bottom-nav" aria-label="Quick navigation">{primary.slice(0,2).concat([primary[5],primary[3]]).map(([n,I])=><button className={active===n?'selected':''} key={n} aria-current={active===n?'page':undefined} onClick={()=>choose(n)}><I size={20}/><span>{n==='Forecast & Timeline'?'Weather':n==='Market Prices'?'Market':n==='Crop Management'?'Farms':'Home'}</span></button>)}<button onClick={()=>setMobileMenu(true)}><Menu size={20}/><span>More</span></button></nav>
 </div>;
}
createRoot(document.getElementById('root')).render(<App/>);
