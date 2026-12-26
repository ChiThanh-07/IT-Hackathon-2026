// Adapted from ITHackPackingSolver 34acd8a, wallpaper_lib.discover_bs_slates.
// Evaluate legal pairs by sliding bands at the WP26 vertical offsets.
// No bridge polygon is exported: keep the exact member offsets and vertex order.
struct Pair {int other=-1,sa=0,sb=0,ya=0,yb=0; double dx=0; Shape shape{};};
static vector<Pair> slates(const vector<Shape>& S,const vector<int>& dir,const int* sid,
                          int H,int mode,const vector<int>& seq) {
    int n=seq.size();
    vector<Pair> pairs(n);
    vector<int> ids=seq;
    stable_sort(ids.begin(),ids.end(),[&](int i,int j){return S[2*i].area>S[2*j].area;});
    int selected=0,m=min(n,16);
    auto legal=[&](int i,int a){return mode==2||a==(mode?dir[sid[i]]:0);};
    for(int t=0;t<m && selected<6;t++){
        int i=ids[t];
        if(pairs[i].other!=-1)continue;
        double gain=1.025;
        Pair pick;
        for(int u=t+1;u<m;u++){
            int j=ids[u];
            if(pairs[j].other!=-1)continue;
            for(int a=0;a<=1;a++)for(int b=0;b<=1;b++){
                if(!legal(i,a)||!legal(j,b))continue;
                const Shape &A=S[2*i+a],&B=S[2*j+b];
                int h=A.l.size(),g=B.l.size();
                for(int f=-3;f<=3;f++){
                    int y=round(f*.15*h),ya=max(0,-y),yb=max(0,y);
                    int height=max(ya+h,yb+g);
                    if(height>H || yb>=ya+h || ya>=yb+g)continue;
                    double dx=0;
                    for(int k=max(ya,yb);k<min(ya+h,yb+g);k++)
                        dx=max(dx,A.r[k-ya]-B.l[k-yb]);
                    double w=max(A.w,dx+B.w);
                    double ratio=(h*A.w+g*B.w)/(height*w);
                    if(ratio<=gain)continue;
                    gain=ratio;
                    pick={j,a,b,ya,yb,dx,{0,0,w,0,A.area+B.area,
                           vector<double>(height,1e100),vector<double>(height,-1e100),0}};
                    for(int k=0;k<height;k++){
                        auto &P=pick.shape;
                        if(k>=ya&&k<ya+h){P.l[k]=A.l[k-ya];P.r[k]=A.r[k-ya];}
                        if(k>=yb&&k<yb+g){P.l[k]=min(P.l[k],dx+B.l[k-yb]);P.r[k]=max(P.r[k],dx+B.r[k-yb]);}
                        if(P.r[k]-P.l[k]>P.r[P.pivot]-P.l[P.pivot])P.pivot=k;
                    }
                }
            }
        }
        if(pick.other!=-1){
            pairs[pick.other].other=-2;
            pairs[i]=move(pick);
            selected++;
        }
    }
    return pairs;
}
