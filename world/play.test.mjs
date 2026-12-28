import {test} from 'node:test';
import assert from 'node:assert/strict';
import {bundle} from './bundle.mjs';
import {readFileSync} from 'node:fs';
const read=name=>readFileSync(new URL(name,import.meta.url),'utf8');

test('offline builds include both manual controllers, vehicle rigs and camera updates',()=>{
  const shell=bundle();
  for(const name of ['marindiDrive','marindiFlightControls','marindiPlane','marindiCarBody','marindiCarView']){
    assert.ok(shell.includes('globalThis.'+name+'='),name);
    assert.ok(shell.indexOf('globalThis.'+name+'=')<shell.lastIndexOf('worldScene('));
  }
  assert.match(read('scene.js'),/carView\?\.\(p,camera,t\)/);
  assert.match(read('app.js'),/p\.flight/);
  assert.match(read('travel.js'),/drive\.step\(p,input,dt\)/);
});

test('the stamp trail is optional, wired into free play, and accessible on touch screens',()=>{
  const shell=bundle();
  for(const name of ['trailStart','trailGo','trailClose','trailStamps','steerLeft','steerRight','climb','descend','boost','brake']){
    assert.ok(shell.includes('id="'+name+'"'),name);
  }
  assert.ok(shell.includes('globalThis.worldDiscoveryMarker='));
  assert.ok(shell.includes('trail.update(p,dt,'));
  assert.ok(shell.includes('marker.update('));
  assert.ok(shell.includes('trail.nearby()'));
  assert.ok(shell.includes('globalThis.worldVisitors?.'));
  assert.ok(!shell.includes('id="actorFile"'));
});
