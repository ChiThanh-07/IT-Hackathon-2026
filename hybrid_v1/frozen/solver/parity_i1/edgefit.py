"""Rigid edge-aligned grids. Never scale, snap vertices or change judge tolerance."""
import math
def grid(data):
 if len(data['pieces'])!=1:return
 p=data['pieces'][0]
 pts=p.get('vertices',[])
 if len(pts)!=4:return
 q=p['quantity'];L=data['L'];W=data['W'];gap=1.02
 best=0;out=None
 for (x,y),(a,b) in zip(pts,pts[1:]+pts[:1]):
  theta=-math.atan2(b-y,a-x)
  c,s=math.cos(theta),math.sin(theta)
  xx,yy=zip(*[(u*c-v*s,u*s+v*c) for u,v in pts])
  dx=max(xx)-min(xx);dy=max(yy)-min(yy)
  nx=int((L+gap+1.95e-6)/(dx+gap));ny=int((W+gap+1.95e-6)/(dy+gap))
  n=nx*ny//q
  if n<=best or n*q>5000:continue
  ox=(L-nx*dx-(nx-1)*gap)*.5-min(xx);oy=(W-ny*dy-(ny-1)*gap)*.5-min(yy)
  out=dict(placements=[dict(set_id=i//q+1,piece_id=p['id'],vertices=[[u+ox+i%nx*(dx+gap),v+oy+i//nx*(dy+gap)] for u,v in zip(xx,yy)]) for i in range(n*q)])
  best=n
 return out

