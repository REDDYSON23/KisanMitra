import test from 'node:test';
import assert from 'node:assert/strict';
import {tilePoint,trackPlot,radarStatus,ageMinutes,readyPoint} from './liveWeather.js';
test('map projection retains the selected farm within the correct radar tile',()=>{
 const [x,y]=tilePoint(18,79.58,92,57,7);
 assert.ok(Math.abs(x-.2951111)<.001);assert.ok(Math.abs(y-.4920498)<.001);assert.equal(readyPoint({latitude:90,longitude:79}),false);
});
test('radar timestamps preserve freshness rather than labeling every retrieved image live',()=>{
 const now=Date.parse('2026-12-28T11:00:00Z');
 assert.equal(radarStatus({latest_frame:'2026-12-28T10:50:00Z'},now),'recent');
 assert.equal(radarStatus({latest_frame:'2026-12-28T10:30:00Z'},now),'delayed');
 assert.equal(radarStatus({latest_frame:'2026-12-28T08:00:00Z'},now),'expired');
 assert.equal(radarStatus({latest_frame:'2026-12-28T11:15:00Z'},now),'unavailable');
 assert.equal(ageMinutes('invalid',now),null);
});
test('storm plot uses actual positions and unwraps the antimeridian',()=>{
 const points=[{latitude:0,longitude:179,time:'a'},{latitude:1,longitude:-179,time:'b'}];
 const plot=trackPlot(points);assert.equal(plot.length,2);assert.equal(plot[0].longitude,179);assert.ok(plot[1].x>plot[0].x);assert.ok(plot[1].y<plot[0].y);assert.equal(plot[0].time,'a');
 assert.deepEqual(trackPlot([]),[]);
});
