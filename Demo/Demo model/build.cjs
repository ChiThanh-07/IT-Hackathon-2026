const fs = require('node:fs');
const read = name => fs.readFileSync(name, 'utf8').replace(/^\uFEFF/, '');
const json = name => JSON.parse(read(name));
const presets = json('train-selection.json').map(name => ({
  name,
  data: json('ITHackathon-data/train/' + name)
}));
const engine = read('engine.js');
const solver = read('solver.js').replace("importScripts('engine.js');", () => engine + '\n' + read('deep.js'));
const report=json('benchmark-results.json');
if(report.rows.length!==presets.length || report.rows.some((row,i)=>row.name!==presets[i].name))
  throw Error('Kết quả đo và danh sách bộ test khác nhau. Hãy chạy node benchmark.cjs.');
const batch=read('batch.js').replace('/*BENCHMARK*/',()=>read('benchmark-results.json')).replace('/*POLICY*/',()=>read('policy.json'));
const replacements = {
  BATCH: batch,
  PRESETS: JSON.stringify(presets),
  POLICY: read('policy.json'),
  EXAMPLE: read('example-result.json'),
  ENGINE: engine,
  DATA: JSON.stringify(json('sample.json')),
  WORKER: JSON.stringify(solver)
};
fs.writeFileSync('demo.html', read('template.html').replace(/\/\*(BATCH|PRESETS|POLICY|EXAMPLE|ENGINE|DATA|WORKER)\*\//g,
  (_, key) => replacements[key]));

