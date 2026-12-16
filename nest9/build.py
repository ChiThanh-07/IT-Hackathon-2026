from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import subprocess

HERE = Path(__file__).resolve().parent


def build(name):
    flags = ['g++', '-std=c++17', '-O3', '-march=native', '-pthread']
    if name == 'nest8':
        output = name + ('.exe' if os.name == 'nt' else '')
    else:
        flags += ['-shared', '-static' if os.name == 'nt' else '-fPIC']
        if name in ('dense', 'weighted'):
            flags += ['-ffast-math']
        output = (name + '.dll') if os.name == 'nt' else ('lib' + name + '.so')
    subprocess.run([*flags, name+'.cpp', '-o', output], cwd=HERE, check=True)


if __name__ == '__main__':
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(build, ['nest8', 'dense', 'weighted', 'front', 'diskpack']))
    import front, dense, weighted, contacts, solver, cv2
    front.library()
    dense.library()
    weighted.library()
    contacts.native()
    print('Native libraries and solver loaded successfully')
