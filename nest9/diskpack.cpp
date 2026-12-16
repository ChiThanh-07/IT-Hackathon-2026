#include <numeric>
#include <algorithm>
#include <cmath>
#include <vector>
#include <queue>
#include <random>
#include <chrono>
using namespace std;
using Clock=chrono::steady_clock;
struct P{
 double x,y;
 P operator+(P b)const{return {x+b.x,y+b.y};}
 P operator-(P b)const{return {x-b.x,y-b.y};}
 P operator*(double a)const{return {x*a,y*a};}
 double sq()const{return x*x+y*y;}
};
struct Option{double key;P p;bool operator<(const Option &b)const{return key>b.key;}};
struct Edge{int a,b; double d;};
double sq(double a){return a*a;}
constexpr double gap=1.00008;
struct Search{
 int n;double L,W;const double*r;P*p;
 vector<int> order;
 mt19937 rng;
 Clock::time_point end;
 bool expired(){return Clock::now()>=end;}
 // For each repeated radius keep a heap of tangent locations. Newly placed disks
 // invalidate candidates lazily, so positions need not be rebuilt per copy.
 bool place(double skew){
    priority_queue<Option> q;
    double R=0;
    for(int k=0;k<n;k++){
        int i=order[k];double b=r[i];
        if(expired() || b*2>min(L,W))return false;
        auto add=[&](double x,double y){
            if(y<b-1e-8||y>W-b+1e-8||x<b-1e-8||x>L*1.4-b)return;
            q.push({x+skew*y,{max(b,x),clamp(y,b,W-b)}});
        };
        auto generate=[&](int a){
            int j=order[a];double d=b+r[j]+gap;
            P v=p[j];
            for(double y:{b,W-b}){
                double s=d*d-sq(y-v.y);
                if(s>=0){add(v.x+sqrt(s),y);add(v.x-sqrt(s),y);}
            }
            double z=d*d-sq(b-v.x);
            if(z>=0){add(b,v.y+sqrt(z));add(b,v.y-sqrt(z));}
            for(int h=0;h<a;h++){
                int l=order[h];P u=p[l]-v;double e=r[l]+b+gap;
                double g=u.sq();if(g>sq(d+e)||g<1e-15)continue;
                double t=(g+d*d-e*e)/(2*g),s=d*d/g-t*t;
                if(s<0)continue;
                P m=v+u*t;double w=sqrt(s);
                add(m.x-u.y*w,m.y+u.x*w);add(m.x+u.y*w,m.y-u.x*w);
            }
        };
        if(b!=R){
            R=b;q={};add(b,b);add(b,W-b);
            for(int h=0;h<k;h++)generate(h);
        }else if(k)generate(k-1);
        bool found=false;
        while(!q.empty()){
            P v=q.top().p;q.pop();
            bool ok=true;
            for(int h=k-1;h>=0;h--){
                int j=order[h];
                if((p[j]-v).sq()<sq(b+r[j]+gap-1e-7)){ok=false;break;}
            }
            if(ok){p[i]=v;found=true;break;}
        }
        if(!found)return false;
    }
    return true;
 }
 bool relax(int steps){
    double extent=L;
    for(int i=0;i<n;i++)extent=max(extent,p[i].x+r[i]);
    for(int i=0;i<n;i++)p[i].x=r[i]+(p[i].x-r[i])*(L-2*r[i])/max(1e-12,extent-2*r[i]);
    vector<P> speed(n),grad(n),ref(n);
    vector<Edge> pairs;vector<int> perm=order;
    double skin=max(2.,min(30.,r[order[n/2]]*.42));
    double moved=1e30,best=1e99;
    int last=0;
    for(int it=0;it<steps;it++){
        if(it%16==0&&expired())return false;
        if(moved>=sq(.49*skin)){
            sort(perm.begin(),perm.end(),[&](int i,int j){return p[i].x-r[i]<p[j].x-r[j];});
            pairs.clear();
            for(int k=0;k<n;k++){
                int i=perm[k];double lim=p[i].x+r[i]+skin+gap;
                for(int a=k+1;a<n;a++){
                    int j=perm[a];if(p[j].x-r[j]>lim)break;
                    double d=r[i]+r[j]+gap;
                    if((p[j]-p[i]).sq()<sq(d+skin))pairs.push_back({i,j,d});
                }
            }
            copy(p,p+n,ref.begin());
        }
        fill(grad.begin(),grad.end(),P{0.,0.});
        double loss=0,worst=0;
        for(auto [i,j,d]:pairs){
            P v=p[j]-p[i];double ds=v.sq();
            if(ds>=d*d)continue;
            double a=sqrt(max(1e-20,ds)),err=d-a;
            worst=max(worst,err);loss+=err*err;
            P f=v*(err/a);grad[i]=grad[i]-f;grad[j]=grad[j]+f;
        }
        if(worst<.00006)return true;
        if(loss<best*.995){best=loss;last=it;}
        if(it-last>110)return false;
        moved=0;
        double momentum=min(.976,it/(it+3.0));
        for(int i=0;i<n;i++){
            P u=p[i]+speed[i]*momentum+grad[i]*.29;
            u.x=clamp(u.x,r[i],L-r[i]);u.y=clamp(u.y,r[i],W-r[i]);
            speed[i]=u-p[i];p[i]=u;moved=max(moved,(p[i]-ref[i]).sq());
        }
    }
    return false;
 }
};
extern "C" int pack_disks(int n,double L,double W,const double*r,P*p,int seed,int steps,double seconds,int mode){
 if(n<=0||seconds<=0)return 0;
 Search a{n,L,W,r,p,{},mt19937(seed),Clock::now()+chrono::milliseconds(int(seconds*1000))};
 a.order.resize(n);iota(a.order.begin(),a.order.end(),0);
 vector<double> key(n);
 for(int i=0;i<n;i++){
    if(r[i]*2>min(L,W))return 0;
    key[i]=r[i]*(1.+(mode==1?.32:mode==2?.9:0.)*generate_canonical<double,32>(a.rng));
 }
 stable_sort(a.order.begin(),a.order.end(),[&](int i,int j){return key[i]>key[j];});
 if(mode==3)shuffle(a.order.begin(),a.order.end(),a.rng);
 if(mode!=4 && !a.place(seed%3==0?0.0:(seed%3==1?.042:.19)))return 0;
 return a.relax(steps);
}
