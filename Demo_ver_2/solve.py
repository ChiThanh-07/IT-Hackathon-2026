"""Dùng: python3 solve.py input.json output.json [giây=120] [seed=1]
Biên dịch trước: g++ -O2 -march=native -o nest nest.cpp
Chạy tiếp (resume): nếu <output>.txt đã có thì solver đọc lại và cố thêm bộ."""
import sys,os,subprocess,conv,verify
inp,out=sys.argv[1],sys.argv[2];sec=sys.argv[3] if len(sys.argv)>3 else "120";seed=sys.argv[4] if len(sys.argv)>4 else "1"
conv.to_txt(inp,out+".in.txt");sol=out+".txt";args=["./nest",out+".in.txt",sol,sec,seed]
if os.path.exists(sol):os.replace(sol,sol+".prev");args.append(sol+".prev")
subprocess.run(args);conv.to_json(inp,sol,out);print(verify.check(inp,out))
