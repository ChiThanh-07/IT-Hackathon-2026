// Multi-start maximal free rectangles. Search for a feasible layout at k+1.
// Rectangles include right/top clearance; a virtual margin allows edge contact.
function packRectangles(d, parts, count, variants) {
 const jobs=[];
 for(let set=1;set<=count;set++)for(const p of parts)
   jobs.push({p,set,priority:area(p)*(.6+Math.random()*.8)});
 jobs.sort((a,b)=>b.priority-a.priority);
 let free=[[0,0,d.L+GAP,d.W+GAP]], placed=[];
 const strategy=Math.floor(Math.random()*3);
 for(const {p,set} of jobs){
   let choice,lowest=Infinity;
   for(const r of free)for(const v of variants.get(p)){
     const w=v.w+GAP,h=v.b+GAP,dx=r[2]-r[0]-w,dy=r[3]-r[1]-h;
     if(dx<0||dy<0)continue;
     let score=strategy===0?Math.min(dx,dy)+.001*Math.max(dx,dy):
       strategy===1?(r[2]-r[0])*(r[3]-r[1])-w*h:r[0]+w+.01*(r[1]+h);
     if(score<lowest){lowest=score;choice={v,x:r[0],y:r[1],w,h}}
   }
   if(!choice)return null;
   const {v,x,y,w,h}=choice,R=x+w,T=y+h;
   const t=shape(p,v.h,x-v.x,y-v.y);t.id=set;placed.push(t);
   let next=[];
   for(const r of free){
     const [l,b,u,z]=r;
     if(R<=l||u<=x||T<=b||z<=y){next.push(r);continue}
     if(l<x)next.push([l,b,x,z]);if(R<u)next.push([R,b,u,z]);
     if(b<y)next.push([l,b,u,y]);if(T<z)next.push([l,T,u,z]);
   }
   free=next.filter((r,i)=>!next.some((s,j)=>i!==j&&s[0]<=r[0]&&s[1]<=r[1]&&s[2]>=r[2]&&s[3]>=r[3]&&
     (j<i||s.some((n,k)=>n!==r[k]))));
 }
 return placed;
}
