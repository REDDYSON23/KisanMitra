import test from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {createServer} from 'vite';

test('farmer routes render distinct workflows without repeating the overview or login',async()=>{
 const original=Object.getOwnPropertyDescriptor(globalThis,'sessionStorage');
 Object.defineProperty(globalThis,'sessionStorage',{configurable:true,value:{getItem:()=>null}});
 let server;
 try{
  server=await createServer({server:{middlewareMode:true},appType:'custom'});
  const {default:Farm}=await server.ssrLoadModule('/src/FarmWorkspace.jsx');
  const expected={'Home':'Plan your day','Forecast & Timeline':'How to read your forecast','Farmer Advisory':'Plan field activities','Irrigation Guide':'Rain and moisture check','Alerts & Notifications':'Saved planning flags','Community Reports':'Private field diary','Reports & Download':'Export your farm records','Live Weather Map':'Location on map'};
  for(const [active,heading] of Object.entries(expected)){
   const html=renderToStaticMarkup(React.createElement(Farm,{active,point:{},language:'en'}));
   assert.ok(html.includes(heading),active+' must render '+heading);
   if(active!=='Home')assert.ok(!html.includes('Plan your day'),active+' must not repeat the overview');
   if(['Home','Forecast & Timeline','Farmer Advisory','Irrigation Guide','Live Weather Map'].includes(active))assert.ok(!html.includes('Password (10+ characters)'),active+' should not require a sign-in form');
  }
  const {default:MyFarms}=await server.ssrLoadModule('/src/MyFarms.jsx');
  const farms=renderToStaticMarkup(React.createElement(MyFarms));
  for(const heading of ['Every field. One dashboard.','Add a farm','Weather for this farm','Stored in this browser only'])assert.ok(farms.includes(heading),heading);
  assert.ok(!farms.includes('Password (10+ characters)'));
  assert.match(farms,/Mandi prices/);assert.match(farms,/All commodities/);
  const advice=renderToStaticMarkup(React.createElement(Farm,{active:'Farmer Advisory',point:{},language:'en',initialCrop:'tomato',initialStage:'flowering'}));
  for(const label of ['Choose your crop','Field checklist','Weather-based planning','Mandi prices','Tomato prices','Recorded crop stage: Flowering'])assert.ok(advice.includes(label),label);
  assert.ok(!advice.includes('Published government prices'),'unloaded price data must not be represented as available');
  const {default:Storm}=await server.ssrLoadModule('/src/StormWorkspace.jsx');
  const storm=renderToStaticMarkup(React.createElement(Storm));
  assert.match(storm,/Recent radar playback/);assert.match(storm,/Reported severe storms worldwide/);
  const {default:Technical}=await server.ssrLoadModule('/src/TechnicalWorkspace.jsx');
  for(const [active,title] of Object.entries({'Multi-Radar':'Radar explorer','Satellite Data':'IMD satellite imagery','Lightning Data':'Official lightning information','NWP Model Data':'Location-aware hourly model output','Expert Analysis':'Research workflow','Data Sources':'Public weather integrations'})){
   const markup=renderToStaticMarkup(React.createElement(Technical,{active,point:{},choose:()=>{}}));assert.ok(markup.includes(title),active);
  }
  const {default:Rainfall}=await server.ssrLoadModule('/src/RainfallWorkspace.jsx');assert.match(renderToStaticMarkup(React.createElement(Rainfall)),/Next three forecast hours/);
 }finally{await server?.close();if(original)Object.defineProperty(globalThis,'sessionStorage',original);else delete globalThis.sessionStorage;}
});
