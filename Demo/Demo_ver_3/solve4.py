"""Chay mo hinh OCC cai tien (nest4.cpp).
Dung: python3 solve4.py input.json output.json [giay=120] [so_tien_trinh=1] [K=100]
- Tu bien dich nest4.cpp neu chua co file nest4 (can g++).
- Moi tien trinh dung 1 seed khac nhau; chon ket qua nhieu bo nhat; kiem tra bang verify.py.
"""
import sys,os,subprocess,conv,verify
def main():
    inp,out=sys.argv[1],sys.argv[2]
    sec=sys.argv[3] if len(sys.argv)>3 else "120"
    procs=int(sys.argv[4]) if len(sys.argv)>4 else 1
    K=sys.argv[5] if len(sys.argv)>5 else "100"
    here=os.path.dirname(os.path.abspath(__file__));exe=os.path.join(here,"nest4")
    if not os.path.exists(exe):
        subprocess.check_call(["g++","-O2","-march=native","-o",exe,os.path.join(here,"nest4.cpp")])
    tmp=out+".in.txt";conv.to_txt(inp,tmp);ps=[]
    for s in range(procs):
        sol=f"{out}.{s}.txt"
        ps.append((sol,subprocess.Popen([exe,tmp,sol,sec,str(s+1),K],stderr=subprocess.DEVNULL)))
    best=None
    for sol,p in ps:
        p.wait()
        try:n=int(open(sol).readline().split()[0])
        except Exception:n=0
        if best is None or n>best[0]:best=(n,sol)
    conv.to_json(inp,best[1],out)
    print(verify.check(inp,out))
if __name__=="__main__":main()
