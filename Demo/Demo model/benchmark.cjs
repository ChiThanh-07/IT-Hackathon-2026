const fs = require('node:fs');
const vm = require('node:vm');
const { Worker } = require('node:worker_threads');
const read = f => fs.readFileSync(f,'utf8').replace(/^\uFEFF/,'');
const json = f => JSON.parse(read(f));
const seconds=5;
const grade=vm.runInNewContext(read('engine.js')+';grade');
const code=read('solver.js').replace("importScripts('engine.js');",()=>read('engine.js')+'\n'+read('deep.js'));
async function measure(d,mode){
 const worker=new Worker("const {parentPort}=require('worker_threads');const postMessage=m=>parentPort.postMessage(m);"+code+";parentPort.once('message',data=>onmessage({data}));",{eval:true});
 let out={placements:[]};
 try{
 await new Promise((resolve,reject)=>{
   let timeout;
   worker.once('error',e=>{clearTimeout(timeout);reject(e)});
   worker.on('message',m=>{if(m.out)out=m.out;if(m.done){clearTimeout(timeout);resolve()}});
   worker.once('online',()=>{timeout=setTimeout(resolve,seconds*1000);worker.postMessage({d,mode,seconds,model:json('policy.json')})});
 });
 }finally{await worker.terminate()}
 const result=grade(d,out);if(!result.valid)throw Error(result.errors.join(', '));return result
}
(async()=>{
 const rows=[];
 for(const [i,name] of json('train-selection.json').entries()){
   const d=json('ITHackathon-data/train/'+name),row={name};
   for(const mode of i%2?['deep','rl']:['rl','deep'])row[mode]=await measure(d,mode);
   rows.push(row);console.log(name,row.rl.n,row.deep.n)
 }
 fs.writeFileSync('benchmark-results.json',JSON.stringify({seconds,rows},null,2))
})().catch(e=>{console.error(e);process.exitCode=1})
