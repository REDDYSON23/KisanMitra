import React,{useEffect,useState} from 'react';
import {Radio,MapPin,Pause,Play,RefreshCw,Clock,ExternalLink,Navigation,Info} from 'lucide-react';
import {readyPoint,tilePoint,radarStatus,useLiveResource} from './services/liveWeather';
import {formatIST,number} from './services/farmWeather';
import './weather-live.css';

const tPath=(positions,d)=>positions.map(p=>tilePoint(p[0],p[1],d.x,d.y,d.zoom).map(v=>v*100).join(',')).join(' ');
export function RadarTracks({tracks,data}){
 return <div className="wx-track-list">{tracks.map((t,i)=><details key={i}><summary>Echo cluster {i+1} · approx. {number(t.speed_kmh,' km/h')}</summary><p>Composite frame motion estimate · {t.frames} frames · peak sampled {t.dbz} dBZ · {t.point_count} sampled pixels.</p><p>Latest centroid: {t.to.map(v=>v.toFixed(3)).join(', ')} · {formatIST(t.to_time)} IST</p>{t.bearing_deg!=null&&<p>Estimated bearing {t.bearing_deg}°</p>}<p>Not a confirmed thunderstorm, arrival time or official warning.</p></details>)}</div>;
}
export default function LiveRadarPanel({point={},location='',showTracks=true}){
 const ready=readyPoint(point),path=ready?'/radar?'+new URLSearchParams({latitude:point.latitude.toFixed(3),longitude:point.longitude.toFixed(3)}):null;
 const {data,busy,error,clock,refresh}=useLiveResource(path,300000);
 const [index,setIndex]=useState(0),[playing,setPlaying]=useState(false),[mapError,setMapError]=useState(false),[imageError,setImageError]=useState(false);
 const frames=data?.frames||[],status=radarStatus(data,clock),visible=frames.length>0&&status!=='expired'&&status!=='unavailable',frame=frames[Math.min(index,frames.length-1)];
 useEffect(()=>{setIndex(Math.max(0,frames.length-1));setPlaying(false);setMapError(false);setImageError(false)},[data?.latest_frame,data?.x,data?.y]);
 useEffect(()=>{setImageError(false)},[frame?.time]);
 useEffect(()=>{if(!playing||!visible||frames.length<2)return;const id=window.setInterval(()=>{if(!document.hidden)setIndex(i=>(i+1)%frames.length)},1000);return()=>clearInterval(id)},[playing,visible,frames.length]);
 const latest=index===frames.length-1,tracks=status==='recent'?data?.tracks||[]:[];
 return <section className="card fw-card wx-radar">
 <div className="wx-section-head"><div><h2><Radio size={22}/> Recent radar playback</h2><p>{location||'Select a village or GPS location'}</p></div><span className={'wx-badge '+(status==='recent'&&!error?'wx-good':'')}>{busy?'Checking imagery…':status==='recent'?'Recent composite':status==='delayed'?'Delayed imagery':status==='expired'?'Expired imagery':ready?'No imagery yet':'Choose location'}</span></div>
 {visible?<><div className="wx-radar-layout"><div className="wx-map-panel"><div className="wx-map-square">
 {!mapError&&<img className="wx-base-map" src={'https://tile.openstreetmap.org/'+data.zoom+'/'+data.x+'/'+data.y+'.png'} alt="OpenStreetMap regional map" onError={()=>setMapError(true)}/>}
 {frame&&!imageError&&<img className="wx-radar-image" key={frame.time} src={frame.image} alt="RainViewer radar reflectivity composite frame" onError={()=>setImageError(true)}/>}
 {mapError&&<span className="wx-map-note">Basemap unavailable · geographic radar grid retained</span>}
 <svg className="wx-track-overlay" viewBox="0 0 100 100" aria-hidden="true">{latest&&showTracks&&tracks.map((t,i)=>{const [x,y]=tilePoint(t.to[0],t.to[1],data.x,data.y,data.zoom);return <g key={i}><polyline points={tPath(t.history.map(h=>h.position),data)} fill="none" stroke="#ffdb77" strokeWidth=".75" strokeLinecap="round"/><circle cx={x*100} cy={y*100} r="1.3" fill="#ffca5c" stroke="#3a2208" strokeWidth=".4"/></g>})}</svg>
 <div className="wx-farm-marker" style={{left:(data.selected_pixel.x*100)+'%',top:(data.selected_pixel.y*100)+'%'}}><MapPin size={24}/><span>Selected location</span></div>
 <span className="wx-map-time">{frame?formatIST(frame.time,true)+' IST':'—'}</span>
 </div><small className="wx-map-credit"><a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap contributors</a> · <a href="https://www.rainviewer.com/" target="_blank" rel="noreferrer">Weather data by RainViewer</a></small></div>
 <div className="wx-map-insights"><div><small>Selected frame generated</small><strong>{formatIST(frame?.time)} IST</strong></div><div><small>Mapped radar coverage</small><strong>{data.coverage_at_location===true?'Location inside mapped coverage':data.coverage_at_location===false?'Location outside mapped coverage':'Coverage not verified'}</strong><p>Coverage mask does not prove a radar is operating.</p></div><div><small>Latest rendered echo tracks</small><strong>{showTracks?tracks.length+' candidates':'See Storm Tracking'}</strong><p>Actual composite pixels only; no arrival prediction.</p></div><div><small>Data source</small><strong>RainViewer</strong><p>Generation time may differ from individual radar scans.</p></div></div></div>
 <div className="wx-timeline"><button aria-label={playing?'Pause radar animation':'Play radar animation'} disabled={frames.length<2} onClick={()=>setPlaying(v=>!v)}>{playing?<Pause size={17}/>:<Play size={17}/>} {playing?'Pause':'Play'}</button><input aria-label="Radar frame" type="range" min="0" max={Math.max(0,frames.length-1)} value={Math.min(index,frames.length-1)} onChange={e=>{setPlaying(false);setIndex(Number(e.target.value));setImageError(false)}}/><span>{Math.min(index+1,frames.length)}/{frames.length}</span><button className="km-secondary" onClick={refresh} disabled={busy}><RefreshCw size={16}/> Refresh</button></div>
 <div className="wx-legend"><span>Composite colors</span><i style={{background:'#478fc4'}}/> Lower echoes <i style={{background:'#ffaa00'}}/> Stronger <i style={{background:'#c10000'}}/> High reflectivity <i style={{background:'#ffaaff'}}/> Very high · no severity determination</div>
 {imageError&&<p className="km-notice">The selected frame could not be rendered. Refresh or use official IMD radar.</p>}{showTracks&&tracks.length>0&&<RadarTracks tracks={tracks} data={data}/>}
 {showTracks&&tracks.length===0&&<p className="km-notice">No qualifying recent composite echo tracks were produced in this tile. Strong-echo analysis is limited to sampled 40–64 dBZ colors. This is not a clearance or proof of calm weather.</p>}
 {data.failed_frames>0&&<p className="km-notice">Some radar frames were unavailable; motion estimates may be omitted.</p>}</>:<div className="wx-empty"><Radio size={32}/><strong>{busy?'Retrieving actual radar frames…':ready?'No recent radar imagery received':'Choose your farm location above'}</strong><p>{ready?'Use the official radar map if the public imagery feed is delayed or unavailable.':'Radar frames follow your selected farm, not a fixed example location.'}</p><button disabled={!ready||busy} onClick={refresh}><RefreshCw size={16}/> Check imagery</button></div>}
 {error&&<p role="status" className="km-notice warning">{error}</p>}
 <div className="wx-foot"><span><Clock size={15}/> Checks every 5 minutes while visible · {data?'Provider checked '+formatIST(data.checked_at)+' IST':'No provider check received'}</span><a href="https://mausam.imd.gov.in/responsive/radar.php" target="_blank" rel="noreferrer">Official IMD radar <ExternalLink size={15}/></a></div>
 </section>
}
