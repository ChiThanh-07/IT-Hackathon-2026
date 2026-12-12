// Geometry in millimetres. Polygon vertices retain their input order.
const EPS = 1e-6, GAP = 1.00001;
function bounds(v){let xs=v.map(p=>p[0]),ys=v.map(p=>p[1]);return [Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)]}
function shape(p,theta,x,y){
 let c=Math.cos(theta),s=Math.sin(theta);
 if(p.radius)return {p,x,y,theta,b:[x-p.radius,y-p.radius,x+p.radius,y+p.radius]};
 let v=p.vertices.map(([u,w])=>[x+c*u-s*w,y+s*u+c*w]);
 return {p,x,y,theta,v,b:bounds(v)}
}
function area(p){if(p.radius)return Math.PI*p.radius**2;let v=p.vertices;return Math.abs(v.reduce((s,[x,y],i)=>{let [u,w]=v[(i+1)%v.length];return s+x*w-y*u},0))/2}
function dist(p,a,b){let dx=b[0]-a[0],dy=b[1]-a[1],t=Math.max(0,Math.min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy||1)));return Math.hypot(p[0]-a[0]-t*dx,p[1]-a[1]-t*dy)}
function inside(p,v){let hit=false;for(let i=0,j=v.length-1;i<v.length;j=i++){let a=v[i],b=v[j];if((a[1]>p[1])!=(b[1]>p[1])&&p[0]<(b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0])hit=!hit}return hit}
function cross(a,b,c){return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])}
function pairGap(a,b,cap=15){
 let A=a.b,B=b.b;if(A[0]-B[2]>=cap||B[0]-A[2]>=cap||A[1]-B[3]>=cap||B[1]-A[3]>=cap)return Infinity;
 if(!a.v&&!b.v)return Math.hypot(a.x-b.x,a.y-b.y)-a.p.radius-b.p.radius;
 if(!a.v||!b.v){
  let c=a.v?b:a,v=(a.v?a:b).v,p=[c.x,c.y];
  if(inside(p,v))return -1;
  let m=Infinity;
  for(let i=0;i<v.length;i++){let d=dist(p,v[i],v[(i+1)%v.length])-c.p.radius;if(d<m)m=d;}
  return m;
 }
 if(inside(a.v[0],b.v)||inside(b.v[0],a.v))return -1;
 let m=Infinity;
 for(let i=0;i<a.v.length;i++){
  let P=a.v[i],Q=a.v[(i+1)%a.v.length];
  for(let j=0;j<b.v.length;j++){
   let R=b.v[j],S=b.v[(j+1)%b.v.length];
   if(cross(P,Q,R)*cross(P,Q,S)<0&&cross(R,S,P)*cross(R,S,Q)<0)return -1;
   let d=Math.min(dist(P,R,S),dist(Q,R,S),dist(R,P,Q),dist(S,P,Q));
   if(d<m)m=d;
  }
 }
 return m;
}
function clash(a,b,g=1-EPS){return pairGap(a,b,g)<g}
function grade(d,out){
 let sets=new Map(),placed=[],errors=[],unit=d.pieces.reduce((s,p)=>s+p.quantity*area(p),0),minGap=Infinity;
 const point=q=>Array.isArray(q)&&q.length===2&&q.every(Number.isFinite);
 try{if(!Array.isArray(out.placements))throw Error('Thiếu placements');
 for(let [i,z] of out.placements.entries()){
 let p=d.pieces.find(p=>p.id===z.piece_id);if(!p||!Number.isSafeInteger(z.set_id))throw Error('Sai mã tại mảnh '+(i+1));
 let t;if(p.radius){if(!point(z.center))throw Error('Sai tâm');t=shape(p,0,...z.center)}
 else{let V=p.vertices,Q=z.vertices;if(!Array.isArray(Q)||Q.length!==V.length||!Q.every(point))throw Error('Sai danh sách đỉnh');
 let mean=v=>v.reduce(([x,y],[u,w])=>[x+u/v.length,y+w/v.length],[0,0]),a=mean(V),b=mean(Q),dot=0,det=0;
 V.forEach(([x,y],j)=>{x-=a[0];y-=a[1];let u=Q[j][0]-b[0],w=Q[j][1]-b[1];dot+=x*u+y*w;det+=x*w-y*u});
 let h=Math.atan2(det,dot),c=Math.cos(h),s=Math.sin(h);t=shape(p,h,b[0]-c*a[0]+s*a[1],b[1]-s*a[0]-c*a[1]);
 if(t.v.some(([x,y],j)=>Math.hypot(x-Q[j][0],y-Q[j][1])>EPS))throw Error('Mảnh biến dạng hoặc sai thứ tự đỉnh: '+(i+1))}
 let [l,b,r,u]=t.b;if(l< -EPS||b< -EPS||r>d.L+EPS||u>d.W+EPS)throw Error('Vượt mép tại mảnh '+(i+1));
 for(let k of placed){let g=pairGap(k,t,8);if(g<minGap)minGap=g;if(g<1-EPS)throw Error('Vi phạm khe tại mảnh '+(i+1));}
 placed.push(t);
 if(!sets.has(z.set_id))sets.set(z.set_id,new Map());let counts=sets.get(z.set_id);counts.set(p.id,(counts.get(p.id)||0)+1)}
 for(let [id,c] of sets)if(d.pieces.some(p=>c.get(p.id)!==p.quantity))throw Error('Sai số lượng bộ '+id)
 }catch(e){errors.push(e.message)}
 let n=errors.length?0:sets.size;
 return {valid:!errors.length,errors,n,setArea:unit,WA:d.L*d.W-n*unit,usage:n*unit/(d.L*d.W),minGap:Number.isFinite(minGap)?minGap:null}
}
function encode(a){return {placements:a.map(t=>({set_id:t.id,piece_id:t.p.id,...(t.v?{vertices:t.v}:{center:[t.x,t.y]})}))}}
