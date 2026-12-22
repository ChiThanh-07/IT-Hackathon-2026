from analyze import *
import itertools
def md(head,rs):
 return '\n'.join(['| '+' | '.join(map(str,r))+' |' for r in [head,['---']*len(head),*rs]])
def table1(data):
 return md(['Nhóm','ID','H → R','Δ bộ','Thắng/hòa/thua','Δ điểm % [95%]','Hụt ≥2 ở seed tệ nhất H → R','Hụt TB 10% tệ nhất H → R'],[
 [x['name'],x['n'],f"{x['H']} → {x['R']}",x['delta'],f"{x['wins']}/{x['ties']}/{x['losses']}",f"{x['pp']:+.3f} [{x['lo']:+.3f}, {x['hi']:+.3f}]",f"{x['H_below2']} → {x['R_below2']}",f"{x['H_tail']:.2f}% → {x['R_tail']:.2f}%"]for x in data])
def listcases(rs):
 return md(['ID','Tập','Mốc cũ','H 42/43/44','R 42/43/44','Δ mức sàn','Δ tổng'],[[r[k]for k in ['case_id','cohort','ref','H','R','delta_min','delta_total']]for r in rs])
def block(x):
 return [x['case_id'],x['seed'],x['H'],x['R'],x['delta'],x['H_main'],x['H_tile'],x['R_main'],x['R_tile'],str(x['H_cpu'])+' → '+str(x['R_cpu'])]
def subset(n,ps):return [summary(n,ps)] if ps else []
spec=[]
for name,test in [('Quick24',lambda p:p['quick']),('Không tính Quick24',lambda p:not p['quick']),('Bỏ nhóm U',lambda p:p['group']!='lt_chenh_kich_thuoc'),('CPU chính tăng',lambda p:p['R_cpu']>p['H_cpu']),('CPU chính giữ',lambda p:p['R_cpu']==p['H_cpu'])]:
 spec+=subset(name,[p for p in pairs if test(p)])
for code in ['HR','RH']:
 spec+=subset(code,[p for p in pairs if p['order']==code])
for k in [42,43,44]:
 spec+=subset(str(k),[p for p in pairs if p['seed']==k])
save('slices.csv',spec)
severe=sorted([p for p in pairs if p['delta']<=-2],key=lambda p:p['delta'])
regressions=sorted([r for r in cases if r['delta_min']<0],key=lambda r:r['delta_min'])
pos=sorted([r for r in cases if r['delta_min']>0],key=lambda r:-r['delta_min'])
report=['# R1 và HYBRID V1 · thử nghiệm ổn định','[Cách dựng R1](../README.md) · [Từng ID](cases.csv) · [Từng cặp](pairs.csv) · [Log chấm](rows.jsonl) · [Theo nhóm](summary.csv)','H là HYBRID gốc chạy lại. R là bản Rust và điều phối mới. Từng cặp chạy cùng máy và 3 CPU, 120 giây mỗi bên, đổi thứ tự. Chỉ dùng đầu vào phát triển đã chọn trước. Kết quả không đại diện phân phối BTC ẩn. Quick24 nằm trong LOSS260, không cộng lặp.']
report+=['## Kết quả',table1(ss[:2] if quick else ss[:5]),'ALL gộp hai tập có mục đích khác nhau. LOSS chỉ gồm ca thất bại lịch sử. matched có đối chứng trùng mã băm vượt H cũ, public_only chỉ thua Vinh theo bảng công khai. guard là các ca giữ phong độ với mốc H lịch sử. So thắng/hòa/thua theo cặp H và R đo mới. Mốc lịch sử chỉ dùng để đo độ hụt, không phải cận tối ưu.',
'Với mỗi ID lấy số bộ thấp nhất trong 3 seed của từng bản. Độ hụt là phần dương của (mốc − mức sàn)/mốc. Lấy trung bình 10% ID hụt nhiều nhất của từng bản, làm tròn lên theo số ID. CI độ phủ lấy mẫu lại 5.000 lần theo ID, giữ ba seed chung một cụm. Chỉ diễn giải trên mẫu phát triển này.']
for a in 'HR':
 t=[r for r in rows if r['method']==a];gap=[r['min_gap_lb_mm'] for r in t if r['valid'] and r['min_gap_lb_mm']!=None]
 report.append(f"{a} có {sum(r['valid'] for r in t)}/{len(t)} hợp lệ, {sum(r['timeout'] for r in t)} quá giờ, wall trung bình {st.mean(r['wall_s'] for r in t):.2f} s, tối đa {max(r['wall_s'] for r in t):.2f} s. Cận dưới khe nhỏ nhất ghi nhận {min(gap):.6f} mm. Trạng thái nội bộ cuối của chuỗi chính (gồm cả bước lấp dư) {dict(C.Counter(r['details']['u_status'] for r in t))}.")
report+=['## Kiểm tra độ nhạy',table1(spec),'Các lát cắt chồng nhau. CPU được chọn theo hình, không dùng chênh lệch này để kết luận nhân quả. Các dòng riêng seed chỉ dùng một lượt mỗi ID.','## Từng lượt tụt từ hai bộ',md(['ID','Seed','H','R','Δ','H chính','H ô','R chính','R ô','CPU chính'],[block(p) for p in severe]),'Ô ghi 0 có thể vì nhánh ô chưa ghi ứng viên vượt mốc đang biết, không đồng nghĩa đầu ra cuối bị rỗng.','## Mức sàn giảm',listcases(regressions),'## Mức sàn tăng',listcases(pos),'## Theo họ hình',table1(sorted(ss[3 if quick else 5:],key=lambda x:x['pp']))]
(out/'REPORT.md').write_text('\n\n'.join(report)+'\n',encoding='utf8')
print('severe',len(severe),'won by H tile',sum((p['H_tile'] or 0)>(p['H_main'] or 0) for p in severe))

if not quick:
 with (out/'REPORT.md').open('a',encoding='utf8') as file:file.write('\n'+(root/'notes.md').read_text('utf-8-sig'))
