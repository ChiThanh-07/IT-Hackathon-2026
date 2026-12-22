import sys
sys.path.insert(0,'stability/r1');from policy import frame_layout
sys.path.insert(0,'../../../../checker');from checker import check
for a,b,t in [(865,730,55),(950,655,95)]:
 d={'L':6000,'W':1500,'pieces':[dict(id='a',quantity=1,vertices=[[0,0],[a,0],[a,b],[a-t,b],[a-t,t],[t,t],[t,b],[0,b]]),dict(id='b',quantity=10,vertices=[[0,0],[214,0],[115,1.001]])]}
 r=frame_layout(d);z=check(d,r);print(z['n'],z['errors'][:1]);assert z['valid']
