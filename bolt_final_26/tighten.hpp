// Horizontal compaction for fixed y, preserving all chosen angles.
// On each pair of intersecting y-projections the x-separation of two edges
// is affine in y. Its maximum occurs at one of the two interval endpoints.
struct PolyView {
    const double *v;
    int n;
    double x0,x1,y0,y1;
};
static double needed(const PolyView &a,const PolyView &b) {
    double d=-1e100;
    for(int i=0;i<a.n;i++){
        auto p=a.v+2*i,q=a.v+2*((i+1)%a.n);
        if(p[1]>q[1])swap(p,q);
        if(q[1]<=b.y0||p[1]>=b.y1||p[1]==q[1])continue;
        double slopeA=(q[0]-p[0])/(q[1]-p[1]);
        for(int j=0;j<b.n;j++){
            auto u=b.v+2*j,v=b.v+2*((j+1)%b.n);
            if(u[1]>v[1])swap(u,v);
            double lo=max(p[1],u[1]),hi=min(q[1],v[1]);
            if(hi<=lo)continue;
            double slopeB=(v[0]-u[0])/(v[1]-u[1]);
            double y=slopeA>slopeB?hi:lo;
            d=max(d,p[0]-u[0]+slopeA*(y-p[1])-slopeB*(y-u[1]));
        }
    }
    return d;
}
extern "C" void tighten(int n,const int *nv,const double *pts,double *moves){
    vector<PolyView> p;
    for(int i=0;i<n;++i){
        PolyView b{pts,nv[i],pts[0],pts[0],pts[1],pts[1]};
        for(int j=1;j<b.n;j++){
            b.x0=min(b.x0,pts[2*j]); b.x1=max(b.x1,pts[2*j]);
            b.y0=min(b.y0,pts[2*j+1]); b.y1=max(b.y1,pts[2*j+1]);
        }
        p.push_back(b);pts+=2*nv[i];moves[i]=0;
    }
    vector<int> order(n);
    iota(order.begin(),order.end(),0);
    stable_sort(order.begin(),order.end(),[&](int i,int j){return p[i].x0<p[j].x0;});
    for(int i:order){
        auto &b=p[i];
        double x=-b.x0;
        for(int j:order){
            auto &a=p[j];
            if(a.x0>=b.x1)break;
            if(i==j||a.y1<=b.y0||a.y0>=b.y1||a.x1+moves[j]<=b.x0+x)continue;
            if(a.x0+moves[j]>=b.x1)continue;
            double gap=needed(a,b)+moves[j];
            if(gap<=1e-8)x=max(x,gap);
            else if(needed(b,a)-moves[j]>1e-8){x=0;break;}
        }
        moves[i]=min(0.,x);
    }
}
