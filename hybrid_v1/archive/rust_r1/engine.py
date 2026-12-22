from pathlib import Path as P
import sys,os,shutil
here=P(__file__).resolve().parent
tri=here.parents[2];sys.path.insert(0,str(tri));os.chdir(tri)
rust=tri/'rust3';r=here/'R'
shutil.copytree(rust/'U',r,dirs_exist_ok=True)
opt=r/'src/optimizer'
with (opt/'windows.rs').open('a') as f:f.write("""
// Choose a seam away from large crossing contours. Each window gets one
// cut. Keep the original phase as a candidate, including near the edges.
pub fn seams(spans:&[(f32,f32,f32)],width:f32,delta:f32,n:usize,phase:f32)->Vec<f32>{
    let pitch=width/n as f32;
    (0..n).map(|i|{
        let mut best=f32::INFINITY;
        let mut cut=pitch*(i as f32+phase);
        for offset in [0.0f32,-0.08,0.08,-0.18,0.18,-0.30,0.30]{
            let x=pitch*(i as f32+(phase+offset).clamp(0.08,0.92));
            let mut cost=offset.abs()*0.1;
            for &(lo,hi,h) in spans {
                let depth=(hi-x).min(x-lo)+delta;
                if depth>0.0 {cost+=depth.min(2.0*delta+1.0)*h.sqrt();}
            }
            if cost<best {best=cost;cut=x;}
        }
        cut
    }).collect()
}
""")
p=opt/'separator.rs';s=p.read_text()
a=s.index('        let count=if self.windows');b=s.index('        self.prob.change_strip_width',a)
s=s[:a]+"""        let adaptive=self.windows && delta<0. && items_to_shift.len()>=32;
        let count=if adaptive {self.workers.len().clamp(2,3)} else {1};
        let phase=(split_position/old_width).clamp(0.15,0.85);
        let seams=if adaptive {
            let spans=self.prob.layout().placed_items().iter().map(|(_,pi)|{
                let bb=pi.shape().bbox();
                (bb.x_min,bb.x_max,bb.y_max-bb.y_min)
            }).collect_vec();
            super::windows::seams(&spans,old_width,-delta/count as f32,count,phase)
        } else {vec![]};
"""+s[b:]
s=s.replace('(0..count).filter(|i|x>old_width*(*i as f32+phase)/count as f32)','seams.iter().filter(|&&edge|x>edge)')
s=s.replace('let mut edits=vec!', 'let before=self.ct.clone();\n            let mut edits=vec!').replace('self.prob.restore(&best.prob.save());\n                self.ct=best.ct.clone();','''if best.ct.get_total_weighted_loss() < before.get_total_weighted_loss() {
                    self.prob.restore(&best.prob.save());
                    self.ct=best.ct.clone();
                } else {
                    self.prob.restore(&master_sol);
                    self.ct=before;
                }''')
assert 'let cuts=seams' in s and 'self.ct=before' in s
p.write_text(s)
code=(tri/'build_rust3.py').read_text().replace("root=P('rust3')","root=here").replace("root/'sp'","rust/'sp'").replace("root/'base'","rust/'base'").replace("root/'build.template'","rust/'build.template'")
exec(code)
