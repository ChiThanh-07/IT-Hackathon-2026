struct OccAngle {
  D angle;
  Pc origin;
};
static vector<vector<OccAngle>> occAngles;

static void initOccAngles(){
  occAngles.resize(NT);
  D width=FW;
  FW=LT;
  for(int t=0;t<NT;t++){
    vector<D> angles{0};
    if(!T[t].circle){
      angles={0,PI/2,PI,3*PI/2};
      vector<pair<D,D>> edges;
      const auto& v=T[t].v;
      for(size_t j=0;j<v.size();j++){
        D dx=v[(j+1)%v.size()].x-v[j].x,dy=v[(j+1)%v.size()].y-v[j].y;
        edges.push_back({dx*dx+dy*dy,atan2(dy,dx)});
      }
      sort(edges.rbegin(),edges.rend());
      for(size_t j=0;j<min<size_t>(4,edges.size());j++)for(int k=0;k<4;k++){
        D a=fmod(-edges[j].second+k*PI/2+2*PI,2*PI);
        if(none_of(angles.begin(),angles.end(),[&](D b){return abs(remainder(a-b,2*PI))<0.004;}))
          angles.push_back(a);
      }
    }
    for(D a:angles){
      Pc c;
      build(c,t,0,0,a);
      D x=c.x,y=c.y;
      for(auto& p:c.w){p.x-=x;p.y-=y;}
      c.x0-=x;c.x1-=x;c.y0-=y;c.y1-=y;c.x=c.y=0;
      occAngles[t].push_back({a,move(c)});
    }
  }
  FW=width;
}

static void translateOcc(Pc& c,D x,D y){
  for(auto& p:c.w){p.x+=x;p.y+=y;}
  c.x+=x;c.y+=y;c.x0+=x;c.x1+=x;c.y0+=y;c.y1+=y;
}

static void gravityOcc(Pc& c){
  Pc trial;
  for(int pass=0;pass<3;pass++){
    bool moved=false;
    for(int axis=0;axis<2;axis++){
      for(D step=40;step>=0.4;){
        D left=axis?0:min(step,max(0.0,c.x0));
        D up=axis?min(step,max(0.0,FH-c.y1)):0;
        if(left+up<=1e-8)break;
        trial=c;
        translateOcc(trial,-left,up);
        if(freeAt(trial)){swap(trial,c);moved=true;}
        else step*=0.5;
        if(now()>=DEADLINE)return;
      }
    }
    if(!moved)break;
  }
}

static D contactOcc(const Pc& c){
  const D margin=GG+2.5;
  vector<const Pc*> neighbours;
  for(const Pc& o:pcs)
    if(o.x1+margin>=c.x0&&c.x1+margin>=o.x0&&o.y1+margin>=c.y0&&c.y1+margin>=o.y0)
      neighbours.push_back(&o);
  int touching=0,total=0;
  for(size_t j=0;j<c.w.size();j++){
    const P& a=c.w[j];const P& b=c.w[(j+1)%c.w.size()];
    int samples=max(1,(int)ceil(hypot(b.x-a.x,b.y-a.y)/25));
    for(int s=0;s<samples;s++){
      D f=(D)s/samples,x=a.x+f*(b.x-a.x),y=a.y+f*(b.y-a.y);
      total++;
      bool hit=x<=2.5||y<=2.5||FH-y<=2.5;
      for(const Pc* o:neighbours){
        if(hit)break;
        if(x<o->x0-margin||x>o->x1+margin||y<o->y0-margin||y>o->y1+margin)continue;
        for(size_t k=0;k<o->w.size();k++){
          const P& p=o->w[k];const P& q=o->w[(k+1)%o->w.size()];
          if(ptseg2(x,y,p.x,p.y,q.x,q.y)<=margin*margin){hit=true;break;}
        }
      }
      touching+=hit;
    }
  }
  return (D)touching/total;
}

static bool buildOcc(int count,int K){
  pcs.clear();FW=1.7*LT;
  vector<int> remaining(NT);
  int pending=0,extensions=0;
  for(int t=0;t<NT;t++){remaining[t]=count*T[t].qty;pending+=remaining[t];}
  D front=0;
  while(pending&&now()<DEADLINE){
    D best=1e100;
    Pc winner;
    for(int t=0;t<NT;t++)if(remaining[t]){
      const auto& choices=occAngles[t];
      for(int k=0;k<K&&now()<DEADLINE;k++){
        int limit=!T[t].circle&&urand()<0.7?4:(int)choices.size();
        Pc c=choices[static_cast<int>(rng()%limit)].origin;
        if(c.y1-c.y0>FH||c.x1-c.x0>FW)continue;
        D lo=max(0.0,front-900),hi=min(FW,front+700);
        D x=urand()<0.75?lo+urand()*(hi-lo):urand()*FW;
        D y=urand()*FH;
        translateOcc(c,clamp(x,-c.x0,FW-c.x1),clamp(y,-c.y0,FH-c.y1));
        if(!freeAt(c))continue;
        gravityOcc(c);
        D score=c.x0+0.3*(FH-c.y1)+0.5*max(0.0,c.x1-front)
          -300*contactOcc(c)-0.5*T[t].sz;
        if(score<best){best=score;winner=move(c);}
      }
    }
    if(best==1e100){
      if(++extensions>40)return false;
      FW+=300;
      continue;
    }
    int t=winner.t;
    winner.s=(count*T[t].qty-remaining[t])/T[t].qty+1;
    remaining[t]--;pending--;
    front=max(front,winner.x1);
    pcs.push_back(move(winner));
  }
  return pending==0;
}

