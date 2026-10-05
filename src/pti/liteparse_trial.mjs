// PTI-owned one-shot adapter. Fixed official library only; no CLI, HTTP OCR or pool.
import fs from 'node:fs';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import {createRequire} from 'node:module';

let LiteParse;
try {
  ({LiteParse} = await import('/home/node/build/liteparse/dist/lib.js'));
} catch (error) {
  let nativeError;
  try { createRequire(import.meta.url)('/home/node/build/liteparse/liteparse.linux-x64-gnu.node'); }
  catch (detail) { nativeError = String(detail).slice(0,1200); }
  fs.writeFileSync('/output/trial-output.json', JSON.stringify({status:'NATIVE_LOAD_FAILED',
    module_error:String(error).slice(0,1200),native_error:nativeError,
    candidate_parse_executed:false,runtime_network:'NONE',results:[]}));
  process.exit(0);
}

const payload = JSON.parse(fs.readFileSync('/input/payload.txt', 'utf8'));
assert.ok(Array.isArray(payload.cases) && payload.cases.length >= 1 && payload.cases.length <= 3);
const parser = new LiteParse({ocrEnabled: true, ocrLanguage: 'eng', maxPages: 3,
  numWorkers: 1, quiet: true, outputFormat: 'markdown', extractBlocks: true,
  includeComplexity: true, extractScreenshots: false, extractImages: false,
  extractLinks: false, renderFormFields: false, continueOnPageError: false});
assert.equal(parser.getConfig().ocrServerUrl, undefined);
const results = [];
try {
  for (const item of payload.cases) {
    assert.match(item.id, /^[a-z]{1,20}$/);
    const raw = Buffer.from(item.pdf_base64, 'base64');
    assert.ok(raw.length <= 500000 && raw.subarray(0, 5).toString() === '%PDF-');
    assert.equal(crypto.createHash('sha256').update(raw).digest('hex'), item.sha256);
    const started = performance.now();
    try {
      const parsed = await parser.parse(raw);
      results.push({id:item.id, input_sha256:item.sha256, status:'OK',
        parse_seconds:(performance.now()-started)/1000,
        text:parsed.text, markdown:parsed.markdown, pages:parsed.pages,
        page_errors:parsed.pageErrors || [], wrapper_invocations:1});
    } catch (error) {
      results.push({id:item.id,input_sha256:item.sha256,status:'PARSE_FAILED',
        parse_seconds:(performance.now()-started)/1000,error:String(error).slice(0,1200)});
    }
  }
} finally {
  parser.close();
}
const result = {runtime_network:'NONE', library:'@llamaindex/liteparse@2.15.1',
  persistent_pool:false, http_ocr:false, private_inputs:false,
  human_effort_saved:'UNMEASURED', results};
const text = JSON.stringify(result);
assert.ok(Buffer.byteLength(text) <= 65536);
fs.writeFileSync('/output/trial-output.json', text);
