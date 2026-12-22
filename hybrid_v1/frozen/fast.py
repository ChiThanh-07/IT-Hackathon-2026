"""Try the same polygon constructors if the incumbent is empty."""
FAST = '''
        method=os.environ.get("GEO53_METHOD","")
        if method in ("A","B","C") and not any('radius' in p for p in data["pieces"]):
            tick=time.perf_counter()
            geo=meta['log']['geo53']=dict(before=0,variant=method,adopted=False,fast=True,detail={})
            try:
                items=__import__('geo_'+method.lower()).search(data,0,min(start+budget-8,tick+6),seed,sys.modules[__name__],geo["detail"])
                if items:
                    n=len(items)//sum(int(p["quantity"]) for p in data["pieces"])
                    output=sb.to_output(data,st.warm_doc(data,items,n))
                    ok,v,aud=parity.check_with_margin(data,output)
                    if ok and v["n"]>0:
                        parity.atomic_write_json(out_p,output)
                        empty=output
                        meta.update(v)
                        meta.update(source="geo53_"+method,margin=aud,n_final=v['n'],t_reach_final_n=time.perf_counter()-start)
                        geo['adopted']=True
                    else:
                        geo['reject']='checker_or_margin'
            except Exception as exc:
                geo['error']=repr(exc)[:300]
            geo['seconds']=time.perf_counter()-tick
            meta['elapsed']=meta['timings']['total_s']=time.perf_counter()-start
'''

FAST+='''
        if meta.get("n_final",0)==0:
            from edgefit import grid
            fit=grid(data)
            if fit:
                ok,v,aud=parity.check_with_margin(data,fit)
                if ok and v["n"]>0:
                    parity.atomic_write_json(out_p,fit)
                    empty=fit
                    meta.update(v)
                    meta.update(source="edgefit",margin=aud,n_final=v["n"],t_reach_final_n=time.perf_counter()-start)
'''
