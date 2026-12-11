const referenceBenchmark=/*BENCHMARK*/;
const benchmarkPolicy=/*POLICY*/;
const dialog=$('benchmarkDialog');
let batchWorker=null,batchTimeout,batchToken=0,lastComplete=referenceBenchmark;
function renderBenchmark(rows,seconds){
 const summary=$('batchSummary'),body=$('batchBody');
 body.replaceChildren();
 const modes=['rl','deep'],names=['Monte Carlo','Tìm kiếm sâu'];
 const totals=modes.map(mode=>rows.reduce((a,r)=>({
   n:a.n+r[mode].n,WA:a.WA+r[mode].WA,usage:a.usage+r[mode].usage
 }),{n:0,WA:0,usage:0}));
 summary.replaceChildren();
 const insert=(table,values)=>{const tr=table.insertRow();for(const v of values)tr.insertCell().textContent=v};
 if(rows.length)totals.forEach((t,i)=>insert(summary,[names[i],fmt(t.n/rows.length),fmt(t.WA/rows.length),fmt(t.WA),fmt(t.usage*100/rows.length)+'%']));
 for(const row of rows)insert(body,[row.name,row.rl.n,row.deep.n,fmt(row.rl.WA),fmt(row.deep.WA)]);
 $('batchState').textContent=rows.length+' / '+presets.length+' test đã chấm · '+seconds+' giây mỗi mô hình/test';
}
function cancelBatch(){
 batchToken++;clearTimeout(batchTimeout);batchWorker?.terminate();batchWorker=null;
 $('batchRun').disabled=false;
}
function runCase(test,mode,seconds){
 return new Promise((resolve,reject)=>{
   let out={placements:[]};
   const w=new Worker(workerURL);batchWorker=w;
   function finishCase(){
     clearTimeout(batchTimeout);w.terminate();batchWorker=null;
     const g=grade(test.data,out);
     if(g.valid)resolve(g);else reject(Error(g.errors.join(', ')))
   }
   w.onmessage=({data:m})=>{if(m.out)out=m.out;if(m.done)finishCase()};
   w.onerror=e=>{clearTimeout(batchTimeout);w.terminate();batchWorker=null;reject(Error(e.message))};
   w.postMessage({d:test.data,mode,seconds,model:benchmarkPolicy});
   batchTimeout=setTimeout(finishCase,seconds*1000);
 })
}
$('batchOpen').onclick=()=>{if(worker){stopRun();$('status').textContent='Đã dừng để chạy đối chứng'}dialog.showModal()};
$('batchClose').onclick=()=>dialog.close();
dialog.onclose=()=>{cancelBatch();renderBenchmark(lastComplete.rows,lastComplete.seconds)};
$('batchRun').onclick=async()=>{
 cancelBatch();const token=batchToken,rows=[],seconds=referenceBenchmark.seconds;
 $('batchRun').disabled=true;
 try{
 for(const [i,test] of presets.entries()){
   const row={name:test.name};
   for(const mode of i%2?['deep','rl']:['rl','deep']){
     $('batchState').textContent='Test '+(i+1)+'/'+presets.length+' · '+test.name+' · '+(mode==='rl'?'Monte Carlo':'Tìm kiếm sâu');
     row[mode]=await runCase(test,mode,seconds);
     if(token!==batchToken)return
   }
   rows.push(row);renderBenchmark(rows,seconds)
 }
 lastComplete={rows,seconds};
 }catch(e){$('batchState').textContent=e.message}finally{if(token===batchToken)$('batchRun').disabled=false}
};
renderBenchmark(referenceBenchmark.rows,referenceBenchmark.seconds);

