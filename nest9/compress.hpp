#include <chrono>
struct Point{
 double x,y;
 Point operator+(Point a)const{return {x+a.x,y+a.y};}
 Point operator-(Point a)const{return {x-a.x,y-a.y};}
 Point operator*(double k)const{return {x*k,y*k};}
 double norm()const{return x*x+y*y;}
};
struct Pair{int i,j; const float *right,*left;};
struct Particle{Profile *s;Point x;};
// Compute nearest exit on the piecewise linear envelope, including top and bottom caps.
static inline void exitVector(const float* v,int size,double y,double x,double step,double& best,Point& push){
 int k=int(y);
 auto test=[&](int j){
    double dx=v[j]-x,dy=(j-y)*step,b=v[j+1]-v[j];
    double t=clamp(-(dx*b+dy*step)/(b*b+step*step),0.,1.);
    Point p={dx+t*b,dy+t*step};
    if(p.norm()<best){best=p.norm();push=p;}
 };
 test(k);
 for(int j=k-1;j>=0 && (y-j-1)*(y-j-1)*step*step<best;j--)test(j);
 for(int j=k+1;j<size && (j-y)*(j-y)*step*step<best;j++)test(j);
}
static bool squeeze(const vector<Particle>& a,int n,int pool,vector<vector<float>>&memo,double step,double L,double W,int steps,double*out,chrono::steady_clock::time_point deadline){
 vector<Point> x(n),vel(n),force(n),ref(n);
 vector<int> ids(n);iota(ids.begin(),ids.end(),0);
 double extent=L;
 for(int i=0;i<n;i++)extent=max(extent,a[i].x.x+a[i].s->w);
 for(int i=0;i<n;i++){
    x[i]=a[i].x;
    x[i].x*=max(0.,L-a[i].s->w)/max(1e-6,extent-a[i].s->w);
 }
 vector<Pair> pairs;
 const double skin=6.;
 double moved=1e12,record=1e100;
 int last=0;
 for(int it=0;it<steps;it++){
    if(!(it%16)&&chrono::steady_clock::now()>deadline)return false;
    if(moved>skin*skin*.24){
        sort(ids.begin(),ids.end(),[&](int i,int j){return x[i].x<x[j].x;});
        pairs.clear();
        for(int k=0;k<n;k++){
            int i=ids[k];auto &p=*a[i].s;
            for(int h=k+1;h<n;h++){
                int j=ids[h];auto &q=*a[j].s;
                if(x[j].x>x[i].x+p.w+skin+1.1)break;
                if(x[j].y>x[i].y+p.rows*step+skin||x[i].y>x[j].y+q.rows*step+skin)continue;
                pairs.push_back({i,j,memo[p.id*pool+q.id].data(),memo[q.id*pool+p.id].data()});
            }
        }
        ref=x;
    }
    fill(force.begin(),force.end(),Point{});
    double worst=0,loss=0;
    for(auto &e:pairs){
        int i=e.i,j=e.j;auto &p=*a[i].s;auto &q=*a[j].s;
        Point delta=x[j]-x[i];int size=p.rows+q.rows;
        double u=delta.y/step+q.rows;
        if(u<=0||u>=size)continue;
        int k=int(u);double t=u-k;
        double right=e.right[k]*(1-t)+e.right[k+1]*t;
        if(delta.x>=right)continue;
        double left=e.left[size-k]* (1-t)+e.left[size-k-1]*t;
        if(-delta.x>=left)continue;
        double y=(u<size*.5?-u:size-u)*step;
        double best=y*y; Point v={0,y};
        if(right-delta.x<=left+delta.x)
            exitVector(e.right,size,u,delta.x,step,best,v);
        else{
            exitVector(e.left,size,size-u,-delta.x,step,best,v);
            if(v.x!=0)v=v*(-1);
        }
        force[i]=force[i]-v;force[j]=force[j]+v;
        worst=max(worst,best);loss+=best;
    }
    if(worst<1e-6){
        for(int i=0;i<n;i++){
            auto &p=*a[i].s;
            out[4*i]=p.type;out[4*i+1]=p.theta;
            out[4*i+2]=x[i].x+p.dx;out[4*i+3]=x[i].y+p.dy;
        }
        return true;
    }
    if(loss<record*.996){record=loss;last=it;}
    if(it-last>110)return false;
    moved=0;double beta=min(.978,it/(it+3.));
    for(int i=0;i<n;i++){
        auto &p=*a[i].s;
        Point v=x[i]+vel[i]*beta+force[i]*.26;
        v.x=clamp(v.x,0.,L-p.w);v.y=clamp(v.y,0.,max(0.,W-p.rows*step));
        vel[i]=v-x[i];x[i]=v;moved=max(moved,(v-ref[i]).norm());
    }
 }
 return false;
}
