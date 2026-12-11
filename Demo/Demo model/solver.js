/* Monte Carlo control: each decision estimates expected episode return for
   an angle rank, conditioned on shape and available shelf width. */
importScripts('engine.js');
onmessage=({data:{d,seconds,model={},seed,mode}})=>{
 let end=performance.now()+seconds*1000,best=[],bestN=0,episodes=0;
 const parts=d.pieces.flatMap(p=>Array(p.quantity).fill(p));
 const unit=parts.reduce((s,p)=>s+area(p),0),upper=Math.floor(d.L*d.W/unit);
 const variants=new Map(d.pieces.map(p=>[p,Array.from({length:p.radius?1:24},(_,i)=>{
 let h=i*Math.PI/12,t=shape(p,h,0,0),[x,y,r,u]=t.b;return {h,x,y,w:r-x,b:u-y}
 })]));
 function save(a,n){if(n<=bestN)return;let out=encode(a),g=grade(d,out);if(g.valid){best=a.slice();bestN=n;postMessage({out,g,episodes,phase:phase})}}
  let phase='Xếp khởi tạo';
 if(seed){
   let g=grade(d,seed);
   if(g.valid){bestN=g.n;best=seed.placements.map(z=>{
     let p=d.pieces.find(p=>p.id===z.piece_id),t;
     if(p.radius)t=shape(p,0,...z.center);
     else{let [a,b]=p.vertices,[u,v]=z.vertices;
       let h=Math.atan2(v[1]-u[1],v[0]-u[0])-Math.atan2(b[1]-a[1],b[0]-a[0]);
       t=shape(p,h,u[0]-Math.cos(h)*a[0]+Math.sin(h)*a[1],u[1]-Math.sin(h)*a[0]-Math.cos(h)*a[1])}
     t.id=z.set_id;return t})}
 }
 function trial(){
 let order=parts.map(p=>({p,key:area(p)*(.7+Math.random()*.6)})).sort((a,b)=>b.key-a.key).map(o=>o.p);
 let a=[],x=0,y=0,height=0,trace=[],n=0;
 outer:while(n<upper&&performance.now()<end){for(let p of order){
 let choices=variants.get(p).filter(v=>x+v.w<=d.L&&y+v.b<=d.W);
 if(!choices.length){x=0;y+=height+GAP;height=0;choices=variants.get(p).filter(v=>v.w<=d.L&&y+v.b<=d.W)}
 if(!choices.length||performance.now()>=end)break outer;
 choices.sort((a,b)=>Math.max(height,a.b)*a.w-Math.max(height,b.b)*b.w);
 let key=[p.radius?'c':'p',Math.min(3,Math.floor(x/d.L*4)),height?1:0,choices.length].join('/');
 let values=model[key]||(model[key]=Array.from({length:Math.min(3,choices.length)},()=>[0,0]));
 let act=Math.random()<.25?Math.floor(Math.random()*values.length):values.reduce((k,v,i)=>v[0]>values[k][0]?i:k,0);
 trace.push([key,act]);let v=choices[act],t=shape(p,v.h,x-v.x,y-v.y);t.id=n+1;a.push(t);height=Math.max(height,v.b);x+=v.w+GAP
 }n++;save(a,n)}
 let reward=n/Math.max(1,upper);let seen=new Set();for(let [key,i] of trace){if(seen.has(key+':'+i))continue;seen.add(key+':'+i);let v=model[key][i];v[0]+=(reward-v[0])/++v[1]}
 }
 function randomPose(p,id,near){
 let v=variants.get(p)[Math.floor(Math.random()*variants.get(p).length)];if(v.w>d.L||v.b>d.W)return null;
 let pos=(lim,prev)=>near?Math.min(lim,Math.max(0,prev+(Math.random()-.5)*Math.max(v.w,v.b))):Math.random()*lim;
 let t=shape(p,v.h,pos(d.L-v.w,near?.b[0])-v.x,pos(d.W-v.b,near?.b[1])-v.y);t.id=id;return t
 }
 function repair(){
 let a=best.slice(),target=bestN+1;let id=1;while(best.some(t=>t.id===id))id++;
 for(let p of parts){ let t=null,min=Infinity;
 for(let k=0;k<16&&performance.now()<end;k++){
   let candidate=randomPose(p,id);if(!candidate)continue;
   let score=0;for(let j of a){if(clash(candidate,j,GAP))score++;if(score>=min)break}
   if(score<min){min=score;t=candidate;if(!score)break}
 }
 if(!t)return;a.push(t)}
 for(let step=0;step<500&&performance.now()<end;step++){
 let bad=[];for(let i=0;i<a.length;i++){for(let j=0;j<i;j++)if(clash(a[i],a[j],GAP)){bad.push(i,j)}if(performance.now()>=end)return}
 if(!bad.length){save(a,target);return}
 let i=bad[Math.floor(Math.random()*bad.length)],old=a[i],score=bad.filter(k=>k===i).length,choice=old;
 for(let k=0;k<12&&performance.now()<end;k++){let t=randomPose(old.p,old.id,k%3?old:null);if(!t)continue;let s=0;for(let j=0;j<a.length&&s<=score;j++)if(i!==j&&clash(t,a[j],GAP))s++;
 if(s<=score){score=s;choice=t;if(!s)break}}
 a[i]=choice
 }}

 if(mode==='deep'){
   end=Infinity;
   phase='Tìm kiếm nhiều khởi điểm';
   if(!bestN)trial();
   while(bestN<upper){
     const target=bestN+1;
     const proposal=packRectangles(d,parts,target,variants);
     if(proposal)save(proposal,target);
     episodes++;
     if(episodes%4===0&&bestN<upper){
       end=performance.now()+2000;
       repair();
       end=Infinity;
     }
     if(episodes%8===0)for(const p of d.pieces)if(!p.radius){
       const angle=Math.random()*2*Math.PI,t=shape(p,angle,0,0),[x,y,r,u]=t.b;
       variants.get(p).splice(24,1,{h:angle,x,y,w:r-x,b:u-y});
     }
   }
   postMessage({done:true,episodes,optimal:true});return
 }
 let split=performance.now()+seconds*400;
 do{trial();episodes++}while(performance.now()<split&&bestN<upper);
 phase='Sửa va chạm';while(performance.now()<end&&bestN<upper)repair();
 postMessage({done:true,episodes,model})
}


