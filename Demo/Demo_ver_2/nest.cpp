// Sparrow-style nesting solver for the IT Hackathon 2026 fabric problem.
// Pipeline: greedy insert of a new set at the right end -> shrink strip length with
// Guided Local Search (overlap allowed temporarily, weights on colliding pairs) -> exact feasibility.
#include <bits/stdc++.h>
#ifdef _WIN32
#include <windows.h>
#endif
using namespace std;
typedef double D;
static constexpr D PI=3.14159265358979323846;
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
static inline float getw(int i,int j){if(i>j)swap(i,j);auto it=Wt.find((long long)i*100000+j);return it==Wt.end()?1.f:it->second;}
static D evalPc(int i,const Pc&c,D cutoff){
  D s=0;int N=pcs.size();
  for(int j=0;j<N;j++){if(j==i)continue;const Pc&o=pcs[j];
    if(c.x1+GG<=o.x0||o.x1+GG<=c.x0||c.y1+GG<=o.y0||o.y1+GG<=c.y0)continue;
    D p=pen(c,o);if(p>0){s+=p*SC[c.t][o.t]*getw(i,j);if(s>=cutoff)return s;}}
  return s;}
static bool freeAt(const Pc&c){
  for(const Pc&o:pcs){
    if(c.x1+GG<=o.x0||o.x1+GG<=c.x0||c.y1+GG<=o.y0||o.y1+GG<=c.y0)continue;
    if(pen(c,o)>0)return false;}
  return true;}
static void refine(int i,Pc&c,D&v){
  D st=25,as=0.12;Pc n;
  while(st>0.4&&v>0){
    bool imp=false;
    for(int k=0;k<6;k++){
      D dx=0,dy=0,da=0;if(k==0)dx=st;else if(k==1)dx=-st;else if(k==2)dy=st;else if(k==3)dy=-st;else if(k==4)da=as;else da=-as;
      build(n,c.t,c.x+dx,c.y+dy,c.a+da);D vv=evalPc(i,n,v);
      if(vv<v){c=n;v=vv;imp=true;if(v<=0)return;}}
    if(!imp){st*=0.5;as*=0.5;}}
}
struct Cand{D v;Pc c;};
static void movePiece(int i,int NG,int NF){
  Pc cur=pcs[i];int t=cur.t;D sz=T[t].sz;
  D cv=evalPc(i,cur,1e18);
  vector<Cand> top;top.push_back({cv,cur});
  auto consider=[&](const Pc&c){
    D cut=top.size()<3?1e18:top.back().v;D v=evalPc(i,c,cut);
    if(v<cut||top.size()<3){top.push_back({v,c});sort(top.begin(),top.end(),[](const Cand&a,const Cand&b){return a.v<b.v;});if(top.size()>3)top.pop_back();}};
  Pc c;
  for(int k=0;k<NG;k++){build(c,t,urand()*FW,urand()*FH,urand()*2*PI);consider(c);}
  for(int k=0;k<NF;k++){
    D s1=(urand()<0.5)?sz*0.35:sz*0.06,a1=(urand()<0.4)?0.0:((urand()<0.5)?0.6:0.1);
    build(c,t,cur.x+nrand()*s1,cur.y+nrand()*s1,cur.a+nrand()*a1);consider(c);}
  Cand bestc=top[0];
  for(auto&cd:top){Pc cc=cd.c;D v=cd.v;refine(i,cc,v);if(v<bestc.v){bestc.v=v;bestc.c=cc;}}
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
    for(int i:cl){if(col[i].empty())continue;movePiece(i,NG,NF);recompCol(i);}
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
    build(c,t,x,urand()*FH,urand()*2*PI);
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
  FILE*f=fopen((fn+".tmp").c_str(),"w");if(!f)return;fprintf(f,"%d %.6f\n",n,len);
  for(auto&p:pcs)fprintf(f,"%d %d %.12f %.12f %.12f\n",p.s,p.t,p.x,p.y,p.a);fclose(f);
#ifdef _WIN32
  MoveFileExA((fn+".tmp").c_str(),fn.c_str(),MOVEFILE_REPLACE_EXISTING);
#else
  rename((fn+".tmp").c_str(),fn.c_str());
#endif
}

int main(int argc,char**argv){
  if(argc<5){fprintf(stderr,"usage: nest in.txt out.txt seconds seed [resume.txt]\n");return 1;}
  FILE*f=fopen(argv[1],"r");D L,W;fscanf(f,"%lf %lf %d",&L,&W,&NT);LT=L;FH=W;T.resize(NT);
  for(int i=0;i<NT;i++){int circ,m;fscanf(f,"%d %d",&T[i].qty,&circ);T[i].circle=circ;
    if(circ){D r;fscanf(f,"%lf",&r);T[i].r=r;int N=48;D R=r/cos(PI/N);for(int k=0;k<N;k++)T[i].v.push_back({R*cos(2*PI*k/N),R*sin(2*PI*k/N)});}
    else{fscanf(f,"%d",&m);T[i].v.resize(m);for(auto&p:T[i].v)fscanf(f,"%lf %lf",&p.x,&p.y);}
    D A=0,r2=0;int m2=T[i].v.size();for(int k=0;k<m2;k++){auto&a=T[i].v[k],&b=T[i].v[(k+1)%m2];A+=a.x*b.y-a.y*b.x;r2=max(r2,a.x*a.x+a.y*a.y);}
    T[i].area=fabs(A)/2;if(circ)T[i].area=PI*T[i].r*T[i].r;T[i].rad=sqrt(r2);T[i].sz=sqrt(T[i].area);}
  fclose(f);
  D DT=atof(argv[3]);rng.seed(atoll(argv[4]));DEADLINE=now()+DT;string out=argv[2];
  SC.assign(NT,vector<D>(NT));for(int i=0;i<NT;i++)for(int j=0;j<NT;j++)SC[i][j]=pow(T[i].area*T[j].area,0.25)/10.0;
  int per=0;D Aset=0;for(auto&t:T){per+=t.qty;Aset+=t.qty*t.area;}
  int n=0;vector<Pc> feas;D feasLen=0;
  if(argc>5){FILE*r=fopen(argv[5],"r");if(r){D len;int nn;if(fscanf(r,"%d %lf",&nn,&len)==2){n=nn;int s,t;D x,y,a;FW=LT;
        while(fscanf(r,"%d %d %lf %lf %lf",&s,&t,&x,&y,&a)==5){Pc c;build(c,t,x,y,a);c.s=s;pcs.push_back(c);}
        feas=pcs;feasLen=curExtent();}fclose(r);}}
  int NG=getenv("NG")?atoi(getenv("NG")):40,NF=getenv("NF")?atoi(getenv("NF")):40;int MNI=getenv("MNI")?atoi(getenv("MNI")):60;
  fprintf(stderr,"types=%d per_set=%d Aset=%.0f upper=%d start_n=%d\n",NT,per,Aset,(int)(L*W/Aset),n);
  vector<Pc> carry;D carryLen=1e18;int carryTarget=-1;
  while(now()<DEADLINE){
    pcs=feas;int target=n+1;
    D cur;D r=0.01;
    if(carryTarget==target&&!carry.empty()){pcs=carry;cur=carryLen;FW=cur;r=0.003;
      fprintf(stderr,"[n=%d] resume from carried layout length=%.1f\n",target,cur);}
    else{
    D Lc=curExtent();FW=max(Lc+Aset/(FH*0.5)+400,800.0);D anchor=max(0.0,Lc-600);
    vector<pair<D,int>> ord;for(int t=0;t<NT;t++)for(int q=0;q<T[t].qty;q++)ord.push_back({T[t].area*(0.7+0.6*urand()),t});
    sort(ord.rbegin(),ord.rend());
    bool okAll=true;
    for(auto&o:ord){
      int tries=0;while(!placeGreedy(o.second,target,anchor,300)){FW+=150;if(++tries>40){okAll=false;break;}}
      if(!okAll)break;}
    if(!okAll){pcs=feas;continue;}
    cur=curExtent();FW=cur;
    fprintf(stderr,"[n=%d] greedy length=%.0f (target %.0f)\n",target,cur,LT);}
    bool fail=false;
    while(cur>LT+1e-9){
      D Ln=max(LT,cur*(1-r));D ratio=Ln/cur;
      vector<Pc> backup=pcs;D bk=cur;
      FW=Ln;for(auto&p:pcs){Pc c;build(c,p.t,p.x*ratio,p.y,p.a);c.s=p.s;p=c;}
      double tl=min(200.0,max(5.0,(DEADLINE-now())));
      bool ok=gls(tl,MNI,NG,NF);
      if(ok){cur=curExtent();fprintf(stderr,"  shrink ok -> %.1f (r=%.4f) t_left=%.0f\n",cur,r,DEADLINE-now());}
      else{pcs=backup;cur=bk;FW=cur;r*=0.5;fprintf(stderr,"  shrink fail, r=%.4f\n",r);if(r<0.0004||now()>DEADLINE){fail=true;break;}}
    }
    if(!fail&&cur<=LT+1e-9){
      FW=LT;n=target;feas=pcs;feasLen=cur;save(out,n,cur);
      fprintf(stderr,"==> n=%d feasible, length=%.1f, util=%.2f%%\n",n,cur,100.0*n*Aset/(L*W));
    }else{if(cur<carryLen||carryTarget!=target){carry=pcs;carryLen=cur;carryTarget=target;}
      pcs=feas;fprintf(stderr,"n=%d failed; best length for it=%.1f\n",target,cur);if(now()>DEADLINE)break;}
  }
  if(n>0){pcs=feas;save(out,n,feasLen);}
  else{FILE*f2=fopen(out.c_str(),"w");fprintf(f2,"0 0\n");fclose(f2);}
  fprintf(stderr,"final n=%d\n",n);return 0;}


