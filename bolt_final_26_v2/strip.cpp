// Conservative horizontal bands. Every occupied interval covers the whole
// polygon section within that band, not just a sample at its midpoint.
#include <algorithm>
#include <cmath>
#include <numeric>
#include <random>
#include <vector>
using namespace std;
struct Shape {
    double dx,dy,w,h,area;
    vector<double> l,r;
    int pivot;
};
struct Span {double l,r;};
using Row=vector<Span>;
static Shape profile(const double *p,int n,int sign,double step,int H) {
    double x0=1e100,y0=x0,x1=-x0,y1=-x0,a=0;
    for(int i=0;i<n;i++){
        double x=sign*p[2*i], y=sign*p[2*i+1];
        x0=min(x0,x);x1=max(x1,x);y0=min(y0,y);y1=max(y1,y);
        int j=(i+1)%n;
        a+=x*sign*p[2*j+1]-y*sign*p[2*j];
    }
    int rows=max(1,min(H,(int)ceil((y1-y0)/step-1e-10)));
    Shape b{-x0,-y0,x1-x0,y1-y0,abs(a)*.5,vector<double>(rows,1e100),vector<double>(rows,-1e100),0};
    for(int i=0;i<n;i++){
        int j=(i+1)%n;
        double x=sign*p[2*i]-x0,y=sign*p[2*i+1]-y0;
        double u=sign*(p[2*j]-p[2*i]),v=sign*(p[2*j+1]-p[2*i+1]);
        int low=max(0,int(floor(min(y,y+v)/step-1e-10)));
        int high=min(rows-1,int(floor(max(y,y+v)/step+1e-10)));
        for(int k=low;k<=high;k++){
            double f=v?clamp((k*step-y)/v,0.,1.):0.;
            double g=v?clamp(((k+1)*step-y)/v,0.,1.):1.;
            b.l[k]=min(b.l[k],x+min(f*u,g*u));
            b.r[k]=max(b.r[k],x+max(f*u,g*u));
        }
    }
    for(int j=0;j<rows;j++) if(b.r[j]-b.l[j]>b.r[b.pivot]-b.l[b.pivot])b.pivot=j;
    return b;
}
// Earliest feasible translation along x, jumping over forbidden intervals.
// Start on the widest row, then recheck all rows whenever x increases.
static double insert_x(const vector<Row>& rows,const Shape& b,int k,double limit) {
    int h=b.l.size(),j=b.pivot,ok=0;
    double x=0;
    while(ok<h && x<limit){
        auto &r=rows[k+j];
        double l=x+b.l[j];
        auto it=lower_bound(r.begin(),r.end(),l,[](Span a,double v){return a.r<=v+1e-9;});
        if(it!=r.end() && it->l<x+b.r[j]-1e-9){
            x=it->r-b.l[j];ok=0;
        }else{
            ok++; if(++j==h)j=0;
        }
    }
    return x;
}
#include "slate.hpp"
// mode 0 = fixed, 1 = common direction per set, 2 = free per piece
extern "C" double nest(int N,double W,int H,int mode,int seed,const int *nv,
    const double *pts,const int *sid,double *out, const int *pinned, const int *force, const double *obstacles){
    double step=W/H;
    vector<Shape> shapes;
    vector<int> seq(N),direction(N);
    vector<double> key(N);
    mt19937 rng(seed);
    uniform_real_distribution<double> rand01(0,1);
    for(int i=0;i<N;i++)direction[i]=(seed==0?i%2:seed==1?0:int(rng()%2));
    for(int i=0;i<N;i++){
        for(int s:{1,-1})shapes.push_back(profile(pts,nv[i],s,step,H));
        pts+=2*nv[i];
        auto &b=shapes[2*i];
        if(b.h>W+1e-8)return -1;
        key[i]=seed%5==1?b.h*b.h:seed%5==3?b.w*b.h:b.area;
        if(seed>=2)key[i]*=1+(rand01( rng )-.5)*(seed%3==0?.8:.28);
    }
    iota(seq.begin(),seq.end(),0);
    stable_sort(seq.begin(),seq.end(),[&](int a,int b){return key[a]>key[b];});
    vector<Pair> pairs = !pinned && seed%3==2 ? slates(shapes,direction,sid,H,mode,seq) : vector<Pair>(N);
    vector<double> front(H),sum(H+1);
    vector<Row> rows(H);
    double end=0,weight=seed==0?1.3:0.3+rand01(rng)*2.2;
    if(pinned){
        for(int i:seq)if(pinned[i]){
            for(int j=0;j<H;j++){
                const double *lr=obstacles+2*(i*H+j);
                if(lr[1]<=lr[0])continue;
                rows[j].push_back({lr[0],lr[1]});
                front[j]=max(front[j],lr[1]);end=max(end,lr[1]);
            }
        }
        for(auto &row:rows){
            sort(row.begin(),row.end(),[](Span a,Span b){return a.l<b.l;});
            Row merged;
            for(Span a:row){
                if(!merged.empty() && a.l<=merged.back().r)merged.back().r=max(merged.back().r,a.r);
                else merged.push_back(a);
            }
            row.swap(merged);
        }
    }
    for(int i:seq){
        if(pinned && pinned[i])continue;
        auto &pair=pairs[i];
        if(pair.other==-2)continue;
        bool joined=pair.other>=0;
        double best=1e100,X=0;
        int K=0,win=0;
        partial_sum(front.begin(),front.end(),sum.begin()+1);
        for(int a=0;a<2;a++){
            if(force && force[i]>=0){
                if(a!=force[i])continue;
            }else if((mode==0 && a)||(mode==1 && a!=direction[sid[i]]))continue;
            if(joined && a!=pair.sa)continue;
            auto &b=joined?pair.shape:shapes[2*i+a];
            int h=b.l.size();
            double mass=accumulate(b.r.begin(),b.r.end(),0.);
            for(int k=0;k+h<=H;k++){
                double x=0;
                for(int j=0;j<h;j++)x=max(x,front[k+j]-b.l[j]);
                double waste=(mass+x*h-sum[k+h]+sum[k]-b.area/step)/h;
                double score=x+b.w*.5+weight*waste+.00005*k;
                // Small pieces can go behind the frontier, inside a cavity.
                if((pinned || b.area<.09*W*W) && x>0 && best>b.w*.5){
                    double inside=insert_x(rows,b,k,min(x,best-b.w*.5));
                    if(inside<x-1e-7 && inside+b.w*.5<best){
                        x=inside; score=x+b.w*.5+.00005*k;
                    }
                }
                if(score<best){best=score;X=x;K=k;win=a;}
            }
        }
        auto &b=joined?pair.shape:shapes[2*i+win];
        for(int j=0;j<(int)b.l.size();j++){
            auto &row=rows[K+j];
            Span add{X+b.l[j],X+b.r[j]};
            auto it=lower_bound(row.begin(),row.end(),add.l,[](Span a,double v){return a.l<v;});
            row.insert(it,add);
            front[K+j]=max(front[K+j],add.r);
        }
        end=max(end,X+b.w);
        auto emit=[&](int idx,int a,int dy,double dx){
            auto &v=shapes[2*idx+a];
            out[3*idx]=a?-1:1; out[3*idx+1]=X+dx+v.dx;out[3*idx+2]=(K+dy)*step+v.dy;
        };
        emit(i,win,pair.ya,0);
        if(joined)emit(pair.other,pair.sb,pair.yb,pair.dx);
    }
    return end;
}
#include "tighten.hpp"
