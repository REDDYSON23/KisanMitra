import React from 'react';
import {CloudSun,CloudRain,Cloud,Wind,Satellite,Radio,Zap,Globe2,Activity,Compass} from 'lucide-react';
import './weather-live.css';
const icons={radar:Radio,storm:Wind,satellite:Satellite,lightning:Zap,nwp:Globe2,nowcast:Activity,analysis:Compass,rain:CloudRain,cloud:Cloud,clear:CloudSun,unknown:CloudSun};
export function forecastScene(row){
 if(!row)return 'unknown';
 if(Number.isFinite(row.precipitation_mm)&&row.precipitation_mm>0.1)return 'rain';
 if(Number.isFinite(row.cloud_cover_pct))return row.cloud_cover_pct>=60?'cloud':'clear';
 return 'unknown';
}
export function WeatherVisual({kind='unknown',compact=false}){
 const Icon=icons[kind]||CloudSun;
 return <div className={'wv-visual wv-'+kind+(compact?' wv-compact':'')} aria-hidden="true"><div className="wv-orbit wv-orbit-outer"/><div className="wv-orbit wv-orbit-inner"/><div className="wv-signal"/><div className="wv-center"><Icon strokeWidth={1.45}/></div>{kind==='rain'&&<div className="wv-rain">{Array.from({length:7},(_,i)=><i key={i} style={{'--i':i}}/>)}</div>}{kind==='storm'&&<div className="wv-wind"><i/><i/><i/></div>}<div className="wv-particles"><i/><i/><i/></div></div>
}
export function WeatherHero({kind,title,description,eyebrow,children}){
 return <section className={'wx-hero wx-'+kind}><div className="wx-hero-copy">{eyebrow&&<span className="wx-eyebrow">{eyebrow}</span>}<h2>{title}</h2><p>{description}</p>{children&&<div className="wx-hero-actions">{children}</div>}</div><WeatherVisual kind={kind}/></section>
}
