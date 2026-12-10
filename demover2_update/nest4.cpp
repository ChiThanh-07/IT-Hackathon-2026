// Sparrow-style nesting solver for the IT Hackathon 2026 fabric problem.
// Pipeline: greedy insert of a new set at the right end -> shrink strip length with
// Guided Local Search (overlap allowed temporarily, weights on colliding pairs) -> exact feasibility.
#ifndef _USE_MATH_DEFINES
#define _USE_MATH_DEFINES   // M_PI on MSVC
#endif
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <numeric>
#include <random>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>
using namespace std;
typedef double D;
struct P{D x,y;};
struct Type{vector<P> v;D area,rad,sz;int qty;bool circle;D r;};
static int NT; static vector<Type> T;
static D FW, FH, LT;                    // FW: current strip length, FH: fabric width, LT: target length (6000)
static const D GAP=1.0, MARG=0.001, GG=GAP+MARG;
static mt19937_64 rng;
static D urand(){return uniform_real_distribution<D>(0,1)(rng);}
static D nrand(){return normal_distribution<D>(0,1)(rng);}
static double now(){return chrono::duration<double>(chrono::steady_clock::now().time_since_epoch()).count();}
static double DEADLINE;

struct Pc{int t=0,s=0;D x=0,y=0,a=0;vector<P> w;D x0=0,y0=0,x1=0,y1=0;};
static void build(Pc&c,int t,D x,D y,D a){
  c.t=t;c.a=a;const auto&v=T[t].v;int m=v.size();c.w.resize(m);
  D co=cos(a),si=sin(a),mnx=1e18,mxx=-1e18,mny=1e18,mxy=-1e18;
  for(int i=0;i<m;i++){D px=co*v[i].x-si*v[i].y,py=si*v[i].x+co*v[i].y;c.w[i]={px,py};
    mnx=min(mnx,px);mxx=max(mxx,px);mny=min(mny,py);mxy=max(mxy,py);}
  D lo=-mnx,hi=FW-mxx; x=(lo>hi)?(lo+hi)/2:min(max(x,lo),hi);
  lo=-mny;hi=FH-mxy; y=(lo>hi)?(lo+hi)/2:min(max(y,lo),hi);
  c.x=x;c.y=y;for(auto&p:c.w){p.x+=x;p.y+=y;}
  c.x0=mnx+x;c.x1=mxx+x;c.y0=mny+y;c.y1=mxy+y;
}
static inline D ptseg2(D px,D py,D ax,D ay,D bx,D by){
  D dx=bx-ax,dy=by-ay,l=dx*dx+dy*dy,t=l>0?((px-ax)*dx+(py-ay)*dy)/l:0;t=t<0?0:(t>1?1:t);
  D qx=ax+t*dx-px,qy=ay+t*dy-py;return qx*qx+qy*qy;}
static inline D orient(const P&p,const P&q,const P&r){return (q.x-p.x)*(r.y-p.y)-(q.y-p.y)*(r.x-p.x);}
static bool inside(D px,D py,const vector<P>&B){
  bool in=false;int n=B.size();
  for(int i=0,j=n-1;i<n;j=i++){
    if((B[i].y>py)!=(B[j].y>py)&&px<(B[j].x-B[i].x)*(py-B[i].y)/(B[j].y-B[i].y)+B[i].x)in=!in;}
  return in;}
static D depthIn(const Pc&A,const Pc&B){ // max depth of A's vertices inside B
  D best=0;int n=B.w.size();
  for(const P&p:A.w){
    if(p.x<B.x0||p.x>B.x1||p.y<B.y0||p.y>B.y1)continue;
    if(!inside(p.x,p.y,B.w))continue;
    D d2=1e18;for(int j=0;j<n;j++){const P&a=B.w[j],&b=B.w[(j+1)%n];d2=min(d2,ptseg2(p.x,p.y,a.x,a.y,b.x,b.y));}
    best=max(best,sqrt(d2));}
  return best;}
// penalty: 0 if dist>=GG ; (GG-d) if too close ; GG+depth if overlapping
static D pen(const Pc&A,const Pc&B){
  if(A.x1+GG<=B.x0||B.x1+GG<=A.x0||A.y1+GG<=B.y0||B.y1+GG<=A.y0)return 0;
  const int m=A.w.size(),n=B.w.size();
  D rx0=max(A.x0,B.x0)-GG,rx1=min(A.x1,B.x1)+GG,ry0=max(A.y0,B.y0)-GG,ry1=min(A.y1,B.y1)+GG;
  static thread_local vector<int> ea,eb;ea.clear();eb.clear();
  for(int i=0;i<m;i++){const P&a=A.w[i],&b=A.w[i+1==m?0:i+1];
    if(max(a.x,b.x)<rx0||min(a.x,b.x)>rx1||max(a.y,b.y)<ry0||min(a.y,b.y)>ry1)continue;ea.push_back(i);}
  for(int j=0;j<n;j++){const P&a=B.w[j],&b=B.w[j+1==n?0:j+1];
    if(max(a.x,b.x)<rx0||min(a.x,b.x)>rx1||max(a.y,b.y)<ry0||min(a.y,b.y)>ry1)continue;eb.push_back(j);}
  D best2=1e18;bool cross=false;
  for(int i:ea){const P&a=A.w[i],&b=A.w[i+1==m?0:i+1];
    for(int j:eb){const P&c=B.w[j],&d=B.w[j+1==n?0:j+1];
      D d1=orient(c,d,a),d2=orient(c,d,b),d3=orient(a,b,c),d4=orient(a,b,d);
      if(((d1>0&&d2<0)||(d1<0&&d2>0))&&((d3>0&&d4<0)||(d3<0&&d4>0))){cross=true;break;}
      D e=min(min(ptseg2(a.x,a.y,c.x,c.y,d.x,d.y),ptseg2(b.x,b.y,c.x,c.y,d.x,d.y)),
              min(ptseg2(c.x,c.y,a.x,a.y,b.x,b.y),ptseg2(d.x,d.y,a.x,a.y,b.x,b.y)));
      if(e<best2)best2=e;}
    if(cross)break;}
  bool ov=cross;
  if(!ov){ // containment (no boundary crossing)
    bool nestAB=A.x0>=B.x0&&A.x1<=B.x1&&A.y0>=B.y0&&A.y1<=B.y1;
    bool nestBA=B.x0>=A.x0&&B.x1<=A.x1&&B.y0>=A.y0&&B.y1<=A.y1;
    if(nestAB&&inside(A.w[0].x,A.w[0].y,B.w))ov=true;
    else if(nestBA&&inside(B.w[0].x,B.w[0].y,A.w))ov=true;}
  if(ov){
    D dep=max(depthIn(A,B),depthIn(B,A));
    D ow=min(min(A.x1,B.x1)-max(A.x0,B.x0),min(A.y1,B.y1)-max(A.y0,B.y0));
    return GG+dep+0.1*max(0.0,ow);}
  if(best2<GG*GG)return GG-sqrt(best2);
  return 0;}

static vector<Pc> pcs;
static vector<vector<pair<int,D>>> col; // colliding neighbours, unweighted penalty
static unordered_map<long long,float> Wt;
static vector<vector<D>> SC;

// Fast 2D spatial grid for O(1) neighbourhood queries in freeAt / contactFrac
static const int GX=24, GY=6;
static vector<int> gCells[GX*GY];
static D gMaxW=12000.0;
static vector<int> gVis;
static int gStamp=0;
static inline void gridClear(D maxW){
  gMaxW=max(maxW, LT*1.8);
  for(int i=0;i<GX*GY;i++)gCells[i].clear();
}
static inline void gridAdd(int idx){
  const Pc&c=pcs[idx];
  if(c.x1<-1e8)return;
  int x0=max(0,min(GX-1,(int)(c.x0*GX/gMaxW)));
  int x1=max(0,min(GX-1,(int)(c.x1*GX/gMaxW)));
  int y0=max(0,min(GY-1,(int)(c.y0*GY/FH)));
  int y1=max(0,min(GY-1,(int)(c.y1*GY/FH)));
  for(int gx=x0;gx<=x1;gx++)for(int gy=y0;gy<=y1;gy++)gCells[gx*GY+gy].push_back(idx);
}
static inline void gridRebuild(){
  gridClear(FW);
  for(int i=0;i<(int)pcs.size();i++)gridAdd(i);
}

static inline float getw(int i,int j){if(i>j)swap(i,j);auto it=Wt.find((long long)i*100000+j);return it==Wt.end()?1.f:it->second;}
static D evalPc(int i,const Pc&c,D cutoff){
  D s=0;int N=pcs.size();
  for(int j=0;j<N;j++){if(j==i)continue;const Pc&o=pcs[j];
    if(c.x1+GG<=o.x0||o.x1+GG<=c.x0||c.y1+GG<=o.y0||o.y1+GG<=c.y0)continue;
    D p=pen(c,o);if(p>0){s+=p*SC[c.t][o.t]*getw(i,j);if(s>=cutoff)return s;}}
  return s;}
static bool freeAt(const Pc&c){
  if(gVis.size()<pcs.size())gVis.resize(pcs.size()+64,0);
  int st=++gStamp;
  int x0=max(0,min(GX-1,(int)((c.x0-GG)*GX/gMaxW)));
  int x1=max(0,min(GX-1,(int)((c.x1+GG)*GX/gMaxW)));
  int y0=max(0,min(GY-1,(int)((c.y0-GG)*GY/FH)));
  int y1=max(0,min(GY-1,(int)((c.y1+GG)*GY/FH)));
  for(int gx=x0;gx<=x1;gx++)for(int gy=y0;gy<=y1;gy++){
    for(int j:gCells[gx*GY+gy]){
      if(gVis[j]==st)continue;
      gVis[j]=st;
      const Pc&o=pcs[j];
      if(c.x1+GG<=o.x0||o.x1+GG<=c.x0||c.y1+GG<=o.y0||o.y1+GG<=c.y0)continue;
      if(pen(c,o)>0)return false;
    }
  }
  return true;}
static void refine(int i,Pc&c,D&v){
  D st=25,as=0.12;Pc n;
  while(st>0.4&&v>0){
    if(now()>DEADLINE)return;
    bool imp=false;
    for(int k=0;k<6;k++){
      D dx=0,dy=0,da=0;if(k==0)dx=st;else if(k==1)dx=-st;else if(k==2)dy=st;else if(k==3)dy=-st;else if(k==4)da=as;else da=-as;
      build(n,c.t,c.x+dx,c.y+dy,c.a+da);D vv=evalPc(i,n,v);
      if(vv<v){c=n;v=vv;imp=true;if(v<=0)return;}}
    if(!imp){st*=0.5;as*=0.5;}}
}

static vector<vector<D>> EA; // edge angles per type (long edges)
static D rangle(int t){
  if(!EA[t].empty()&&urand()<0.6){D e=EA[t][rng()%EA[t].size()];return fmod(-e+(D)(rng()%4)*M_PI/2+8*M_PI,2*M_PI);}
  return urand()*2*M_PI;}
struct Cand{D v;Pc c;};
static void movePiece(int i,int NG,int NF){
  Pc cur=pcs[i];int t=cur.t;D sz=T[t].sz;
  D cv=evalPc(i,cur,1e18);
  vector<Cand> top;top.push_back({cv,cur});
  auto consider=[&](const Pc&c){
    D cut=top.size()<3?1e18:top.back().v;D v=evalPc(i,c,cut);
    if(v<cut||top.size()<3){top.push_back({v,c});sort(top.begin(),top.end(),[](const Cand&a,const Cand&b){return a.v<b.v;});if(top.size()>3)top.pop_back();}};
  Pc c;
  for(int k=0;k<NG;k++){if((k&15)==0&&now()>DEADLINE)return;build(c,t,urand()*FW,urand()*FH,rangle(t));consider(c);}
  for(int k=0;k<NF;k++){if((k&15)==0&&now()>DEADLINE)return;
    D s1=(urand()<0.5)?sz*0.35:sz*0.06,a1=(urand()<0.4)?0.0:((urand()<0.5)?0.6:0.1);
    build(c,t,cur.x+nrand()*s1,cur.y+nrand()*s1,cur.a+nrand()*a1);consider(c);}
  Cand bestc=top[0];
  for(auto&cd:top){if(now()>DEADLINE)break;Pc cc=cd.c;D v=cd.v;refine(i,cc,v);if(v<bestc.v){bestc.v=v;bestc.c=cc;}}
  int keepS=pcs[i].s;pcs[i]=bestc.c;pcs[i].s=keepS;
}
static void removeCol(int i){for(auto&pr:col[i]){auto&l=col[pr.first];for(size_t k=0;k<l.size();k++)if(l[k].first==i){l[k]=l.back();l.pop_back();break;}}col[i].clear();}
static void recompCol(int i){
  removeCol(i);int N=pcs.size();
  for(int j=0;j<N;j++){if(j==i)continue;const Pc&o=pcs[j],&c=pcs[i];
    if(c.x1+GG<=o.x0||o.x1+GG<=c.x0||c.y1+GG<=o.y0||o.y1+GG<=c.y0)continue;
    D p=pen(c,o);if(p>0){col[i].push_back({j,p});col[j].push_back({i,p});}}}
static void allCol(){int N=pcs.size();col.assign(N,{});
  for(int i=0;i<N;i++)for(int j=i+1;j<N;j++){const Pc&a=pcs[i],&b=pcs[j];
    if(a.x1+GG<=b.x0||b.x1+GG<=a.x0||a.y1+GG<=b.y0||b.y1+GG<=a.y0)continue;
    D p=pen(a,b);if(p>0){col[i].push_back({j,p});col[j].push_back({i,p});}}}
static bool gls(double tlim,int maxNoImp,int NG,int NF){
  Wt.clear();allCol();D bestTot=1e18;int noimp=0;vector<Pc> bestP=pcs;double t0=now();long it=0;
  while(true){
    D tot=0;vector<int> cl;
    for(size_t i=0;i<pcs.size();i++)if(!col[i].empty()){cl.push_back(i);for(auto&pr:col[i])if((int)i<pr.first)tot+=pr.second*SC[pcs[i].t][pcs[pr.first].t];}
    if(cl.empty())return true;
    if(tot<bestTot*0.995){bestTot=tot;noimp=0;bestP=pcs;}else if(++noimp>maxNoImp)break;
    if(now()-t0>tlim||now()>DEADLINE)break;
    shuffle(cl.begin(),cl.end(),rng);
    for(int i:cl){if(now()>DEADLINE)break;if(col[i].empty())continue;movePiece(i,NG,NF);recompCol(i);}
    D mx=1e-9;for(size_t i=0;i<pcs.size();i++)for(auto&pr:col[i])if((int)i<pr.first)mx=max(mx,pr.second*SC[pcs[i].t][pcs[pr.first].t]);
    for(auto itw=Wt.begin();itw!=Wt.end();){int a=itw->first/100000,b=itw->first%100000;bool c=false;
      for(auto&pr:col[a])if(pr.first==b){c=true;break;}
      if(!c){itw->second=max(1.0f,itw->second*0.95f);if(itw->second<=1.001f){itw=Wt.erase(itw);continue;}}++itw;}
    for(size_t i=0;i<pcs.size();i++)for(auto&pr:col[i])if((int)i<pr.first){
      D p=pr.second*SC[pcs[i].t][pcs[pr.first].t];long long key=(long long)i*100000+pr.first;
      float w=getw(i,pr.first)*(1.2f+0.8f*(float)(p/mx));Wt[key]=min(w,1e6f);}
    it++;}
  pcs=bestP;return false;}

static bool placeGreedy(int t,int s,D xAnchor,int K){
  Pc best,c;D bestKey=1e18;bool ok=false;
  for(int k=0;k<K;k++){
    D x=(urand()<0.7)?(xAnchor+urand()*(FW-xAnchor)):urand()*FW;
    build(c,t,x,urand()*FH,rangle(t));
    if(!freeAt(c))continue;
    D key=c.x1+0.15*c.y1; if(key<bestKey){bestKey=key;best=c;ok=true;}}
  if(!ok)return false;
  // slide left / down while free
  Pc n;D st=40;
  while(st>0.5){bool imp=false;
    build(n,t,best.x-st,best.y,best.a);if(n.x1<best.x1-1e-9&&freeAt(n)){best=n;imp=true;}
    else{build(n,t,best.x,best.y-st,best.a);if(n.y0<best.y0-1e-9&&freeAt(n)){best=n;imp=true;}}
    if(!imp)st*=0.5;}
  best.s=s;pcs.push_back(best);return true;}
static D curExtent(){D m=0;for(auto&p:pcs)m=max(m,p.x1);return m;}
static void save(const string&fn,int n,D len){
  FILE*f=fopen((fn+".tmp").c_str(),"w");fprintf(f,"%d %.6f\n",n,len);
  for(auto&p:pcs)fprintf(f,"%d %d %.12f %.12f %.12f\n",p.s,p.t,p.x,p.y,p.a);fclose(f);remove(fn.c_str());rename((fn+".tmp").c_str(),fn.c_str());}


// ======================= ORDERED (column / orthogonal / contact-driven) CONSTRUCTION =======================
struct RotT{D a,mnx,mxx,mny,mxy;vector<P> pts;};
static vector<vector<D>> OA;   // candidate angles per type; first 4 are the orthogonal ones
static vector<vector<RotT>> OAT;
static void initOA(){
  OA.assign(NT,{});OAT.assign(NT,{});
  for(int t=0;t<NT;t++){
    for(int k=0;k<4;k++)OA[t].push_back(k*M_PI/2);
    if(!T[t].circle){
      int m=T[t].v.size();vector<pair<D,D>> ed;
      for(int k=0;k<m;k++){auto&a=T[t].v[k],&b=T[t].v[(k+1)%m];ed.push_back({hypot(b.x-a.x,b.y-a.y),atan2(b.y-a.y,b.x-a.x)});}
      sort(ed.rbegin(),ed.rend());
      for(int e=0;e<min(m,4);e++)for(int k=0;k<4;k++){
        D a=fmod(-ed[e].second+k*M_PI/2+8*M_PI,2*M_PI);bool dup=false;
        for(D b:OA[t]){D d=fabs(a-b);d=min(d,2*M_PI-d);if(d<0.004){dup=true;break;}}
        if(!dup)OA[t].push_back(a);}
    }
    for(D a:OA[t]){
      RotT rt;rt.a=a;rt.mnx=1e18;rt.mxx=-1e18;rt.mny=1e18;rt.mxy=-1e18;
      D co=cos(a),si=sin(a);rt.pts.resize(T[t].v.size());
      for(size_t i=0;i<T[t].v.size();i++){
        D px=co*T[t].v[i].x-si*T[t].v[i].y,py=si*T[t].v[i].x+co*T[t].v[i].y;
        rt.pts[i]={px,py};rt.mnx=min(rt.mnx,px);rt.mxx=max(rt.mxx,px);rt.mny=min(rt.mny,py);rt.mxy=max(rt.mxy,py);
      }
      OAT[t].push_back(move(rt));
    }
  }
}
static inline void buildIdx(Pc&c,int t,int oi,D x,D y){
  const RotT&rt=OAT[t][oi];
  c.t=t;c.a=rt.a;
  D lo=-rt.mnx,hi=FW-rt.mxx; x=(lo>hi)?(lo+hi)/2:min(max(x,lo),hi);
  lo=-rt.mny;hi=FH-rt.mxy; y=(lo>hi)?(lo+hi)/2:min(max(y,lo),hi);
  c.x=x;c.y=y;c.x0=rt.mnx+x;c.x1=rt.mxx+x;c.y0=rt.mny+y;c.y1=rt.mxy+y;
  int m=rt.pts.size();c.w.resize(m);
  for(int i=0;i<m;i++)c.w[i]={rt.pts[i].x+x,rt.pts[i].y+y};
}
static D curMaxX=0;
static D wTop=0.3,wFront=0.5,wContact=300,wSize=0.5,pOrth=0.7,pWin=0.75;
static bool slideDirIdx(Pc&c,int oi,D ux,D uy,D st0){
  D st=st0;Pc n;bool moved=false;
  while(st>0.4){
    buildIdx(n,c.t,oi,c.x+ux*st,c.y+uy*st);
    if(fabs(n.x-c.x)+fabs(n.y-c.y)>1e-9&&freeAt(n)){c=n;moved=true;continue;}
    st*=0.5;}
  return moved;}
static D contactFrac(const Pc&c){
  int tot=0,hit=0;int m=c.w.size();
  if(gVis.size()<pcs.size())gVis.resize(pcs.size()+64,0);
  int st=++gStamp;
  vector<int> nb;
  int gx0=max(0,min(GX-1,(int)((c.x0-4)*GX/gMaxW)));
  int gx1=max(0,min(GX-1,(int)((c.x1+4)*GX/gMaxW)));
  int gy0=max(0,min(GY-1,(int)((c.y0-4)*GY/FH)));
  int gy1=max(0,min(GY-1,(int)((c.y1+4)*GY/FH)));
  for(int gx=gx0;gx<=gx1;gx++)for(int gy=gy0;gy<=gy1;gy++){
    for(int j:gCells[gx*GY+gy]){
      if(gVis[j]==st)continue;gVis[j]=st;
      const Pc&o=pcs[j];
      if(c.x1+4<o.x0||o.x1+4<c.x0||c.y1+4<o.y0||o.y1+4<c.y0)continue;
      nb.push_back(j);
    }
  }
  const D R=GG+2.5,R2=R*R;
  for(int i=0;i<m;i++){const P&a=c.w[i],&b=c.w[(i+1)%m];int ns=max(1,(int)(hypot(b.x-a.x,b.y-a.y)/25));
    for(int k=0;k<ns;k++){D px=a.x+(b.x-a.x)*(k+0.5)/ns,py=a.y+(b.y-a.y)*(k+0.5)/ns;tot++;
      bool h=(px<=2.5||py<=2.5||py>=FH-2.5);
      for(size_t q=0;q<nb.size()&&!h;q++){const Pc&o=pcs[nb[q]];
        if(px<o.x0-R||px>o.x1+R||py<o.y0-R||py>o.y1+R)continue;
        int n2=o.w.size();for(int e=0;e<n2;e++){const P&u=o.w[e],&v=o.w[(e+1)%n2];if(ptseg2(px,py,u.x,u.y,v.x,v.y)<=R2){h=true;break;}}}
      if(h)hit++;}}
  return tot?(D)hit/tot:0;}
struct Plc{bool ok=false;Pc c;D score=1e18;};
static Plc bestForType(int t,int K){
  Plc best;Pc c;int no=min<int>(4,OAT[t].size());
  for(int k=0;k<K;k++){
    if((k&15)==0&&now()>DEADLINE)break;
    int oi=(urand()<pOrth)?(rng()%no):(rng()%OAT[t].size());
    D x=(urand()<pWin)?(max(0.0,curMaxX-900)+urand()*(900+700)):urand()*FW;
    buildIdx(c,t,oi,x,urand()*FH);
    if(!freeAt(c))continue;
    for(int r=0;r<3;r++){bool m=slideDirIdx(c,oi,-1,0,40);m|=slideDirIdx(c,oi,0,1,40);if(!m)break;}
    D base=c.x0+wTop*(FH-c.y1)+wFront*max(0.0,c.x1-curMaxX)-wSize*T[t].sz;
    if(base-wContact>=best.score)continue;   // cannot beat best even with full contact
    D q=contactFrac(c);
    D sc=base-wContact*q;
    if(sc<best.score){best.score=sc;best.c=c;best.ok=true;}}
  return best;}

static int angleIdxOf(int t,D a){
  for(size_t i=0;i<OAT[t].size();i++){D d=fabs(OAT[t][i].a-a);if(min(d,2*M_PI-d)<1e-6)return (int)i;}
  return -1;
}
static bool slideDir(Pc&c,D ux,D uy,D st0){
  int oi=angleIdxOf(c.t,c.a);
  if(oi>=0)return slideDirIdx(c,oi,ux,uy,st0);
  D st=st0;Pc n;bool moved=false;
  while(st>0.4){
    build(n,c.t,c.x+ux*st,c.y+uy*st,c.a);
    if(fabs(n.x-c.x)+fabs(n.y-c.y)>1e-9&&freeAt(n)){c=n;moved=true;continue;}
    st*=0.5;}
  return moved;}

static void compactPass(){
  vector<int> idx(pcs.size());iota(idx.begin(),idx.end(),0);
  sort(idx.begin(),idx.end(),[&](int a,int b){return pcs[a].x0<pcs[b].x0;});
  for(int i:idx){
    if(now()>DEADLINE)break;
    Pc saved=pcs[i];Pc c=saved;
    pcs[i].x0=pcs[i].x1=pcs[i].y0=pcs[i].y1=-1e9;   // exclude itself from collision tests
    for(int r=0;r<3;r++){bool m=slideDir(c,-1,0,40);m|=slideDir(c,0,1,40);if(!m)break;}
    c.s=saved.s;pcs[i]=c;
  }
  gridRebuild();
}

// Relocate the right-most pieces (they define the used length) into holes further left.
static void relocatePass(int rounds,int K2){
  for(int r=0;r<rounds;r++){
    if(now()>DEADLINE)break;
    vector<int> idx(pcs.size());iota(idx.begin(),idx.end(),0);
    sort(idx.begin(),idx.end(),[&](int a,int b){return pcs[a].x1>pcs[b].x1;});
    bool improved=false;
    for(int q=0;q<min<int>(6,idx.size())&&!improved;q++){
      if(now()>DEADLINE)break;
      int i=idx[q];Pc saved=pcs[i];int t=saved.t;
      pcs[i].x0=pcs[i].x1=pcs[i].y0=pcs[i].y1=-1e9;
      Pc best;bool ok=false;D bx=saved.x1-0.5;Pc c;int no=min<int>(4,OAT[t].size());
      for(int k=0;k<K2;k++){
        if((k&255)==0&&now()>DEADLINE)break;
        int oi=(urand()<0.7)?(rng()%no):(rng()%OAT[t].size());
        buildIdx(c,t,oi,urand()*bx,urand()*FH);
        if(c.x1>=bx)continue;
        if(!freeAt(c))continue;
        for(int rr=0;rr<3;rr++){bool m=slideDirIdx(c,oi,-1,0,40);m|=slideDirIdx(c,oi,0,1,40);if(!m)break;}
        if(c.x1<bx){bx=c.x1;best=c;ok=true;}}
      if(ok){best.s=saved.s;pcs[i]=best;gridRebuild();improved=true;}else pcs[i]=saved;}
    if(!improved)break;}
}
// Build n complete sets from scratch in an (initially long) strip. Returns used length.
static D buildAll(int n,int K){
  pcs.clear();FW=LT*1.7;curMaxX=0;gridClear(FW);
  vector<int> rem(NT),placed(NT,0);int left=0;for(int t=0;t<NT;t++){rem[t]=T[t].qty*n;left+=rem[t];}
  while(left>0){
    if(now()>DEADLINE)return 1e18;
    Plc bp;int bt=-1;
    for(int t=0;t<NT;t++){if(!rem[t])continue;Plc p=bestForType(t,K);if(p.ok&&p.score<bp.score){bp=p;bt=t;}}
    if(bt<0){FW+=300;gridRebuild();continue;}
    bp.c.s=placed[bt]/T[bt].qty;placed[bt]++;rem[bt]--;left--;
    int newIdx=pcs.size();pcs.push_back(bp.c);gridAdd(newIdx);curMaxX=max(curMaxX,bp.c.x1);}
  return curExtent();}


static int RELOC_ROUNDS=400,RELOC_K=4000;
static void initReloc(){if(getenv("RELOC_ROUNDS"))RELOC_ROUNDS=atoi(getenv("RELOC_ROUNDS"));if(getenv("RELOC_K"))RELOC_K=atoi(getenv("RELOC_K"));}
static void randParamsWide(){wTop=urand()*1.0;wFront=urand()*1.5;wContact=urand()*600;wSize=urand()*2.0;pOrth=0.3+0.7*urand();pWin=0.4+0.6*urand();}
static void randParams(bool div){
  // centre of the region found by regression on 12 training builds (see paper): default weights
  wTop=0.65;wFront=1.4;wContact=175;wSize=1.55;pOrth=0.97;pWin=0.86;
  if(!div)return;
  wTop=0.3+0.7*urand();wFront=0.8+1.0*urand();wContact=90+170*urand();wSize=1.2+0.8*urand();pOrth=0.92+0.08*urand();pWin=0.75+0.2*urand();}

int main(int argc,char**argv){
  if(argc<5){fprintf(stderr,"usage: nest3 in.txt out.txt seconds seed [K=100]\n");return 1;}
  FILE*f=fopen(argv[1],"r");D L,W;if(fscanf(f,"%lf %lf %d",&L,&W,&NT)!=3)return 1;LT=L;FH=W;T.resize(NT);
  for(int i=0;i<NT;i++){int circ,m;if(fscanf(f,"%d %d",&T[i].qty,&circ)!=2)return 1;T[i].circle=circ;
    if(circ){D r;if(fscanf(f,"%lf",&r)!=1)return 1;T[i].r=r;int N=48;D R=r/cos(M_PI/N);for(int k=0;k<N;k++)T[i].v.push_back({R*cos(2*M_PI*k/N),R*sin(2*M_PI*k/N)});}
    else{if(fscanf(f,"%d",&m)!=1)return 1;T[i].v.resize(m);for(auto&p:T[i].v)if(fscanf(f,"%lf %lf",&p.x,&p.y)!=2)return 1;}
    D A=0,r2=0;int m2=T[i].v.size();for(int k=0;k<m2;k++){auto&a=T[i].v[k],&b=T[i].v[(k+1)%m2];A+=a.x*b.y-a.y*b.x;r2=max(r2,a.x*a.x+a.y*a.y);}
    T[i].area=fabs(A)/2;if(circ)T[i].area=M_PI*T[i].r*T[i].r;T[i].rad=sqrt(r2);T[i].sz=sqrt(T[i].area);}
  fclose(f);
  D DT=atof(argv[3]);rng.seed(atoll(argv[4]));DEADLINE=now()+max(0.5,DT-0.4);string out=argv[2];int K=argc>5?atoi(argv[5]):100;
  SC.assign(NT,vector<D>(NT));for(int i=0;i<NT;i++)for(int j=0;j<NT;j++)SC[i][j]=pow(T[i].area*T[j].area,0.25)/10.0;
  EA.assign(NT,{});for(int i=0;i<NT;i++){int m=T[i].v.size();if(T[i].circle)continue;
    for(int k=0;k<m;k++){auto&a=T[i].v[k],&b=T[i].v[(k+1)%m];if(hypot(b.x-a.x,b.y-a.y)>0.15*T[i].sz)EA[i].push_back(atan2(b.y-a.y,b.x-a.x));}}
  initOA();initReloc();

  if(getenv("TUNE_N")){
    int tn=atoi(getenv("TUNE_N"));int cnt=getenv("TUNE_COUNT")?atoi(getenv("TUNE_COUNT")):20;int tk=getenv("TUNE_K")?atoi(getenv("TUNE_K")):16;
    for(int i=0;i<cnt;i++){
      if(getenv("TUNE_FIXED")){double a[6];sscanf(getenv("TUNE_FIXED"),"%lf,%lf,%lf,%lf,%lf,%lf",&a[0],&a[1],&a[2],&a[3],&a[4],&a[5]);wTop=a[0];wFront=a[1];wContact=a[2];wSize=a[3];pOrth=a[4];pWin=a[5];}
      else if(getenv("TUNE_LO")){double lo[6],hi[6];sscanf(getenv("TUNE_LO"),"%lf,%lf,%lf,%lf,%lf,%lf",&lo[0],&lo[1],&lo[2],&lo[3],&lo[4],&lo[5]);sscanf(getenv("TUNE_HI"),"%lf,%lf,%lf,%lf,%lf,%lf",&hi[0],&hi[1],&hi[2],&hi[3],&hi[4],&hi[5]);
        wTop=lo[0]+urand()*(hi[0]-lo[0]);wFront=lo[1]+urand()*(hi[1]-lo[1]);wContact=lo[2]+urand()*(hi[2]-lo[2]);wSize=lo[3]+urand()*(hi[3]-lo[3]);pOrth=lo[4]+urand()*(hi[4]-lo[4]);pWin=lo[5]+urand()*(hi[5]-lo[5]);}
      else if(i==0)randParams(false);else randParamsWide();
      D p[6]={wTop,wFront,wContact,wSize,pOrth,pWin};
      D l0=buildAll(tn,tk);compactPass();D l1=curExtent();relocatePass(RELOC_ROUNDS,RELOC_K);D l2=curExtent();
      printf("REC %.4f %.4f %.2f %.4f %.4f %.4f %.1f %.1f %.1f\n",p[0],p[1],p[2],p[3],p[4],p[5],l0,l1,l2);fflush(stdout);}
    return 0;}
  D Aset=0;for(auto&t:T)Aset+=t.qty*t.area;int U=(int)(L*W/Aset);
  // ---- 1) calibration: binary search to find where length crosses ~LT (saving feasible solutions along the way)
  randParams(false);
  int best=0;vector<Pc> bestPcs;D bestLen=0;
  int nStart=max(1,(int)(U*0.5));
  if(argc>6){nStart=atoi(argv[6])+1;}
  else {
    int lo=1,hi=U,ans=1;
    while(lo<=hi&&now()<DEADLINE){
      int mid=(lo+hi)/2;
      D len=buildAll(mid,10);
      if(len<=LT+1e-9){if(mid>best){best=mid;bestPcs=pcs;bestLen=len;save(out,best,len);}}
      if(len<=LT*1.12){ans=mid;lo=mid+1;}else{hi=mid-1;}
    }
    nStart=ans;
  }
  fprintf(stderr,"calibration: start n=%d (best=%d, U=%d) t=%.1fs\n",nStart,best,U,DEADLINE-now());
  // ---- 2) for increasing n: multi-start ordered construction (randomised weights) + compaction, then GLS on the best
  int startTarget=(argc>6)?max(1,nStart-1):max(1,max(best+1,nStart-1));
  // If jumping to nStart-1 fails, fall back downward until we lock in a valid baseline above `best`
  auto solveTarget=[&](int target)->bool{
    vector<Pc> bp;D bl=1e18;int tries=0;double tEnd=now()+max(6.0,(DEADLINE-now())*0.45);
    while((now()<tEnd||tries<1)&&now()<DEADLINE){
      randParams(tries>0);
      int kUse=(tries==0&&target<nStart)?min(K,60):K;
      D len=buildAll(target,kUse);
      if(len>1e17)break;
      compactPass();
      if(curExtent()>LT&&now()<DEADLINE)relocatePass(RELOC_ROUNDS,RELOC_K);
      len=curExtent();tries++;
      if(len<bl){bl=len;bp=pcs;}
      if(bl<=LT)break;}
    fprintf(stderr,"[n=%d] best ordered length=%.0f after %d builds (K=%d)\n",target,bl,tries,K);
    if(bp.empty())return false;
    pcs=bp;D cur=bl;bool ok=cur<=LT+1e-9;
    if(!ok&&bl<LT*1.12&&now()<DEADLINE){ // GLS shrink
      D r=0.01;while(cur>LT+1e-9&&now()<DEADLINE){
        D Ln=max(LT,cur*(1-r));D ratio=Ln/cur;vector<Pc> backup=pcs;D bk=cur;FW=Ln;
        for(auto&p:pcs){Pc c;build(c,p.t,p.x*ratio,p.y,p.a);c.s=p.s;p=c;}
        bool g=gls(min(35.0,max(3.0,DEADLINE-now())),120,50,50);
        if(g){cur=curExtent();}else{pcs=backup;cur=bk;FW=cur;r*=0.5;if(r<0.0004)break;}}
      ok=cur<=LT+1e-9;fprintf(stderr,"   GLS -> length=%.1f %s\n",cur,ok?"OK":"fail");}
    if(ok){FW=LT;best=target;bestPcs=pcs;bestLen=cur;save(out,best,cur);fprintf(stderr,"==> n=%d feasible util=%.2f%%\n",best,100.0*best*Aset/(L*W));return true;}
    return false;
  };
  if(startTarget>best+1){
    for(int t=startTarget;t>best&&now()<DEADLINE;t--){if(solveTarget(t))break;}
  }
  for(int target=best+1;target<=U&&now()<DEADLINE;target++){
    if(!solveTarget(target))break;
  }
  if(best==0){FILE*f2=fopen(out.c_str(),"w");fprintf(f2,"0 0\n");fclose(f2);}
  fprintf(stderr,"final n=%d\n",best);return 0;}
