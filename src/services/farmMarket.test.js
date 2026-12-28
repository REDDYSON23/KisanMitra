import test from 'node:test';
import assert from 'node:assert/strict';
import {CROPS,cropMatches,cropFilter,cropName} from '../data/farmCrops.js';
import {filterMarketRows,marketStatus,stateForFarm,validMarketRecords,MARKET_REFRESH_MS} from './farmMarket.js';
const row=(commodity,modal_price,extra={})=>({state:'Telangana',district:'Warangal',market:'Market A',commodity,variety:'Local',grade:'FAQ',arrival_date:'2026-12-28',min_price:modal_price-10,modal_price,max_price:modal_price+10,...extra});
test('expanded crop catalogue is searchable in three languages; other crops remain selectable',()=>{
 assert.equal(Object.keys(CROPS).length,39);
 assert.equal(cropFilter('వరి')[0][0],'paddy');
 assert.equal(cropFilter('मिर्च')[0][0],'chilli');
 assert.equal(cropName('groundnut','te'),'వేరుశెనగ');
 assert.ok(cropFilter('','Pulses').some(([key])=>key==='redgram'));
 assert.ok(CROPS.other);
});
test('crop matching does not confuse processed commodities or separate crops',()=>{
 assert.ok(cropMatches('paddy','Paddy(Fine/Superfine/Grade A)'));
 assert.equal(cropMatches('paddy','Rice'),false);
 assert.ok(cropMatches('chilli','Dry Chillies'));assert.ok(cropMatches('chilli','Chili Red'));
 assert.ok(cropMatches('redgram','Red gram/Arhar/Tur(whole)'));
 assert.equal(cropMatches('bengalgram','Red gram/Arhar/Tur(whole)'),false);
 assert.equal(cropMatches('blackgram','Black Gram Dal(Urd Dal)'),false);
 assert.equal(cropMatches('cotton','Cotton Seed'),false);
});
test('all published commodities are retained and exact district, commodity, crop and price filters work',()=>{
 const rows=[row('Paddy(Common)',2000),row('Green Chilli',4000),row('Wood',800),row('Paddy(Common)',2100,{district:'Nizamabad'}),row('Green Chilli',3000,{variety:'Red',arrival_date:'2026-12-27'})];
 assert.equal(filterMarketRows(rows).length,5);
 assert.deepEqual(filterMarketRows(rows,{crop:'paddy',district:'Nizamabad'}).map(r=>r.modal_price),[2100]);
 assert.deepEqual(filterMarketRows(rows,{commodity:'Green Chilli',sort:'low'}).map(r=>r.modal_price),[3000,4000]);
 assert.equal(filterMarketRows(rows,{query:'red'})[0].variety,'Red');
 assert.equal(rows[0].commodity,'Paddy(Common)');
});
test('wrong regions, invalid prices and cached records never masquerade as current data',()=>{
 const good=row('Cotton',5000),bad=row('Cotton',4000,{min_price:5000}),other=row('Tomato',1000,{state:'Andhra Pradesh'});
 assert.deepEqual(validMarketRecords({state:'Telangana',records:[good,bad,other]},'Telangana'),[good]);
 assert.throws(()=>validMarketRecords({state:'Andhra Pradesh',records:[other]},'Telangana'));
 assert.equal(marketStatus({records:[good],status:'cached'}),'Last verified published prices');
 assert.equal(marketStatus({records:[good],status:'available'},'offline'),'Last verified published prices');
 assert.equal(marketStatus({records:[],status:'available'}),'No published prices received');
 assert.equal(MARKET_REFRESH_MS,3600000);
});
test('farm state can be inferred from exact provided location labels without claiming nearest mandi',()=>{
 assert.equal(stateForFarm(null,'Warangal, Telangana, India',['Telangana','Andhra Pradesh']),'Telangana');
 assert.equal(stateForFarm('Andhra Pradesh','Farm',['Telangana','Andhra Pradesh']),'Andhra Pradesh');
 assert.equal(stateForFarm(null,'Farm',['Telangana','Andhra Pradesh']),'');
});
