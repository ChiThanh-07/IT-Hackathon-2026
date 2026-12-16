#include <vector>
#include <cmath>
#include <algorithm>
#include <numeric>
using namespace std;
struct Profile {
 int type,rows;
 double theta,dx,dy,w,h,area;
 vector<double> lo,hi;
};
extern "C" int pack(int N, double L,double W,int U,int H,
 const int* qty,const int* nv,const double* pts,const double* rad,
 const double* ang,int modes,double weight,int order,double* out){
 double step=W/H,gap=1.002;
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
   if(n>H)continue;
   Profile p{i,n,t,-x0,gap*.5-y0,x1-x0,y1-y0,0,vector<double>(n,1e12),vector<double>(n,-1e12)};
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
     double l=min(Y,Y+B)-gap*.5,h=max(Y,Y+B)+gap*.5;
     for(int k=max(0,int(floor(l/step)));k<=min(n-1,int(h/step));k++){
      double u=B?clamp((k*step-gap*.5-Y)/B,0.,1.):0.;
      double v=B?clamp(((k+1)*step+gap*.5-Y)/B,0.,1.):1.;
      p.lo[k]=min(p.lo[k],X+min(A*u,A*v)-gap*.5);
      p.hi[k]=max(p.hi[k],X+max(A*u,A*v)+gap*.5);
     }
    }
    p.area=abs(area)*.5;
   }
   all[i].push_back(move(p));
  }
  if(all[i].empty())return 0;
  pts+=2*nv[i];
 }
 stable_sort(seq.begin(),seq.end(),[&](int a,int b){
  auto key=[&](int i){auto &p=all[i][0];return order?max(p.w,p.h):p.area;};
  return key(a)>key(b);
 });
 vector<double> front(H,-gap*.5),sum(H+1);
 for(int z=0;z<U;z++) for(int i:seq){
  double best=1e30,X=0;int K=0; Profile* win=nullptr;
  partial_sum(front.begin(),front.end(),sum.begin()+1);
  for(auto &p:all[i]){
   int n=p.rows;
   double mass=accumulate(p.hi.begin(),p.hi.end(),0.);
   for(int k=0;k<=H-n;k++){
    double x=0;
    for(int j=0;j<n;j++) x=max(x,front[k+j]-p.lo[j]);
    if(x+p.w>L)continue;
    double loss=(x*n+mass-sum[k+n]+sum[k]-p.area/step)/n;
    double score=x+p.w*.5+weight*loss+.0001*k;
    if(score<best)best=score,K=k,X=x,win=&p;
   }
  }
  if(!win)return z;
  for(int j=0;j<win->rows;j++)front[K+j]=max(front[K+j],X+win->hi[j]);
  *out++=i;*out++=win->theta;*out++=X+win->dx;*out++=K*step+win->dy;
 }
 return U;
}
