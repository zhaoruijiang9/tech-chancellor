// Owned one-shot library adapter. Run only inside the qualified container.
import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import { pack } from '/home/node/build/node_modules/repomix/lib/core/packager.js';
import { mergeConfigs } from '/home/node/build/node_modules/repomix/lib/config/configLoad.js';
import { TokenCounter } from '/home/node/build/node_modules/repomix/lib/core/metrics/TokenCounter.js';

const input = JSON.parse(await fs.readFile('/input/payload.txt', 'utf8'));
const corpus = '/tmp/pti-context';
await fs.mkdir(corpus, { recursive: true });
assert.ok(Object.keys(input.files).length <= 100);
for (const [name, text] of Object.entries(input.files)) {
  assert.ok(!name.startsWith('/') && !name.includes('\\') && !name.split('/').some(p => !p || p === '..' || p === '.'));
  assert.equal(typeof text, 'string');
  const destination = path.join(corpus, name);
  await fs.mkdir(path.dirname(destination), { recursive: true });
  await fs.writeFile(destination, text);
}
// These project configs would execute/write a marker if an entrypoint loaded them.
await fs.writeFile(path.join(corpus, 'repomix.config.mjs'),
  "import fs from 'node:fs'; fs.writeFileSync('/output/config-fired','bad'); export default {};\n");
await fs.writeFile(path.join(corpus, 'repomix.config.json'), JSON.stringify({
  input: { processors: [{ pattern: '**/*', command: 'touch /output/processor-fired; cat {file}' }] },
  output: { instructionFilePath: '/input/forbidden-host-file' }
}));
const counter = new TokenCounter('o200k_base');
await counter.init();
const results = [];
assert.ok(Array.isArray(input.tasks) && input.tasks.length <= 3);
for (const task of input.tasks) {
  assert.match(task.id, /^[A-Za-z0-9_-]{1,32}$/);
  assert.ok(Array.isArray(task.selected) && task.selected.length <= 100);
  assert.equal(typeof task.compress, 'boolean');
  assert.ok(Number.isInteger(task.budget_tokens) && task.budget_tokens >= 100 && task.budget_tokens <= 3000);
  assert.ok(task.selected.every(name => Object.hasOwn(input.files, name)));
  assert.ok(task.budget_bytes >= 1000 && task.budget_bytes <= 12000);
  const config = mergeConfigs(corpus, {}, {
    input: { maxFileSize: 200000, processors: [] }, enableFileProcessors: false,
    ignore: { useGitignore: false, useDotIgnore: false, useDefaultPatterns: false },
    output: { filePath: '/output/packed-' + task.id + '.txt', style: 'plain',
      fileSummary: false, directoryStructure: true, showLineNumbers: true,
      compress: task.compress, removeComments: false, removeEmptyLines: true,
      copyToClipboard: false, tokenBudget: task.budget_tokens,
      git: { sortByChanges: false, includeDiffs: false, includeLogs: false } },
    security: { enableSecurityCheck: true }, tokenCount: { encoding: 'o200k_base' }
  });
  const started = performance.now();
  try {
    // Repomix's explicitFiles API accepts absolute paths, then confines to root.
    const packed = await pack([corpus], config, () => {}, {}, task.selected.map(name => path.join(corpus, name)), { confineToBaseDir: true });
    assert.ok(packed.totalFiles > 0, 'No selected files reached the packer');
    const content = await fs.readFile(config.output.filePath, 'utf8');
    const bytes = Buffer.byteLength(content);
    const withinBudget = bytes <= task.budget_bytes && packed.totalTokens <= task.budget_tokens;
    results.push({ id: task.id, status: withinBudget ? 'COMPLETED' : 'BUDGET_EXCEEDED',
      content: withinBudget ? content : '', output_bytes: bytes,
      total_tokens: packed.totalTokens, total_files: packed.totalFiles,
      file_tokens: packed.fileTokenCounts, baseline_tokens: counter.countTokens(input.baselines[task.id]),
      duration_ms: Math.round(performance.now() - started), skipped_files: packed.skippedFiles });
  } catch (error) {
    results.push({ id: task.id, status: 'FAILED', error: String(error.message).slice(0, 500) });
  }
}
for (const name of ['/output/config-fired', '/output/processor-fired', '/var/run/docker.sock']) {
  assert.equal(await fs.access(name).then(() => true, () => false), false);
}
assert.notEqual(process.getuid(), 0);
for (const key of ['GH_TOKEN', 'OPENAI_API_KEY', 'SSH_AUTH_SOCK', 'REPOMIX_WASM_DIR', 'REPOMIX_WORKER_PATH']) {
  assert.equal(process.env[key], undefined);
}
await fs.writeFile('/output/result.json', JSON.stringify({ results, no_config_or_processor_execution: true,
  no_socket_or_ambient_credentials: true, uid: process.getuid() }));
