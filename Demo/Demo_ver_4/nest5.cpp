// Demo_ver_4 (nest5): Cavity-seeded + Adaptive-angle + Exact-circle + Set-wave OCC + GLS solver
#ifndef _USE_MATH_DEFINES
#define _USE_MATH_DEFINES
#endif
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <numeric>
#include <random>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>
using namespace std;
typedef double D;
struct P{D x,y;};
struct Type{vector<P> v;D area,rad,sz,conv;int qty;bool circle,isSmall;D r,pOrth;};
static int NT; static vector<Type> T;
static D FW, FH, LT;
static const D GAP=1.0, MARG=0.001, GG=GAP+MARG;
static mt19937_64 rng;
static D urand(){return uniform_real_distribution<D>(0,1)(rng);}
static D nrand(){return normal_distribution<D>(0,1)(rng);}
static double now(){return chrono::duration<double>(chrono::steady_clock::now().time_since_epoch()).count();}
static double DEADLINE;

struct Pc{int t=0,s=0;D x=0,y=0,a=0;vector<P> w;D x0=0,y0=0,x1=0,y1=0;};
static void build(Pc&c,int t,D x,D y,D a){
  c.t=t;c.a=a;
  if(T[t].circle){
    D r=T[t].r;c.w.clear();
    D lo=r,hi=FW-r;x=(lo>hi)?(lo+hi)/2:min(max(x,lo),hi);
    lo=r;hi=FH-r;y=(lo>hi)?(lo+hi)/2:min(max(y,lo),hi);
    c.x=x;c.y=y;c.x0=x-r;c.x1=x+r;c.y0=y-r;c.y1=y+r;
    return;
  }
  const auto&v=T[t].v;int m=v.size();c.w.resize(m);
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
static D depthIn(const Pc&A,const Pc&B){
  D best=0;int n=B.w.size();
  for(const P&p:A.w){
    if(p.x<B.x0||p.x>B.x1||p.y<B.y0||p.y>B.y1)continue;
    if(!inside(p.x,p.y,B.w))continue;
    D d2=1e18;for(int j=0;j<n;j++){const P&a=B.w[j],&b=B.w[(j+1)%n];d2=min(d2,ptseg2(p.x,p.y,a.x,a.y,b.x,b.y));}
    best=max(best,sqrt(d2));}
  return best;}

static D pen(const Pc&A,const Pc&B){
  if(A.x1+GG<=B.x0||B.x1+GG<=A.x0||A.y1+GG<=B.y0||B.y1+GG<=A.y0)return 0;
  bool ca=T[A.t].circle, cb=T[B.t].circle;
  if(ca&&cb){
    D d=hypot(A.x-B.x,A.y-B.y)-T[A.t].r-T[B.t].r;
    return (d>=GG)?0.0:(GG-d);
  }
  if(ca||cb){
    const Pc&C=ca?A:B, &Q=ca?B:A;
    D r=T[C.t].r;int n=Q.w.size();
    D d2=1e18;
    for(int j=0;j<n;j++){const P&a=Q.w[j],&b=Q.w[(j+1)%n];d2=min(d2,ptseg2(C.x,C.y,a.x,a.y,b.x,b.y));}
    D d=sqrt(d2);
    if(inside(C.x,C.y,Q.w))return GG+r+d;
    D gap=d-r;
    return (gap>=GG)?0.0:(GG-gap);
  }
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
  if(!ov){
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
static vector<vector<pair<int,D>>> col;
static unordered_map<long long,float> Wt;
static vector<vector<D>> SC;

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
      if(gVis[j]==st)continue;gVis[j]=st;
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
    int nk=T[c.t].circle?4:6;
    for(int k=0;k<nk;k++){
      D dx=0,dy=0,da=0;if(k==0)dx=st;else if(k==1)dx=-st;else if(k==2)dy=st;else if(k==3)dy=-st;else if(k==4)da=as;else da=-as;
      build(n,c.t,c.x+dx,c.y+dy,c.a+da);D vv=evalPc(i,n,v);
      if(vv<v){c=n;v=vv;imp=true;if(v<=0)return;}}
    if(!imp){st*=0.5;as*=0.5;}}
}

static vector<vector<D>> EA;
static D rangle(int t){
  if(T[t].circle)return 0.0;
  if(!EA[t].empty()&&urand()<T[t].pOrth*0.65){D e=EA[t][rng()%EA[t].size()];return fmod(-e+(D)(rng()%4)*M_PI/2+8*M_PI,2*M_PI);}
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
static bool useNudge=false;
static bool continuousSep(int maxIters){
  int N=pcs.size();
  vector<D> fx(N),fy(N);
  for(int it=0;it<maxIters;it++){
    if(now()>DEADLINE)return false;
    bool any=false;
    fill(fx.begin(),fx.end(),0.0);fill(fy.begin(),fy.end(),0.0);
    for(int i=0;i<N;i++){
      for(auto&pr:col[i]){
        int j=pr.first;if(i>=j)continue;
        any=true;
        D dx=pcs[i].x-pcs[j].x, dy=pcs[i].y-pcs[j].y;
        D d=hypot(dx,dy);
        if(d<1e-6){dx=1.0;dy=0.0;d=1.0;}
        D push=min(pr.second*0.65, 25.0);
        D ux=dx/d*push, uy=dy/d*push;
        fx[i]+=ux; fy[i]+=uy; fx[j]-=ux; fy[j]-=uy;
      }
    }
    if(!any)return true;
    for(int i=0;i<N;i++){
      if(fabs(fx[i])+fabs(fy[i])<1e-7)continue;
      int keepS=pcs[i].s;
      Pc c;build(c,pcs[i].t,pcs[i].x+fx[i],pcs[i].y+fy[i],pcs[i].a);
      c.s=keepS;pcs[i]=c;
    }
    allCol();
  }
  for(int i=0;i<N;i++)if(!col[i].empty())return false;
  return true;
}

static bool gls(double tlim,int maxNoImp,int NG,int NF){
  Wt.clear();allCol();
  if(useNudge && DEADLINE-now()>0.8 && continuousSep(16))return true;
  D bestTot=1e18;int noimp=0;vector<Pc> bestP=pcs;double t0=now();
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
  }
  pcs=bestP;return false;}

static bool allValid(){
  int N=pcs.size();
  for(int i=0;i<N;i++){
    const Pc&c=pcs[i];
    if(c.x0<-1e-7||c.x1>FW+1e-7||c.y0<-1e-7||c.y1>FH+1e-7)return false;
    for(int j=i+1;j<N;j++){
      const Pc&o=pcs[j];
      if(c.x1+GAP<=o.x0||o.x1+GAP<=c.x0||c.y1+GAP<=o.y0||o.y1+GAP<=c.y0)continue;
      if(pen(c,o)>MARG*0.5)return false;
    }
  }
  return true;
}

static D curExtent(){D m=0;for(auto&p:pcs)m=max(m,p.x1);return m;}
static void save(const string&fn,int n,D len){
  if(!allValid())return;
  FILE*f=fopen((fn+".tmp").c_str(),"w");fprintf(f,"%d %.6f\n",n,len);
  for(auto&p:pcs)fprintf(f,"%d %d %.12f %.12f %.12f\n",p.s,p.t,p.x,p.y,p.a);fclose(f);remove(fn.c_str());rename((fn+".tmp").c_str(),fn.c_str());}

// ======================= ROTATION TEMPLATES + CONCAVE POCKET DETECTION =======================
struct Pocket{D x,y,r;};
struct RotT{D a,mnx,mxx,mny,mxy;vector<P> pts;vector<Pocket> pockets;};
static vector<vector<D>> OA;
static vector<vector<RotT>> OAT;

static void detectPockets(RotT&rt){
  if(rt.pts.size()<4)return;
  D w=rt.mxx-rt.mnx, h=rt.mxy-rt.mny;
  if(w<30||h<30)return;
  vector<pair<D,P>> cands;
  const int G=13;
  int m=rt.pts.size();
  auto addPt=[&](D px,D py){
    if(inside(px,py,rt.pts))return;
    D d2=1e18;
    for(int k=0;k<m;k++){const P&a=rt.pts[k],&b=rt.pts[(k+1)%m];d2=min(d2,ptseg2(px,py,a.x,a.y,b.x,b.y));}
    if(d2>=36.0)cands.push_back({d2,{px,py}});
  };
  addPt(0.0, 0.0);
  addPt(0.5*(rt.mnx+rt.mxx), 0.5*(rt.mny+rt.mxy));
  for(int ix=1;ix<G;ix++)for(int iy=1;iy<G;iy++){
    addPt(rt.mnx+w*ix/G, rt.mny+h*iy/G);
  }
  sort(cands.begin(),cands.end(),[](const auto&a,const auto&b){return a.first>b.first;});
  int hcLimit=min<int>(4,cands.size());
  for(int ci=0;ci<(int)cands.size();ci++){
    auto&it=cands[ci];
    D px=it.second.x, py=it.second.y, bd2=it.first;
    // Hill-climb only top-4 pocket candidates to exact maximum inscribed circle center (fast O(1) startup)
    if(ci<hcLimit){
      for(D st=16.0;st>=2.0;st*=0.5){
        bool imp=true;
        for(int step=0;step<5 && imp;step++){
          imp=false;
          const D dx[4]={st,-st,0,0}, dy[4]={0,0,st,-st};
          for(int d=0;d<4;d++){
            D nx=px+dx[d], ny=py+dy[d];
            if(nx<=rt.mnx||nx>=rt.mxx||ny<=rt.mny||ny>=rt.mxy||inside(nx,ny,rt.pts))continue;
            D nd2=1e18;
            for(int k=0;k<m;k++){const P&a=rt.pts[k],&b=rt.pts[(k+1)%m];nd2=min(nd2,ptseg2(nx,ny,a.x,a.y,b.x,b.y));}
            if(nd2>bd2+1e-3){bd2=nd2;px=nx;py=ny;imp=true;}
          }
        }
      }
    }
    bool far=true;
    for(const Pocket&q:rt.pockets)if(hypot(q.x-px,q.y-py)<min(w,h)*0.16){far=false;break;}
    if(far){rt.pockets.push_back({px,py,sqrt(bd2)});if(rt.pockets.size()>=8)break;}
  }
}

static D maxPocketR[64];
static vector<int> hostGuest; // for each host type t, best guest circle type (or -1)

static void initOA(){
  OA.assign(NT,{});OAT.assign(NT,{});
  memset(maxPocketR,0,sizeof(maxPocketR));
  D avgSz=0;for(int t=0;t<NT;t++)avgSz+=T[t].sz;avgSz/=max(1,NT);
  for(int t=0;t<NT;t++){
    T[t].isSmall=(T[t].circle && T[t].r<avgSz*0.55) || (T[t].sz<avgSz*0.72);
    if(T[t].circle){
      OA[t].push_back(0.0);
      RotT rt;rt.a=0.0;rt.mnx=-T[t].r;rt.mxx=T[t].r;rt.mny=-T[t].r;rt.mxy=T[t].r;
      OAT[t].push_back(move(rt));
      T[t].pOrth=1.0;
      continue;
    }
    for(int k=0;k<4;k++)OA[t].push_back(k*M_PI/2);
    int m=T[t].v.size();vector<pair<D,D>> ed;
    D perim=0,axisAligned=0;
    for(int k=0;k<m;k++){
      auto&a=T[t].v[k],&b=T[t].v[(k+1)%m];
      D len=hypot(b.x-a.x,b.y-a.y), ang=atan2(b.y-a.y,b.x-a.x);
      perim+=len;
      D da=fabs(fmod(ang+8*M_PI,M_PI/2));da=min(da,M_PI/2-da);
      if(da<0.08)axisAligned+=len;
      ed.push_back({len,ang});
    }
    sort(ed.rbegin(),ed.rend());
    for(int e=0;e<min(m,4);e++)for(int k=0;k<4;k++){
      D a=fmod(-ed[e].second+k*M_PI/2+8*M_PI,2*M_PI);bool dup=false;
      for(D b:OA[t]){D d=fabs(a-b);d=min(d,2*M_PI-d);if(d<0.004){dup=true;break;}}
      if(!dup)OA[t].push_back(a);}
    // Add 24 uniform angles for non-axis-aligned / curved / star polygons
    int nUni=(m>16||axisAligned<0.45*perim)?24:8;
    for(int k=0;k<nUni;k++){
      D a=2*M_PI*k/nUni;bool dup=false;
      for(D b:OA[t]){D d=fabs(a-b);d=min(d,2*M_PI-d);if(d<0.03){dup=true;break;}}
      if(!dup)OA[t].push_back(a);
    }
    // Adaptive pOrth: high when polygon has substantial straight/axis-aligned edges, low for stars/curves
    T[t].pOrth=(axisAligned>=0.32*perim||m<=16&&axisAligned>=0.20*perim)?0.92:0.35;

    for(D a:OA[t]){
      RotT rt;rt.a=a;rt.mnx=1e18;rt.mxx=-1e18;rt.mny=1e18;rt.mxy=-1e18;
      D co=cos(a),si=sin(a);rt.pts.resize(m);
      for(int i=0;i<m;i++){
        D px=co*T[t].v[i].x-si*T[t].v[i].y,py=si*T[t].v[i].x+co*T[t].v[i].y;
        rt.pts[i]={px,py};rt.mnx=min(rt.mnx,px);rt.mxx=max(rt.mxx,px);rt.mny=min(rt.mny,py);rt.mxy=max(rt.mxy,py);
      }
      detectPockets(rt);
      for(const Pocket&pk:rt.pockets)if(t<64)maxPocketR[t]=max(maxPocketR[t],pk.r);
      OAT[t].push_back(move(rt));
    }
  }
  // Automatically match each concave host type to its largest fitting circle guest type
  hostGuest.assign(NT,-1);
  for(int h=0;h<NT;h++){
    if(T[h].circle || h>=64 || maxPocketR[h]<10.0)continue;
    D bestR=-1;
    for(int g=0;g<NT;g++){
      if(!T[g].circle)continue;
      if(T[g].r+GG+0.5<=maxPocketR[h] && T[g].r>bestR){bestR=T[g].r;hostGuest[h]=g;}
    }
  }
}

static inline void buildIdx(Pc&c,int t,int oi,D x,D y){
  const RotT&rt=OAT[t][oi];
  c.t=t;c.a=rt.a;
  D lo=-rt.mnx,hi=FW-rt.mxx; x=(lo>hi)?(lo+hi)/2:min(max(x,lo),hi);
  lo=-rt.mny;hi=FH-rt.mxy; y=(lo>hi)?(lo+hi)/2:min(max(y,lo),hi);
  c.x=x;c.y=y;c.x0=rt.mnx+x;c.x1=rt.mxx+x;c.y0=rt.mny+y;c.y1=rt.mxy+y;
  if(T[t].circle){c.w.clear();return;}
  int m=rt.pts.size();c.w.resize(m);
  for(int i=0;i<m;i++)c.w[i]={rt.pts[i].x+x,rt.pts[i].y+y};
}

static D curMaxX=0;
static vector<Pocket> pocketSeeds;
static D wTop=0.35,wFront=1.35,wContact=180,wSize=1.25,wWave=220.0,pWin=0.82;

static bool slideDirIdx(Pc&c,int oi,D ux,D uy,D st0){
  // adaptive step: grow on success (fast long slides), shrink on failure (precise contact)
  D st=st0;Pc n;bool moved=false;
  while(st>0.4){
    buildIdx(n,c.t,oi,c.x+ux*st,c.y+uy*st);
    if(fabs(n.x-c.x)+fabs(n.y-c.y)>1e-9&&freeAt(n)){c=n;moved=true;st=min(st*2.0,640.0);continue;}
    st*=0.5;}
  return moved;}

static D contactFrac(const Pc&c){
  int tot=0,hit=0;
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
  if(T[c.t].circle){
    D r=T[c.t].r;
    for(int k=0;k<16;k++){
      D ang=2*M_PI*k/16, px=c.x+r*cos(ang), py=c.y+r*sin(ang);tot++;
      bool h=(px<=2.5||py<=2.5||py>=FH-2.5);
      for(size_t q=0;q<nb.size()&&!h;q++){const Pc&o=pcs[nb[q]];
        if(T[o.t].circle){if(hypot(px-o.x,py-o.y)<=T[o.t].r+R)h=true;}
        else{
          if(px<o.x0-R||px>o.x1+R||py<o.y0-R||py>o.y1+R)continue;
          int n2=o.w.size();for(int e=0;e<n2;e++){const P&u=o.w[e],&v=o.w[(e+1)%n2];if(ptseg2(px,py,u.x,u.y,v.x,v.y)<=R2){h=true;break;}}
        }
      }
      if(h)hit++;
    }
    return tot?(D)hit/tot:0;
  }
  int m=c.w.size();
  for(int i=0;i<m;i++){const P&a=c.w[i],&b=c.w[(i+1)%m];int ns=max(1,(int)(hypot(b.x-a.x,b.y-a.y)/25));
    for(int k=0;k<ns;k++){D px=a.x+(b.x-a.x)*(k+0.5)/ns,py=a.y+(b.y-a.y)*(k+0.5)/ns;tot++;
      bool h=(px<=2.5||py<=2.5||py>=FH-2.5);
      for(size_t q=0;q<nb.size()&&!h;q++){const Pc&o=pcs[nb[q]];
        if(T[o.t].circle){if(hypot(px-o.x,py-o.y)<=T[o.t].r+R)h=true;}
        else{
          if(px<o.x0-R||px>o.x1+R||py<o.y0-R||py>o.y1+R)continue;
          int n2=o.w.size();for(int e=0;e<n2;e++){const P&u=o.w[e],&v=o.w[(e+1)%n2];if(ptseg2(px,py,u.x,u.y,v.x,v.y)<=R2){h=true;break;}}
        }
      }
      if(h)hit++;}}
  return tot?(D)hit/tot:0;}

struct Plc{bool ok=false;Pc c;D score=1e18;int oi=0;};
static Plc bestForType(int t,int K,int setDelta){
  Plc best;Pc c;int no=min<int>(4,OAT[t].size());
  bool small=T[t].isSmall;
  D wavePen=wWave*max(0,setDelta);

  auto nudgeFreeIdx=[&](Pc&c,int oi)->bool{
    for(int step=0;step<3;step++){
      if(gVis.size()<pcs.size())gVis.resize(pcs.size()+64,0);
      int st=++gStamp;
      int x0=max(0,min(GX-1,(int)((c.x0-GG)*GX/gMaxW)));
      int x1=max(0,min(GX-1,(int)((c.x1+GG)*GX/gMaxW)));
      int y0=max(0,min(GY-1,(int)((c.y0-GG)*GY/FH)));
      int y1=max(0,min(GY-1,(int)((c.y1+GG)*GY/FH)));
      D rx=0,ry=0,mp=0;
      for(int gx=x0;gx<=x1;gx++)for(int gy=y0;gy<=y1;gy++){
        for(int j:gCells[gx*GY+gy]){
          if(gVis[j]==st)continue;gVis[j]=st;
          const Pc&o=pcs[j];
          if(c.x1+GG<=o.x0||o.x1+GG<=c.x0||c.y1+GG<=o.y0||o.y1+GG<=c.y0)continue;
          D p=pen(c,o);
          if(p>0){
            mp=max(mp,p);
            D dx=c.x-o.x, dy=c.y-o.y, d=hypot(dx,dy);
            if(d<1e-6){dx=urand()-0.5;dy=urand()-0.5;d=hypot(dx,dy)+1e-6;}
            rx+=(dx/d)*p; ry+=(dy/d)*p;
          }
        }
      }
      if(mp<=0)return true;
      if(mp>T[t].sz*0.75)return false;
      D rn=hypot(rx,ry);if(rn<1e-9)return false;
      D mv=min(mp*1.15+0.5, T[t].sz*0.45);
      buildIdx(c,t,oi,c.x+rx/rn*mv,c.y+ry/rn*mv);
    }
    return freeAt(c);
  };

  auto evalCand=[&](int oi,D x,D y,bool slideDown,bool allowNudge=false,bool keepInPocket=false){
    buildIdx(c,t,oi,x,y);
    if(!freeAt(c)){
      if(!allowNudge||!nudgeFreeIdx(c,oi))return;
    }
    if(keepInPocket){
      D yPen=wTop*(slideDown?c.y0:(FH-c.y1));
      D sc=c.x0+yPen+wFront*max(0.0,c.x1-curMaxX)-wSize*T[t].sz+wavePen-wContact*1.2;
      if(sc<best.score){best.score=sc;best.c=c;best.ok=true;best.oi=oi;}
    }
    D uy=slideDown?-1.0:1.0;
    for(int r=0;r<3;r++){
      bool m=slideDirIdx(c,oi,-1,0,40);
      m|=slideDirIdx(c,oi,0,uy,40);
      m|=slideDirIdx(c,oi,-0.7071,0.7071*uy,24);
      if(!m)break;
    }
    D yPen=wTop*(slideDown?c.y0:(FH-c.y1));
    D base=c.x0+yPen+wFront*max(0.0,c.x1-curMaxX)-wSize*T[t].sz+wavePen;
    if(base-wContact>=best.score)return;
    D q=contactFrac(c);
    D sc=base-wContact*q;
    if(sc<best.score){best.score=sc;best.c=c;best.ok=true;best.oi=oi;}
  };

  // 1) Size-matched concave pocket probing for circles of ANY radius + small polygons
  if((small || T[t].circle) && !pocketSeeds.empty()){
    D needR=T[t].circle ? (T[t].r*0.72) : (T[t].sz*0.24);
    vector<int> matched;
    matched.reserve(pocketSeeds.size());
    for(int idx=0;idx<(int)pocketSeeds.size();idx++){
      if(pocketSeeds[idx].r>=needR)matched.push_back(idx);
    }
    if(!matched.empty()){
      if(T[t].circle){
        sort(matched.begin(),matched.end(),[](int a,int b){return pocketSeeds[a].x<pocketSeeds[b].x;});
        int np=min<int>(45,matched.size());
        for(int p=0;p<np;p++){
          if((p&7)==0&&now()>DEADLINE)return best;
          const Pocket&pk=pocketSeeds[matched[p]];
          evalCand(0,pk.x,pk.y,p%2==1,true,pk.r>=T[t].r+GG);
        }
      }else{
        int np=min<int>(small?35:18,matched.size());
        for(int p=0;p<np;p++){
          if((p&7)==0&&now()>DEADLINE)return best;
          const Pocket&pk=pocketSeeds[matched[rng()%matched.size()]];
          int oi=(urand()<T[t].pOrth)?(rng()%no):(rng()%OAT[t].size());
          evalCand(oi,pk.x,pk.y,p%2==1,useNudge && p<16);
        }
      }
    }
  }
  if(small){
    int maxGx=max(1,min(GX,(int)(curMaxX*GX/gMaxW)+1));
    for(int ctry=0;ctry<16;ctry++){
      if((ctry&7)==0&&now()>DEADLINE)return best;
      int gx=rng()%maxGx, gy=rng()%GY;
      if(gCells[gx*GY+gy].size()<=2){
        D px=(gx+urand())*(gMaxW/GX), py=(gy+urand())*(FH/GY);
        int oi=(urand()<T[t].pOrth)?(rng()%no):(rng()%OAT[t].size());
        evalCand(oi,px,py,ctry%2==1,false);
      }
    }
  }

  // 1a) Hexagonal tangent circle seeding when placing circles near existing circles
  if(T[t].circle && !pcs.empty()){
    int triesC=0;
    for(int q=0;q<12 && triesC<4;q++){
      const Pc&o=pcs[rng()%pcs.size()];
      if(!T[o.t].circle)continue;
      triesC++;
      D dist=T[t].r+T[o.t].r+GG+0.05;
      for(int h=0;h<6;h++){
        D ang=h*M_PI/3.0;
        evalCand(0,o.x+dist*cos(ang),o.y+dist*sin(ang),h>=3,false);
      }
    }
  }

  // 1b) Guaranteed-free frontier-slide probes: spawn just right of curMaxX across y-levels & orthogonal angles, slide left flush
  {
    D fx=min(FW-1.0, curMaxX+T[t].rad+8.0);
    int nFro=min<int>(4,OAT[t].size());
    for(int yi=0;yi<5;yi++){
      if(now()>DEADLINE)return best;
      D fy=FH*yi/4.0;
      for(int oi=0;oi<nFro;oi++){
        evalCand(oi,fx,fy,yi<=2);
      }
    }
  }

  int kEff=(!T[t].circle && T[t].v.size()>=120)?min(K,36):K;
  for(int k=0;k<kEff;k++){
    if((k&15)==0&&now()>DEADLINE)break;
    int oi=(urand()<T[t].pOrth)?(rng()%no):(rng()%OAT[t].size());
    D x, y=urand()*FH;
    if(!pcs.empty() && urand()<0.30){
      const Pc&o=pcs[rng()%pcs.size()];
      int side=k%3;
      D pad=T[t].sz*0.55+GG+2.0;
      if(side==0){x=o.x1+pad; y=0.5*(o.y0+o.y1)+(urand()-0.5)*T[t].sz;}
      else if(side==1){x=0.5*(o.x0+o.x1)+(urand()-0.5)*T[t].sz; y=o.y1+pad;}
      else{x=0.5*(o.x0+o.x1)+(urand()-0.5)*T[t].sz; y=o.y0-pad;}
    }else if(curMaxX>100.0 && urand()<(small?0.65:0.35)){
      x=urand()*min(FW,curMaxX+200.0);
    }else if(urand()<pWin){
      x=max(0.0,curMaxX-900)+urand()*(900+700);
    }else{
      x=urand()*FW;
    }
    evalCand(oi,x,y,k%3==0);
  }
  if(best.ok && !T[t].circle){
    const D das[4]={-0.04,0.04,-0.015,0.015};
    for(D da:das){
      if(now()>DEADLINE)break;
      Pc nc;build(nc,t,best.c.x,best.c.y,best.c.a+da);
      if(!freeAt(nc))continue;
      D uy=(best.c.y0<FH*0.4)?-1.0:1.0;
      auto slideA=[&](D ux,D uy2){D st=16;Pc nn;while(st>0.4){build(nn,t,nc.x+ux*st,nc.y+uy2*st,nc.a);if(fabs(nn.x-nc.x)+fabs(nn.y-nc.y)>1e-9&&freeAt(nn)){nc=nn;continue;}st*=0.5;}};
      for(int r=0;r<2;r++){slideA(-1,0);slideA(0,uy);}
      D yPen=wTop*((uy<0)?nc.y0:(FH-nc.y1));
      D sc=nc.x0+yPen+wFront*max(0.0,nc.x1-curMaxX)-wSize*T[t].sz+wavePen-wContact*contactFrac(nc);
      if(sc<best.score-1e-6){best.score=sc;best.c=nc;}
    }
  }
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
    pcs[i].x0=pcs[i].x1=pcs[i].y0=pcs[i].y1=-1e9;
    D uy=(saved.y0<FH*0.4)?-1.0:1.0;
    for(int r=0;r<3;r++){bool m=slideDir(c,-1,0,40);m|=slideDir(c,0,uy,40);if(!m)break;}
    c.s=saved.s;pcs[i]=c;
    if(fabs(c.x-saved.x)+fabs(c.y-saved.y)>1e-9)gridRebuild();
  }
  gridRebuild();
}

static void relocatePass(int rounds,int K2){
  for(int r=0;r<rounds;r++){
    if(now()>DEADLINE)break;
    vector<int> idx(pcs.size());iota(idx.begin(),idx.end(),0);
    sort(idx.begin(),idx.end(),[&](int a,int b){return pcs[a].x1>pcs[b].x1;});
    bool improved=false;
    for(int q=0;q<min<int>(8,idx.size())&&!improved;q++){
      if(now()>DEADLINE)break;
      int i=idx[q];Pc saved=pcs[i];int t=saved.t;
      pcs[i].x0=pcs[i].x1=pcs[i].y0=pcs[i].y1=-1e9;
      Pc best;bool ok=false;D bx=saved.x1-0.5;Pc c;int no=min<int>(4,OAT[t].size());
      // Probe size-matched pocket seeds for ANY piece (including large circles & L-shapes)
      if(!pocketSeeds.empty()){
        D needR=T[t].circle ? (T[t].r*0.72) : (T[t].sz*0.24);
        int triesP=0;
        for(size_t s=0;s<min<size_t>(60,pocketSeeds.size()) && triesP<35;s++){
          const Pocket&pk=pocketSeeds[rng()%pocketSeeds.size()];
          if(pk.r<needR || pk.x>=bx)continue;
          triesP++;
          int oi=(urand()<T[t].pOrth)?(rng()%no):(rng()%OAT[t].size());
          buildIdx(c,t,oi,pk.x,pk.y);
          if(c.x1>=bx||!freeAt(c))continue;
          for(int rr=0;rr<3;rr++){bool m=slideDirIdx(c,oi,-1,0,40);m|=slideDirIdx(c,oi,0,(s%2?-1.0:1.0),40);if(!m)break;}
          if(c.x1<bx){bx=c.x1;best=c;ok=true;}
        }
      }
      for(int k=0;k<K2;k++){
        if((k&31)==0&&now()>DEADLINE)break;
        int oi=(urand()<T[t].pOrth)?(rng()%no):(rng()%OAT[t].size());
        buildIdx(c,t,oi,urand()*bx,urand()*FH);
        if(c.x1>=bx||!freeAt(c))continue;
        for(int rr=0;rr<3;rr++){bool m=slideDirIdx(c,oi,-1,0,40);m|=slideDirIdx(c,oi,0,(k%2?-1.0:1.0),40);if(!m)break;}
        if(c.x1<bx){bx=c.x1;best=c;ok=true;}}
      if(ok){best.s=saved.s;pcs[i]=best;gridRebuild();improved=true;}else pcs[i]=saved;}
    if(!improved)break;}
}

// ---- build strategy (arm) parameters, chosen online by a bandit ----
static int ORDER_MODE=0;      // 0: global area-descending sequence (1 type / step), 1: set-wave (all types / step)
static D ORDER_NOISE=0.0;     // multiplicative log-normal noise on ordering key
static D ABORT_R=1.13;        // abort a build once the used length exceeds ABORT_R*L
static const D TOO_LONG=1e15; // returned by aborted builds
static D buildSeq(int n,int K){
  vector<pair<D,int>> seq;
  if(ORDER_MODE==3){
    // Host-Guest interleaved ordering: whenever a concave host is placed, immediately place its matching guest circle!
    vector<int> remQ(NT);
    for(int t=0;t<NT;t++)remQ[t]=T[t].qty*n;
    vector<int> order(NT);iota(order.begin(),order.end(),0);
    stable_sort(order.begin(),order.end(),[](int a,int b){return T[a].area>T[b].area;});
    for(int t:order){
      while(remQ[t]>0){
        seq.push_back({0.0,t});remQ[t]--;
        int g=hostGuest[t];
        if(g>=0 && remQ[g]>0){seq.push_back({0.0,g});remQ[g]--;}
      }
    }
  }else{
    for(int t=0;t<NT;t++)for(int q=0;q<T[t].qty*n;q++){
      D baseKey=(ORDER_MODE==2)?(T[t].rad*T[t].sz):T[t].area;
      D key=baseKey*(ORDER_NOISE>0?exp(ORDER_NOISE*nrand()):1.0);
      seq.push_back({key,t});}
    stable_sort(seq.begin(),seq.end(),[](const pair<D,int>&a,const pair<D,int>&b){return a.first>b.first;});
  }
  vector<int> placed(NT,0);
  for(size_t si=0;si<seq.size();si++){
    if(now()>DEADLINE)return 1e18;
    int t=seq[si].second;
    Plc p=bestForType(t,K,0);
    while(!p.ok){FW+=300;gridRebuild();if(FW>LT*3)return TOO_LONG;p=bestForType(t,K,0);if(now()>DEADLINE)return 1e18;}
    p.c.s=placed[t]/T[t].qty;placed[t]++;
    int newIdx=pcs.size();pcs.push_back(p.c);gridAdd(newIdx);curMaxX=max(curMaxX,p.c.x1);
    if(!T[t].circle){for(const Pocket&pk:OAT[t][p.oi].pockets)if(pocketSeeds.size()<2500)pocketSeeds.push_back({p.c.x+pk.x,p.c.y+pk.y,pk.r});}
    // Direct O(1) Host-Guest cavity fill when next item in ORDER_MODE==3 is the matched guest circle!
    if(ORDER_MODE==3 && si+1<seq.size() && hostGuest[t]==seq[si+1].second && !OAT[t][p.oi].pockets.empty()){
      int g=seq[si+1].second;
      for(const Pocket&pk:OAT[t][p.oi].pockets){
        if(pk.r<T[g].r+GG)continue;
        Pc gc;buildIdx(gc,g,0,p.c.x+pk.x,p.c.y+pk.y);
        if(freeAt(gc)){
          gc.s=placed[g]/T[g].qty;placed[g]++;
          int gi=pcs.size();pcs.push_back(gc);gridAdd(gi);curMaxX=max(curMaxX,gc.x1);
          si++;
          break;
        }
      }
    }
    if(curMaxX>LT*ABORT_R)return TOO_LONG;
  }
  return curExtent();}

static D buildAll(int n,int K){
  pcs.clear();pocketSeeds.clear();FW=LT*1.7;curMaxX=0;gridClear(FW);
  if(ORDER_MODE==0||ORDER_MODE==2||ORDER_MODE==3)return buildSeq(n,K);
  vector<int> rem(NT),placed(NT,0);int left=0;for(int t=0;t<NT;t++){rem[t]=T[t].qty*n;left+=rem[t];}
  while(left>0){
    if(now()>DEADLINE)return 1e18;
    if(curMaxX>LT*ABORT_R)return TOO_LONG;
    int minSet=n;
    for(int t=0;t<NT;t++)if(rem[t]>0)minSet=min(minSet,placed[t]/T[t].qty);
    Plc bp;int bt=-1;
    for(int t=0;t<NT;t++){
      if(!rem[t])continue;
      int curSet=placed[t]/T[t].qty;
      Plc p=bestForType(t,K,curSet-minSet);
      if(p.ok&&p.score<bp.score){bp=p;bt=t;}
    }
    if(bt<0){FW+=300;gridRebuild();continue;}
    bp.c.s=placed[bt]/T[bt].qty;placed[bt]++;rem[bt]--;left--;
    int newIdx=pcs.size();pcs.push_back(bp.c);gridAdd(newIdx);curMaxX=max(curMaxX,bp.c.x1);
    if(!T[bt].circle){
      for(const Pocket&pk:OAT[bt][bp.oi].pockets){
        if(pocketSeeds.size()<2500)pocketSeeds.push_back({bp.c.x+pk.x,bp.c.y+pk.y,pk.r});
      }
    }
  }
  return curExtent();}

static int RELOC_ROUNDS=250,RELOC_K=2500;
static bool hasSmallTypes=false;
static void randParams(bool div){
  if(hasSmallTypes){
    wTop=0.12;wFront=1.55;wContact=210;wSize=1.25;wWave=180.0;pWin=0.72;
    if(!div)return;
    wTop=0.04+0.30*urand();wFront=1.1+0.9*urand();wContact=140+180*urand();
    wSize=0.8+1.1*urand();wWave=60.0+220.0*urand();pWin=0.50+0.30*urand();
  }else{
    wTop=0.14;wFront=1.60;wContact=210;wSize=1.55;wWave=0.0;pWin=0.75;
    if(!div)return;
    wTop=0.05+0.35*urand();wFront=1.1+1.0*urand();wContact=130+180*urand();
    wSize=1.1+0.8*urand();wWave=0.0;pWin=0.55+0.30*urand();
  }
}

int main(int argc,char**argv){
  if(argc<5){fprintf(stderr,"usage: nest5 in.txt out.txt seconds seed [K=100]\n");return 1;}
  FILE*f=fopen(argv[1],"r");D L,W;if(fscanf(f,"%lf %lf %d",&L,&W,&NT)!=3)return 1;LT=L;FH=W;T.resize(NT);
  for(int i=0;i<NT;i++){int circ,m;if(fscanf(f,"%d %d",&T[i].qty,&circ)!=2)return 1;T[i].circle=circ;
    if(circ){D r;if(fscanf(f,"%lf",&r)!=1)return 1;T[i].r=r;T[i].area=M_PI*r*r;T[i].rad=r;T[i].sz=sqrt(T[i].area);}
    else{if(fscanf(f,"%d",&m)!=1)return 1;T[i].v.resize(m);for(auto&p:T[i].v)if(fscanf(f,"%lf %lf",&p.x,&p.y)!=2)return 1;
      D A=0,r2=0;for(int k=0;k<m;k++){auto&a=T[i].v[k],&b=T[i].v[(k+1)%m];A+=a.x*b.y-a.y*b.x;r2=max(r2,a.x*a.x+a.y*a.y);}
      T[i].area=fabs(A)/2;T[i].rad=sqrt(r2);T[i].sz=sqrt(T[i].area);}
  }
  fclose(f);
  D tStart=now(), DT=atof(argv[3]);rng.seed(atoll(argv[4]));DEADLINE=tStart+max(0.5,DT-0.6);string out=argv[2];int K=argc>5?atoi(argv[5]):100;
  SC.assign(NT,vector<D>(NT));for(int i=0;i<NT;i++)for(int j=0;j<NT;j++)SC[i][j]=pow(T[i].area*T[j].area,0.25)/10.0;
  EA.assign(NT,{});for(int i=0;i<NT;i++){int m=T[i].v.size();if(T[i].circle)continue;
    for(int k=0;k<m;k++){auto&a=T[i].v[k],&b=T[i].v[(k+1)%m];if(hypot(b.x-a.x,b.y-a.y)>0.15*T[i].sz)EA[i].push_back(atan2(b.y-a.y,b.x-a.x));}}
  initOA();
  hasSmallTypes=false;useNudge=false;
  for(int i=0;i<NT;i++){
    if(T[i].isSmall)hasSmallTypes=true;
    if(T[i].circle || T[i].v.size()>=128)useNudge=true;
  }

  D Aset=0;for(auto&t:T)Aset+=t.qty*t.area;int U=(int)(L*W/Aset);
  randParams(false);
  int best=0;vector<Pc> bestPcs;D bestLen=0;
  int nStart=max(1,(int)(U*0.5));
  // ---------------- online bandit (UCB1) over build strategies ----------------
  struct Arm{int mode;D noise;bool div;D sum=0;int cnt=0;};
  bool hasHostGuest=false;
  for(int h=0;h<NT;h++)if(hostGuest[h]>=0 && T[hostGuest[h]].r>=35.0){hasHostGuest=true;break;}
  vector<Arm> arms={{0,0.0,false},{3,0.0,false},{0,0.10,true},{0,0.28,true},{2,0.0,false},{1,0.0,false},{1,0.0,true}};
  if(hasHostGuest)swap(arms[0],arms[1]);
  int totalPulls=0;
  auto pickArm=[&]()->int{
    for(size_t i=0;i<arms.size();i++)if(arms[i].cnt==0)return (int)i;
    int bi=0;D bv=-1e18;
    for(size_t i=0;i<arms.size();i++){D v=arms[i].sum/arms[i].cnt+0.06*sqrt(2.0*log((D)totalPulls+1)/arms[i].cnt);if(v>bv){bv=v;bi=(int)i;}}
    return bi;};
  auto applyArm=[&](int a){ORDER_MODE=arms[a].mode;ORDER_NOISE=arms[a].noise;randParams(arms[a].div);};
  {
    int lo=1,hi=U,ans=1;
    double calEnd=min(DEADLINE, tStart+max(1.5, DT*0.25));
    while(lo<=hi&&now()<calEnd){
      int mid=(lo+hi)/2;
      applyArm(0);
      D len=buildAll(mid,12);
      if(len<=LT+1e-9){if(mid>best){best=mid;bestPcs=pcs;bestLen=len;save(out,best,len);}}
      if(len<=LT*1.08){ans=mid;lo=mid+1;}else{hi=mid-1;}
    }
    nStart=ans;
  }
  fprintf(stderr,"calibration: start n=%d (best=%d, U=%d) t=%.1fs\n",nStart,best,U,DEADLINE-now());

  auto solveTarget=[&](int target)->bool{
    vector<Pc> bp;D bl=1e18;int tries=0;double tEnd=now()+max(5.0,(DEADLINE-now())*0.42);
    while((now()<tEnd||tries<1)&&now()<DEADLINE){
      int a=pickArm();applyArm(a);
      int kUse=(arms[a].mode==1)?min(K,60):K;
      D len=buildAll(target,kUse);
      if(len>=1e17)break;
      if(len<TOO_LONG*0.5){
        compactPass();
        if(curExtent()>LT&&now()<DEADLINE)relocatePass(RELOC_ROUNDS,RELOC_K);
        len=curExtent();
        if(len<bl){bl=len;bp=pcs;}
      }
      D rew=(len<TOO_LONG*0.5)?min(1.15,LT/len):0.85;
      arms[a].sum+=rew;arms[a].cnt++;totalPulls++;tries++;
      if(bl<=LT)break;}
    fprintf(stderr,"[n=%d] best ordered length=%.0f after %d builds\n",target,bl,tries);
    if(bp.empty())return false;
    pcs=bp;D cur=bl;bool ok=cur<=LT+1e-9;
    if(!ok&&bl<LT*1.045&&DEADLINE-now()>0.8){
      D r=0.01;while(cur>LT+1e-9&&DEADLINE-now()>0.4){
        D Ln=max(LT,cur*(1-r));D ratio=Ln/cur;vector<Pc> backup=pcs;D bk=cur;FW=Ln;
        for(auto&p:pcs){Pc c;build(c,p.t,p.x*ratio,p.y,p.a);c.s=p.s;p=c;}
        bool g=gls(min(12.0,max(0.5,DEADLINE-now())),120,50,50);
        if(g){cur=curExtent();}else{pcs=backup;cur=bk;FW=cur;r*=0.5;if(r<0.0004)break;}}
      ok=cur<=LT+1e-9;fprintf(stderr,"   GLS -> length=%.1f %s\n",cur,ok?"OK":"fail");}
    if(ok){FW=LT;best=target;bestPcs=pcs;bestLen=cur;save(out,best,cur);fprintf(stderr,"==> n=%d feasible util=%.2f%%\n",best,100.0*best*Aset/(L*W));return true;}
    return false;
  };

  // Insert one more complete set into the holes of the best feasible layout (fixed length L).
  // Pieces that do not fit greedily are dropped in with overlap and resolved by GLS (sparrow-style).
  auto tryInsert=[&](int target,double tl)->bool{
    if(best!=target-1||bestPcs.empty()||now()>DEADLINE)return false;
    pcs=bestPcs;FW=LT;curMaxX=curExtent();gridRebuild();pocketSeeds.clear();
    vector<int> seq;for(int t=0;t<NT;t++)for(int q=0;q<T[t].qty;q++)seq.push_back(t);
    stable_sort(seq.begin(),seq.end(),[](int a,int b){return T[a].area>T[b].area;});
    D savedWin=pWin;randParams(false);pWin=0.2;
    vector<int> failed;
    for(int t:seq){
      if(now()>DEADLINE){pWin=savedWin;return false;}
      Plc p=bestForType(t,min(K,80),0);
      if(p.ok){p.c.s=target-1;int ni=pcs.size();pcs.push_back(p.c);gridAdd(ni);curMaxX=max(curMaxX,p.c.x1);}
      else failed.push_back(t);
    }
    pWin=savedWin;
    bool ok=failed.empty();
    if(!ok){
      for(int t:failed){Pc c;D a=OA[t][rng()%OA[t].size()];build(c,t,urand()*FW,urand()*FH,a);c.s=target-1;pcs.push_back(c);}
      ok=gls(min(tl,max(0.5,DEADLINE-now())),220,60,60);
    }
    if(ok&&curExtent()<=LT+1e-9){
      best=target;bestPcs=pcs;bestLen=curExtent();save(out,best,bestLen);
      fprintf(stderr,"==> n=%d feasible by insertion (%zu via GLS) util=%.2f%%\n",best,failed.size(),100.0*best*Aset/(L*W));
      return true;}
    return false;
  };

  // 1) Fast incremental insertion climb from best (0.2-1s per set)
  while(best<U&&now()<DEADLINE){
    if(!tryInsert(best+1,max(1.5,(DEADLINE-now())*0.20)))break;
  }
  // 2) Full-rebuild UCB1 bandit search for next targets
  int fails=0;
  while(best<U&&now()<DEADLINE){
    int target=best+1;
    if(tryInsert(target,max(1.5,(DEADLINE-now())*0.25))){fails=0;continue;}
    if(now()>DEADLINE)break;
    if(solveTarget(target)){fails=0;continue;}
    if(++fails>=2)break;
  }
  if(best==0){FILE*f2=fopen(out.c_str(),"w");fprintf(f2,"0 0\n");fclose(f2);}
  for(size_t i=0;i<arms.size();i++)fprintf(stderr,"arm%zu mode=%d noise=%.2f div=%d pulls=%d avg=%.4f\n",i,arms[i].mode,arms[i].noise,(int)arms[i].div,arms[i].cnt,arms[i].cnt?arms[i].sum/arms[i].cnt:0.0);
  fprintf(stderr,"final n=%d\n",best);return 0;}
