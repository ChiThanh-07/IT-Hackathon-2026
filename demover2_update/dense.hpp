/* Conservative raster construction. Grid x is across the fabric; grid y is
   along its length. Geometry is checked again after constructing a layout. */
struct DenseMask {
  D angle, offsetX, offsetY;
  int w,h;
  vector<int> low,high;
  vector<vector<pair<int,int>>> spans;
};
struct DenseGrid {
  int w,h,stride;
  vector<uint64_t> bits;
  vector<int> skyline;
  DenseGrid(int width,int height):w(width),h(height),stride((width+63)/64),
    bits((size_t)height*stride),skyline(width){}
  static uint64_t run(int start,int end){
    return (~uint64_t(0)<<start)&(~uint64_t(0)>>(63-end));
  }
  bool spansAt(const DenseMask& m,int x,int y,bool paint){
    for(int j=0;j<m.h;j++)for(auto [l,r]:m.spans[j]){
      l+=x;r+=x;
      int a=l/64,b=r/64;
      auto ptr=bits.data()+(size_t)(y+j)*stride;
      for(int i=a;i<=b;i++){
        uint64_t mask=run(i==a?l%64:0,i==b?r%64:63);
        if(paint)ptr[i]|=mask;
        else if(ptr[i]&mask)return true;
      }
    }
    return false;
  }
};
static vector<vector<DenseMask>> makeDenseMasks(D pitch){
  vector<vector<DenseMask>> out(NT);
  D radius=pitch*sqrt(0.5)+GG/2;
  for(int t=0;t<NT;t++)for(const auto& candidate:occAngles[t]){
    const auto& c=candidate.origin;
    D ox=c.x0-radius,oy=c.y0-radius;
    DenseMask m;
    m.angle=c.a;m.offsetX=ox;m.offsetY=oy;
    m.h=(int)ceil((c.x1+radius-ox)/pitch);
    m.w=(int)ceil((c.y1+radius-oy)/pitch);
    m.low.assign(m.w,m.h);m.high.assign(m.w,-1);m.spans.resize(m.h);
    for(int y=0;y<m.h;y++){
      int first=-1;
      for(int x=0;x<=m.w;x++){
        D dx=ox+(y+.5)*pitch,dy=oy+(x+.5)*pitch;
        bool covered=x<m.w&&inside(dx,dy,c.w);
        if(x<m.w&&!covered)
          for(size_t i=0;i<c.w.size();i++){
            P a=c.w[i],b=c.w[(i+1)%c.w.size()];
            if(ptseg2(dx,dy,a.x,a.y,b.x,b.y)<=radius*radius){covered=true;break;}
          }
        if(covered){
          if(first<0)first=x;
          m.low[x]=min(m.low[x],y);
          m.high[x]=y;
        }else if(first>=0){m.spans[y].push_back({first,x-1});first=-1;}
      }
    }
    out[t].push_back(move(m));
  }
  return out;
}
static bool denseConstruct(int target,D pitch,const vector<vector<DenseMask>>& masks){
  FW=1.38*LT;
  DenseGrid grid((int)floor(FH/pitch),(int)floor(FW/pitch));
  pcs.clear();
  vector<int> remaining(NT);
  for(int t=0;t<NT;t++)remaining[t]=target*T[t].qty;
  D level=0.2+urand()*0.9;
  D rough=urand()*0.18;
  D areaNoise=0.1+urand()*0.65;
  vector<pair<D,int>> order;
  for(int t=0;t<NT;t++)for(int q=0;q<remaining[t];q++)
    order.push_back({T[t].area*(1+areaNoise*urand()),t});
  sort(order.rbegin(),order.rend());
  bool mirror=urand()<0.5;
  int extent=0;
  for(auto [priority,t]:order){
    if(now()>=DEADLINE)return false;
    const DenseMask* chosen=nullptr;
    int bx=0,by=0;
    D score=1e100;
    bool small=T[t].area<11000;
    for(const auto& m:masks[t]){
      if(m.w>grid.w||m.h>grid.h)continue;
      for(int x=0;x<=grid.w-m.w;x++){
        int y=0;
        for(int j=0;j<m.w;j++)if(m.high[j]>=0)y=max(y,grid.skyline[x+j]-m.low[j]);
        if(y+m.h>grid.h)continue;
        if(small&&y>0){
          int limit=min(y,extent);
          for(int trial=0;trial<limit;trial+=2){
            if(trial+m.h>grid.h)break;
            if(!grid.spansAt(m,x,trial,false)){y=trial;break;}
          }
        }
        D voidCells=0;
        for(int j=0;j<m.w;j++)if(m.high[j]>=0)
          voidCells+=max(0,y+m.low[j]-grid.skyline[x+j]);
        D wallBias=mirror?grid.w-m.w-x:x;
        D value=y+level*m.h+rough*voidCells/m.w+0.018*wallBias+0.02*urand();
        if(value<score){score=value;chosen=&m;bx=x;by=y;}
      }
    }
    if(!chosen)return false;
    const auto& m=*chosen;
    grid.spansAt(m,bx,by,true);
    for(int j=0;j<m.w;j++)if(m.high[j]>=0)
      grid.skyline[bx+j]=max(grid.skyline[bx+j],by+m.high[j]+1);
    extent=max(extent,by+m.h);
    Pc c;build(c,t,by*pitch-m.offsetX,bx*pitch-m.offsetY,m.angle);
    c.s=(target*T[t].qty-remaining[t])/T[t].qty+1;
    remaining[t]--;
    if(!freeAt(c))return false;
    pcs.push_back(move(c));
  }
  return true;
}
