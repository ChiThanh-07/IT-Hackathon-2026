// Horizontal and 2D alternating coordinate compaction, preserving all chosen angles.
// On each pair of intersecting orthogonal projections the edge separation is affine;
// its maximum occurs at one of the two interval endpoints.
struct PolyView {
    const double *v;
    int n;
    double x0,x1,y0,y1;
};
struct WorkPoly {
    double *v;
    int n;
    double x0,x1,y0,y1;
};
template<class P>
static double needed_x(const P &a,const P &b) {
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
template<class P>
static double needed_y(const P &a,const P &b) {
    double d=-1e100;
    for(int i=0;i<a.n;i++){
        auto p=a.v+2*i,q=a.v+2*((i+1)%a.n);
        if(p[0]>q[0])swap(p,q);
        if(q[0]<=b.x0||p[0]>=b.x1||p[0]==q[0])continue;
        double slopeA=(q[1]-p[1])/(q[0]-p[0]);
        for(int j=0;j<b.n;j++){
            auto u=b.v+2*j,v=b.v+2*((j+1)%b.n);
            if(u[0]>v[0])swap(u,v);
            double lo=max(p[0],u[0]),hi=min(q[0],v[0]);
            if(hi<=lo)continue;
            double slopeB=(v[1]-u[1])/(v[0]-u[0]);
            double x=slopeA>slopeB?hi:lo;
            d=max(d,p[1]-u[1]+slopeA*(x-p[0])-slopeB*(x-u[0]));
        }
    }
    return d;
}
static double needed(const PolyView &a,const PolyView &b) {
    return needed_x(a,b);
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
extern "C" void tighten_2d(int n,double W,const int *nv,const double *pts,double *dx_out,double *dy_out){
    if(n<=0)return;
    int total=0;
    for(int i=0;i<n;++i)total+=nv[i];
    vector<double> buf(pts,pts+2*total);
    vector<WorkPoly> p;
    p.reserve(n);
    double *cur=buf.data();
    for(int i=0;i<n;++i){
        WorkPoly b{cur,nv[i],cur[0],cur[0],cur[1],cur[1]};
        for(int j=1;j<b.n;j++){
            b.x0=min(b.x0,cur[2*j]); b.x1=max(b.x1,cur[2*j]);
            b.y0=min(b.y0,cur[2*j+1]); b.y1=max(b.y1,cur[2*j+1]);
        }
        p.push_back(b); cur+=2*nv[i];
        dx_out[i]=0; dy_out[i]=0;
    }
    constexpr double MARGIN=1e-4;
    vector<int> order(n);
    iota(order.begin(),order.end(),0);

    auto shift_x=[&](int i,double dx){
        auto &b=p[i];
        for(int k=0;k<b.n;++k)b.v[2*k]+=dx;
        b.x0+=dx; b.x1+=dx; dx_out[i]+=dx;
    };
    auto shift_y=[&](int i,double dy){
        auto &b=p[i];
        for(int k=0;k<b.n;++k)b.v[2*k+1]+=dy;
        b.y0+=dy; b.y1+=dy; dy_out[i]+=dy;
    };

    auto slide_x=[&](){
        stable_sort(order.begin(),order.end(),[&](int i,int j){return p[i].x0<p[j].x0;});
        for(int i:order){
            auto &b=p[i];
            double dx=min(0.,-b.x0);
            if(dx>=-1e-12)continue;
            for(int j=0;j<n;++j){
                if(i==j)continue;
                auto &a=p[j];
                if(a.y1<=b.y0||a.y0>=b.y1||a.x1<=b.x0+dx||a.x0>=b.x1)continue;
                double gap=needed_x(a,b);
                if(gap<=1e-8)dx=max(dx,gap+MARGIN);
                else if(needed_x(b,a)>1e-8){dx=0;break;}
                if(dx>=-1e-12){dx=0;break;}
            }
            dx=min(0.,dx);
            if(dx<-1e-12)shift_x(i,dx);
        }
    };

    auto slide_y_down=[&](){
        stable_sort(order.begin(),order.end(),[&](int i,int j){return p[i].y0<p[j].y0;});
        for(int i:order){
            auto &b=p[i];
            double dy=min(0.,-b.y0);
            if(dy>=-1e-12)continue;
            for(int j=0;j<n;++j){
                if(i==j)continue;
                auto &a=p[j];
                if(a.x1<=b.x0||a.x0>=b.x1||a.y1<=b.y0+dy||a.y0>=b.y1)continue;
                double gap=needed_y(a,b);
                if(gap<=1e-8)dy=max(dy,gap+MARGIN);
                else if(needed_y(b,a)>1e-8){dy=0;break;}
                if(dy>=-1e-12){dy=0;break;}
            }
            dy=min(0.,max(dy,-b.y0));
            if(dy<-1e-12)shift_y(i,dy);
        }
    };

    auto slide_y_up=[&](){
        stable_sort(order.begin(),order.end(),[&](int i,int j){return p[i].y1>p[j].y1;});
        for(int i:order){
            auto &b=p[i];
            double dy=max(0.,W-b.y1);
            if(dy<=1e-12)continue;
            for(int j=0;j<n;++j){
                if(i==j)continue;
                auto &a=p[j];
                if(a.x1<=b.x0||a.x0>=b.x1||a.y0>=b.y1+dy||a.y1<=b.y0)continue;
                double gap=needed_y(b,a);
                if(gap<=1e-8)dy=min(dy,-gap-MARGIN);
                else if(needed_y(a,b)>1e-8){dy=0;break;}
                if(dy<=1e-12){dy=0;break;}
            }
            dy=max(0.,min(dy,W-b.y1));
            if(dy>1e-12)shift_y(i,dy);
        }
    };

    // 4 alternating passes: -x, (-y, -x), (+y, -x), (-y, -x)
    slide_x();
    slide_y_down(); slide_x();
    slide_y_up();   slide_x();
    slide_y_down(); slide_x();

    double min_x=p[0].x0;
    for(int i=1;i<n;++i)min_x=min(min_x,p[i].x0);
    if(min_x!=0.)for(int i=0;i<n;++i)dx_out[i]-=min_x;
}
