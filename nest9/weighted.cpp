#include <vector>
#include <cmath>
#include <algorithm>
#include <numeric>
using namespace std;
struct Profile {
 int type,rows;
 double theta,dx,dy,w,h,area;
 vector<float> lo,hi;
 double mass=0;
 vector<float> cache;
 int id=0;
};
#include "compress.hpp"
extern "C" int dense(int N, double L,double W,int U,int H,
 const int* qty,const int* nv,const double* pts,const double* rad,
 const double* ang,int modes,double weight,int order,double* out,double seconds,int steps,double bias,double power){
 auto deadline=chrono::steady_clock::now()+chrono::milliseconds(int(1000*seconds));
 double step=W/H,gap=1.008;
 vector<vector<Profile>> all(N);
 vector<int> seq;
 for(int i=0;i<N;i++){
  for(int q=0;q<qty[i];q++)seq.push_back(i);
  for(int a=0;a<(rad[i]?1:modes);a++){
   double t=ang[i*8+a],c=cos(t),s=sin(t),r=rad[i];
   double x0=-r,y0=-r,x1=r,y1=r,area=0;
   vector<double>x,y;
   for(int j=0;j<nv[i];j++){
    double X=pts[2*j]*c-pts[2*j+1]*s,Y=pts[2*j]*s+pts[2*j+1]*c;
    x.push_back(X); y.push_back(Y);
    if(!j)x0=x1=X,y0=y1=Y;
    x0=min(x0,X);x1=max(x1,X);y0=min(y0,Y);y1=max(y1,Y);
   }
   int n=ceil((y1-y0+gap)/step);
   if(n>H||x1-x0>L)continue;
   Profile p{i,n,t,-x0,gap*.5-y0,x1-x0,y1-y0,0,vector<float>(n,1e12),vector<float>(n,-1e12)};
   if(r){
    p.area=3.141592653589793*r*r;
    for(int k=0;k<n;k++){
     double d=max(0.,abs((k+.5)*step-p.dy)-step*.5);
     double u=sqrt(max(0.,pow(r+gap*.5,2)-d*d));
     p.lo[k]=r-u;p.hi[k]=r+u;
    }
   }else{
    for(int j=0;j<nv[i];j++){
     int b=(j+1)%nv[i];area+=x[j]*y[b]-x[b]*y[j];
     double X=x[j]-x0,Y=y[j]+p.dy,A=x[b]-x[j],B=y[b]-y[j];
     double radius=gap*.5;
     for(int k=max(0,int((Y-radius)/step));k<=min(n-1,int((Y+radius)/step));k++){
       double d=max(0.,abs((k+.5)*step-Y)-step*.5);
       double u=sqrt(max(0.,radius*radius-d*d));
       p.lo[k]=min(double(p.lo[k]),X-u);
       p.hi[k]=max(double(p.hi[k]),X+u);
     }
     double scale=radius/max(1e-14,hypot(A,B));
     for(int sign:{-1,1}){
     double Y0=Y+sign*A*scale,X0=X-sign*B*scale;
     double l=min(Y0,Y0+B),h=max(Y0,Y0+B);
     for(int k=max(0,int(floor(l/step)));k<=min(n-1,int(h/step));k++){
      double u=B?clamp((k*step-Y0)/B,0.,1.):0.;
      double v=B?clamp(((k+1)*step-Y0)/B,0.,1.):1.;
      p.lo[k]=min(double(p.lo[k]),X0+min(A*u,A*v));
      p.hi[k]=max(double(p.hi[k]),X0+max(A*u,A*v));
     }
    }
    }
    p.area=abs(area)*.5;
   }
   p.mass=accumulate(p.hi.begin(),p.hi.end(),0.);
   p.cache.assign(H-n+1,0);
   all[i].push_back(move(p));
  }
  if(all[i].empty())return 0;
  pts+=2*nv[i];
 }
 vector<float> skyline(H,-gap*.5);
 vector<double> sums(H+1);
 int pool=0;
 for(auto &a:all)for(auto &p:a)p.id=pool++;
 vector<vector<float>> memo(pool*pool);
 vector<int> used(N);
 int per=seq.size(),complete=0;
 vector<Particle> particles(U*per);
 int baseline=-1;
 int window=max(1,order%10);
 bool bytype=order>=10;
 if(bytype){
    seq.clear();
    vector<int> perm(N);iota(perm.begin(),perm.end(),0);
    stable_sort(perm.begin(),perm.end(),[&](int a,int b){return all[a][0].area>all[b][0].area;});
    for(int i:perm)for(int j=0;j<qty[i]*window;j++)seq.push_back(i);
 }
 for(int num=0;num<U*per;num++){
  double score=1e30,X=0;
  int K=0;Profile*win=nullptr;
  for(int j=0;j<H;j++)sums[j+1]=sums[j]+skyline[j];
  int stage=num/(per*window);
  for(int i=0;i<N;i++){
   if(bytype?i!=seq[num%seq.size()]:used[i]>=qty[i]*(stage+1)*window)continue;
   for(auto &p:all[i]){
    int n=p.rows;
    double factor=weight/n*pow(75.*n*step/p.area,power), base=bias*p.w+(p.mass-p.area/step)*factor;
    double coef=1+factor*n;
    for(int k=0;k<=H-n;k++){
     double x=p.cache[k];
     double z=x*coef+base-(sums[k+n]-sums[k])*factor;
     if(z<score){score=z;X=x;K=k;win=&p;}
    }
   }
  }
  if(!win||X+win->w>L*1.18||chrono::steady_clock::now()>=deadline)break;
  if(X+win->w>L && baseline<0)baseline=complete;
  int idx=win->type;
  int sid=used[idx]++/qty[idx];
  int col=used[idx]-1-sid*qty[idx];
  for(int i=0;i<idx;i++)col+=qty[i];
  double* dst=out+4*(sid*per+col);
  if(sid>=U)break;
  particles[sid*per+col]={win,{X,K*step}};
  dst[0]=idx;dst[1]=win->theta;dst[2]=X+win->dx;dst[3]=K*step+win->dy;
  bool ok=true;
  for(int i=0;i<N;i++)if(used[i]<qty[i]*(complete+1))ok=false;
  if(ok)complete++;
  for(int j=0;j<win->rows;j++)skyline[K+j]=max(skyline[K+j],float(X+win->hi[j]));
  // Right hand boundary of the forbidden x interval for each vertical shift.
  for(auto &a:all)for(auto &p:a){
    auto &v=memo[win->id*pool+p.id];
    int n=p.rows,m=win->rows;
    if(v.empty()){
     v.resize(m+n-1,-1e10f);
     for(int j=0;j<n;j++){
      float lo=p.lo[j];
      float* t=v.data()+n-1-j;
      for(int b=0;b<m;b++)t[b]=max(t[b],win->hi[b]-lo);
     }
    }
    int finish=min(H-n,K+m-1);
    for(int k=max(0,K-n+1);k<=finish;k++)p.cache[k]=max(p.cache[k],float(X)+v[k-K+n-1]);
  }
 }
 if(baseline<0)baseline=complete;
 if(!steps||baseline>=complete)return baseline;
 for(auto& v:memo)if(!v.empty()){
    vector<float> u(v.size()+2);
    u.front()=v.front();u.back()=v.back();
    for(int j=0;j<int(v.size());j++)u[j+1]=max(v[j],max(v[max(0,j-1)],v[min(j+1,int(v.size()-1))]));
    v.swap(u);
 }
 int lo=baseline,hi=min(complete+1,baseline+max(6,baseline/8+2));
 while(hi>lo+1&&chrono::steady_clock::now()<deadline){
    int k=(lo+hi)/2;
    if(squeeze(particles,k*per,pool,memo,step,L,W,steps,out,deadline))lo=k;
    else hi=k;
 }
 return lo;
}
