"""Bound V1 search earlier and reuse a verified, byte-identical checkpoint."""


def patch(source):
    replacements = [
        ("tile=launch_tiles(allcores[u:],vp,t0+113)",
         "tile=launch_tiles(allcores[u:],vp,t0+108)"),
        ("""],116 if tile else 120,key)""",
         """],110 if tile else 120,key)"""),
        ("rem=(116 if tile else 118.8)-(time.monotonic()-t0)",
         "rem=(110 if tile else 118.8)-(time.monotonic()-t0)"),
        ("details['tile_rc']=join_tiles(tile,t0+116.5)",
         "details['tile_rc']=join_tiles(tile,t0+110.5)"),
        ("ug=grade(target,good());vg=grade(vp,good())",
         """cached=score['valid'] and target.is_file() and target.read_bytes()==base.read_bytes()
            ug=score if cached else grade(target,good())
            details['reused_verified']=cached
            vg=grade(vp,good())"""),
    ]
    for old, new in replacements:
        expected = 2 if old.startswith("rem=") else 1
        if source.count(old) != expected:
            raise ValueError(f"Unexpected V1 source for time guard: {old}")
        source = source.replace(old, new)
    compile(source, "compare.time_guard.py", "exec")
    return source
