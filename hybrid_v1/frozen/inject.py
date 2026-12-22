"""Create an isolated G2 variant. The frozen baseline itself is never modified."""
HOOK = '''
    variant = os.environ.get('GEO53_METHOD', '')
    if variant in ('A','B','C'):
        before = best_n
        tick = time.perf_counter()
        geo = log["geo53"] = dict(before=before, variant=variant, adopted=False)
        end = min(start + budget - 8, tick + {'A':6,'B':7,'C':11}[variant])
        try:
            if best_n >= ub:
                geo["skip"] = "bound"
            elif end <= tick + .15:
                geo["skip"] = "clock"
            elif any('radius' in p for p in data['pieces']):
                geo["skip"] = "circle"
            else:
                branch = __import__('geo_' + variant.lower())
                warm = locals().get('p_n1') if locals().get('n_n1') == best_n+1 else None
                kw = {'warm_items': warm} if variant == 'C' else {}
                geo['warm'] = bool(warm)
                report = geo['detail'] = {}
                items = branch.search(data, before, end, seed, sys.modules[__name__], report, **kw)
                if items:
                    n = len(items)//npk
                    geo['candidate'] = n
                    counts = Counter(it['item_id'] for it in items)
                    if n > before and counts == Counter({i:n*int(p['quantity']) for i,p in enumerate(data['pieces'])}) and time.perf_counter() < start + budget - 5:
                        output = sb.to_output(data, st.warm_doc(data,items,n))
                        geo['adopted'] = update_incumbent(output, 'geo53_'+variant)
                        if geo['adopted']:
                            n_final = best_n
                            jitter_info = {'applied':False}
                        else:
                            geo['reject'] = 'checker_or_margin'
        except Exception as exc:
            geo['error'] = f"{type(exc).__name__}: {exc}"[:300]
        geo['seconds'] = round(time.perf_counter()-tick,4)
        elapsed = time.perf_counter() - start
        timings['total_s'] = round(elapsed,3)
'''
def patch(b):
    src=b.decode('utf-8-sig')
    mark='    n_final = int(best_v.get("n", 0))\n'
    assert src.count(mark)==1
    src=src.replace(mark,mark+HOOK)
    from fast import FAST
    key='        return empty, meta'
    assert src.count(key)==1
    src=src.replace(key,FAST+key)
    compile(src,'variant','exec')
    return src.encode()

