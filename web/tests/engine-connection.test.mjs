import test from 'node:test';
import assert from 'node:assert/strict';
import {engineURL,researchReady,validDashboardPassword} from '../lib/engine-connection.mjs';

test('configured dashboard credentials remain compatible; missing credentials fail closed',()=>{
  for(const value of [undefined,null,'',123])assert.equal(validDashboardPassword(value),false);
  assert.equal(validDashboardPassword('abc'),true); // Synthetic short legacy credential.
  assert.equal(validDashboardPassword('local-preview-only'),true);
});

test('research health does not require paper brokerage or qualification',()=>{
  assert.equal(researchReady(true,true,{research_ready:true,broker_status:'disconnected',paper_execution_enabled:false}),true);
  assert.equal(researchReady(true,false,{research_ready:true}),false);
  assert.equal(researchReady(false,true,{research_ready:true}),false);
  assert.equal(researchReady(true,true,{research_ready:false}),false);
});
test('engine origins reject insecure or embedded credentials and ambiguous paths',()=>{
  assert.equal(engineURL('https://midas-quant-engine.onrender.com').origin,'https://midas-quant-engine.onrender.com');
  for(const value of ['http://example.org','http://127.0.0.1:8765','https://secret@example.org','https://example.org/path','https://example.org/?token=x']) assert.throws(()=>engineURL(value));
  assert.equal(engineURL('http://127.0.0.1:8765',true).port,'8765');
  assert.throws(()=>engineURL('http://example.org',true));
});
