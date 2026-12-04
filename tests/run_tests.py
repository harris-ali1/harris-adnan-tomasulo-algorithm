# run_tests.py
# Runs every test case with issue width 1, 2, 3 and 4 and checks:
#   1. final registers and memory match a simple in-order reference
#      interpreter (so the result is correct for every issue width)
#   2. the timing table follows the pipeline rules:
#        - at most W instructions issue per cycle, in program order
#        - at most W instructions commit per cycle, in program order
#        - at most (# CDBs) results written back per cycle
#        - each functional unit starts at most one instruction per cycle
#        - memory accesses never overlap (single-ported memory)
#        - stage order: issue < exe start <= exe end < wb < commit
#
# usage (from the tests folder):  python run_tests.py
#        print a summary table:    python run_tests.py --summary

import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(HERE, '..', 'code')
sys.path.insert(0, CODE)
from config import read_config  # noqa: E402

INT_OPS = ('Add', 'Addi', 'Sub', 'Bne', 'Beq')
FP_ADD_OPS = ('Add.d', 'Sub.d')


def reference(cfg):
    """Run the program one instruction at a time (no pipeline at all)."""
    R = [0] * 32
    F = [0] * 32
    M = [0] * 256
    for k, v in cfg['reg_int'].items():
        if k != 0:
            R[k] = v
    for k, v in cfg['reg_fp'].items():
        F[k] = v
    for k, v in cfg['memory'].items():
        M[k] = v
    prog = cfg['instructions']
    pc = 0
    steps = 0
    while pc < len(prog):
        steps += 1
        assert steps < 100000, 'reference: infinite loop'
        t = prog[pc].split(' ')
        op = t[0]
        nxt = pc + 1

        def reg(name):
            return R[int(name[1:])] if name[0] == 'R' else F[int(name[1:])]

        def setreg(name, val):
            if name[0] == 'R':
                if int(name[1:]) != 0:
                    R[int(name[1:])] = val
            else:
                F[int(name[1:])] = val

        if op in ('Ld', 'Sd'):
            m = re.match(r'(-?\d+)\((R\d+)\)', t[2])
            addr = int(m.group(1)) + reg(m.group(2))
            if op == 'Ld':
                setreg(t[1], M[addr])
            else:
                M[addr] = reg(t[1])
        elif op in ('Add', 'Add.d'):
            setreg(t[1], reg(t[2]) + reg(t[3]))
        elif op in ('Sub', 'Sub.d'):
            setreg(t[1], reg(t[2]) - reg(t[3]))
        elif op == 'Addi':
            setreg(t[1], reg(t[2]) + int(t[3]))
        elif op == 'Mult.d':
            setreg(t[1], reg(t[2]) * reg(t[3]))
        elif op in ('Bne', 'Beq'):
            equal = reg(t[1]) == reg(t[2])
            taken = (not equal) if op == 'Bne' else equal
            if taken:
                # same offset rule as the simulator: offset is in bytes
                nxt = int(pc + 1 + int(t[3]) / 4)
        pc = nxt
    return R, F, M


ROW = re.compile(r'^(.{30})(\[[^\]]*\])\s+(\[[^\]]*\])\s+(\[[^\]]*\])\s+(\[[^\]]*\])\s+(\[[^\]]*\])\s*$')


def lst(text):
    text = text.strip()[1:-1].strip()
    return [int(x) for x in text.split(',')] if text else []


def run_sim(path, width):
    out = subprocess.run([sys.executable, 'main.py', path, '--issue-width', str(width)],
                         cwd=CODE, capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError(out.stderr)
    rows = []
    lines = out.stdout.splitlines()
    for line in lines:
        m = ROW.match(line)
        if m:
            rows.append({'ins': m.group(1).strip(), 'issue': lst(m.group(2)),
                         'exe': lst(m.group(3)), 'mem': lst(m.group(4)),
                         'wb': lst(m.group(5)), 'commit': lst(m.group(6))})
    # registers
    R = [0] * 32
    F = [0] * 32
    i = lines.index('REGISTER VALUES') + 1
    for _ in range(8):
        names = lines[i].split()
        vals = lines[i + 1].split()[1:]
        for n, v in zip(names, vals):
            num = float(v) if '.' in v else int(v)
            (R if n[0] == 'R' else F)[int(n[1:])] = num
        i += 2
    M = [0] * 256
    i = lines.index('NON-ZERO MEMORY VALUES') + 2
    while i < len(lines) and lines[i].strip():
        a, v = lines[i].split()
        M[int(a)] = float(v) if '.' in v else int(v)
        i += 1
    total = int(re.search(r'Total cycles: (\d+)', out.stdout).group(1))
    return rows, R, F, M, total, out.stdout


def close(a, b):
    return abs(float(a) - float(b)) < 1e-6


def count(cycles):
    c = {}
    for x in cycles:
        c[x] = c.get(x, 0) + 1
    return c


def check_timing(rows, width, cdbs):
    errs = []
    issues = [r['issue'][0] for r in rows]
    if issues != sorted(issues):
        errs.append('issue out of program order')
    for cyc, n in count(issues).items():
        if n > width:
            errs.append('%d issued in cycle %d' % (n, cyc))
    for cyc, n in count([r['wb'][0] for r in rows if r['wb']]).items():
        if n > cdbs:
            errs.append('%d write-backs in cycle %d' % (n, cyc))
    # commits: stores and branches don't use a commit slot (same as original)
    normal = [r['commit'][0] for r in rows if r['wb']]
    for cyc, n in count(normal).items():
        if n > width:
            errs.append('%d commits in cycle %d' % (n, cyc))
    allc = [r['commit'][0] for r in rows if r['commit']]
    if allc != sorted(allc):
        errs.append('commit out of program order')
    # one start per unit per cycle
    units = {'int': [], 'fpadd': [], 'fpmul': [], 'addr': []}
    for r in rows:
        op = r['ins'].split()[0]
        if not r['exe']:
            continue
        if op in INT_OPS:
            units['int'].append(r['exe'][0])
        elif op in FP_ADD_OPS:
            units['fpadd'].append(r['exe'][0])
        elif op == 'Mult.d':
            units['fpmul'].append(r['exe'][0])
        else:
            units['addr'].append(r['exe'][0])
    for u, starts in units.items():
        for cyc, n in count(starts).items():
            if n > 1:
                errs.append('%s unit started %d instructions in cycle %d' % (u, n, cyc))
    # memory accesses (2 numbers = real access, 1 number = store forwarding)
    spans = sorted(r['mem'] for r in rows if len(r['mem']) == 2)
    for a, b in zip(spans, spans[1:]):
        if b[0] <= a[1]:
            errs.append('memory accesses overlap %s %s' % (a, b))
    # stage order
    for r in rows:
        if r['exe'] and not (r['issue'][0] < r['exe'][0] <= r['exe'][-1]):
            errs.append('bad issue/exe order: ' + r['ins'])
        if r['wb'] and r['exe'] and not (r['exe'][-1] < r['wb'][0]):
            errs.append('bad exe/wb order: ' + r['ins'])
        if r['wb'] and r['commit'] and not (r['wb'][0] < r['commit'][0]):
            errs.append('bad wb/commit order: ' + r['ins'])
    return errs


def main():
    summary = '--summary' in sys.argv
    tests = sorted(f for f in os.listdir(HERE) if f.startswith('test') and f.endswith('.txt'))
    failures = 0
    table = []
    for t in tests:
        path = os.path.join(HERE, t)
        cfg = read_config(path)
        eR, eF, eM = reference(cfg)
        cycles = []
        for w in (1, 2, 3, 4):
            rows, R, F, M, total, _ = run_sim(path, w)
            errs = []
            for k in range(32):
                if not close(R[k], eR[k]):
                    errs.append('R%d = %s, expected %s' % (k, R[k], eR[k]))
                if not close(F[k], eF[k]):
                    errs.append('F%d = %s, expected %s' % (k, F[k], eF[k]))
            for k in range(256):
                if not close(M[k], eM[k]):
                    errs.append('Mem[%d] = %s, expected %s' % (k, M[k], eM[k]))
            errs += check_timing(rows, w, w)
            status = 'PASS' if not errs else 'FAIL'
            if errs:
                failures += 1
            print('%-32s width %d  %4d cycles  %s' % (t, w, total, status))
            for e in errs:
                print('      ' + e)
            cycles.append(total)
        table.append((t, cycles))
    if summary:
        print('')
        print('| Test | W=1 | W=2 | W=3 | W=4 | Speedup (W=4 vs W=1) |')
        print('|---|---|---|---|---|---|')
        for t, c in table:
            print('| %s | %s | %.2fx |' % (t[:-4], ' | '.join(str(x) for x in c), c[0] / c[3]))
    print('')
    print('ALL PASSED' if failures == 0 else '%d FAILURES' % failures)
    return failures


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
