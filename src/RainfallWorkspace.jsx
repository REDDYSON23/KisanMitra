import React,{useEffect,useRef,useState} from 'react';
const base=(import.meta.env.VITE_API_BASE_URL??'').replace(/\/$/,'');
async function request(path,signal){
 const response=await fetch(base+'/api/v1/rainfall'+path,{signal});
 const data=await response.json();
 if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'Rainfall service unavailable');
 return data;
}
export default function RainfallWorkspace({point={},location=""}){
 const [model,setModel]=useState(null),[infoError,setInfoError]=useState(''),[result,setResult]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 useEffect(()=>{const control=new AbortController();request('/model',control.signal).then(setModel).catch(e=>{if(e.name!=='AbortError')setInfoError(e.message);});return()=>control.abort();},[]);
 const operation=useRef(0);
 async function run(e){e.preventDefault();const id=++operation.current;setBusy(true);setResult(null);setError('');try{const value=await request('/nowcast?'+new URLSearchParams({latitude:point.latitude,longitude:point.longitude}),AbortSignal.timeout(35000));if(id===operation.current)setResult(value);}catch(e){if(id===operation.current)setError(e.message);}finally{if(id===operation.current)setBusy(false);}}
 useEffect(()=>{operation.current++;setResult(null);setError('');setBusy(false);return()=>{operation.current++};},[point.latitude,point.longitude]);
 const fmt=n=>n==null?'—':n.toFixed(3);
 return <div className="fw-stack"><section className="card fw-card"><h2>Rainfall research nowcast · వర్ష అంచనా</h2><p>Experimental 1–3 hour rainfall estimates; available within 25 km of the Hyderabad training grid. Not an official warning or a field-level measurement. / ఇది అధికారిక హెచ్చరిక కాదు.</p>
 <form className="location-form" onSubmit={run}><p>Selected location: {location||'Use GPS or search above.'}</p><button className="primary-btn" disabled={busy||!Number.isFinite(point.latitude)||!Number.isFinite(point.longitude)}>{busy?'Fetching recent model data…':'Run research forecast'}</button></form>
 {error&&<p role="alert">{error}</p>}{result&&<><p>{result.input_source} · as of {new Date(result.input_as_of).toLocaleString()}</p><div className="table-scroll"><table><thead><tr><th>Valid time (local)</th><th>Horizon</th><th>Ridge (mm)</th><th>Persistence (mm)</th></tr></thead><tbody>{result.forecast.map(row=><tr key={row.valid_at}><td>{new Date(row.valid_at).toLocaleString()}</td><td>{row.horizon_hours}h</td><td>{fmt(row.precipitation_mm)}</td><td>{fmt(row.persistence_mm)}</td></tr>)}</tbody></table></div><p>{result.notice}</p></>}</section>
 <section className="card fw-card"><h2>Held-out evaluation · మోడల్ పరీక్ష</h2>{infoError&&<p role="alert">{infoError}</p>}{model?<><p>{model.dataset.source}; grid {model.dataset.grid_latitude}, {model.dataset.grid_longitude}. {model.train_samples.toLocaleString()} training and {model.test_samples.toLocaleString()} held-out examples (test starts {model.test_start.slice(0,10)}).</p><div className="table-scroll"><table><thead><tr><th>Horizon</th><th>Method</th><th>MAE (mm)</th><th>RMSE (mm)</th><th>Wet-hour CSI</th></tr></thead><tbody>{Object.entries(model.evaluation).flatMap(([h,metrics])=>Object.entries(metrics).map(([name,m])=><tr key={h+name}><td>{h}h</td><td>{name}</td><td>{fmt(m.mae_mm)}</td><td>{fmt(m.rmse_mm)}</td><td>{fmt(m.wet_hour_csi)}</td></tr>))}</tbody></table></div><p>Lower MAE/RMSE and higher CSI are better. Wet hour ≥0.1 mm. Reanalysis evaluation does not establish real-world forecast accuracy; recent input comes from a different model product.</p></>:!infoError&&<p>Loading model metadata…</p>}</section></div>;
}
