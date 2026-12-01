"""Test runner for the multi-issue Tomasulo simulator.

For every test file in tests/ and every issue width 1-4 it checks:
  1. Final registers and memory match a simple in-order reference interpreter
     (so multi-issue never changes the program's result).
  2. Pipeline rules hold for every instruction:
     - issue is in program order and at most W instructions issue per cycle
     - EX starts after issue and lasts exactly the unit's latency
     - at most "# of FUs" EX starts per cycle; the integer adder and the ld/sd
       address unit are unpipelined (one operation at a time per unit)
     - loads: MEM after EX (or 1-cycle forward), WB after MEM
     - ALU: WB after EX ends; at most W broadcasts per cycle
     - commit is in program order, after WB, and at most W register writes per cycle
  3. Width 1 gives exactly the same timing as the ORIGINAL starter code
     on the original test case (t01).
It also prints a cycles / IPC table for the report.

Run:  python3 tests/run_tests.py
"""
import glob
import os
import re
import subprocess
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'code'))

from init import read_input, parse_mem_operand   # noqa: E402
from main import run                              # noqa: E402


def reference(cfg, regs, mem_init, instructions):
    """Plain sequential interpreter of the ISA (no timing)."""
    r = [0] * 32
    f = [0.0] * 32
    for name, v in regs.items():
        if name == 'R0':
            continue
        if name[0] == 'R':
            r[int(name[1:])] = v
        else:
            f[int(name[1:])] = float(v)
    memory = [0] * 256
    for a, v in mem_init.items():
        memory[a] = v

    def get(x):
        if x == 'R0':
            return 0
        if x[0] == 'R':
            return r[int(x[1:])]
        if x[0] == 'F':
            return f[int(x[1:])]
        return int(x)

    def put(x, v):
        if x[0] == 'R' and x != 'R0':
            r[int(x[1:])] = v
        elif x[0] == 'F':
            f[int(x[1:])] = v

    pc, steps = 0, 0
    while pc < len(instructions):
        steps += 1
        assert steps < 100000, 'reference: endless loop'
        op, *a = instructions[pc].split(' ')
        if op == 'Ld':
            off, base = parse_mem_operand(a[1])
            put(a[0], memory[get(base) + off])
        elif op == 'Sd':
            off, base = parse_mem_operand(a[1])
            memory[get(base) + off] = get(a[0])
        elif op in ('Add', 'Add.d', 'Addi'):
            put(a[0], get(a[1]) + get(a[2]))
        elif op in ('Sub', 'Sub.d'):
            put(a[0], get(a[1]) - get(a[2]))
        elif op == 'Mult.d':
            put(a[0], get(a[1]) * get(a[2]))
        elif op in ('Bne', 'Beq'):
            eq = get(a[0]) == get(a[1])
            if (op == 'Beq') == eq:
                pc = pc + 1 + int(a[2])
                continue
        pc += 1
    return r, f, memory, steps


def check_pipeline(s, cfg, W):
    errors = []
    lat = {'Add': 'int', 'Addi': 'int', 'Sub': 'int', 'Bne': 'int', 'Beq': 'int',
           'Add.d': 'fp_add', 'Sub.d': 'fp_add', 'Mult.d': 'fp_mul'}
    issues = [e.issue[0] for e in s.retired]
    if issues != sorted(issues):
        errors.append('issue not in program order')
    for c, n in Counter(issues).items():
        if n > W:
            errors.append('cycle %d issued %d > W' % (c, n))
    commits = [e.commit[0] for e in s.retired]
    if commits != sorted(commits):
        errors.append('commit not in program order')
    reg_commits = Counter(e.commit[0] for e in s.retired if e.kind in ('alu', 'ld'))
    for c, n in reg_commits.items():
        if n > W:
            errors.append('cycle %d committed %d register writes > W' % (c, n))
    for c, n in Counter(e.cdb[0] for e in s.retired if e.cdb).items():
        if n > W:
            errors.append('cycle %d used %d CDBs > W' % (c, n))
    # functional units: at most `# of FUs` EX starts per cycle per unit type;
    # the load/store address unit does one operation at a time
    starts = Counter()
    ldsd_busy = []
    for e in s.retired:
        op = e.text.split(' ')[0]
        if not e.exe:
            continue
        if op in ('Ld', 'Sd'):
            ldsd_busy.append((e.exe[0], e.exe[-1]))
        else:
            starts[(lat[op], e.exe[0])] += 1
    for (unit, c), n in starts.items():
        if n > cfg[unit]['fu']:
            errors.append('cycle %d: %d EX starts on %s (only %d units)' % (c, n, unit, cfg[unit]['fu']))
    # the integer adder is unpipelined: at most `# of FUs` int ops in EX at once
    int_use = Counter()
    for e in s.retired:
        if e.exe and lat.get(e.text.split(' ')[0]) == 'int':
            for c in range(e.exe[0], e.exe[-1] + 1):
                int_use[c] += 1
    for c, n in int_use.items():
        if n > cfg['int']['fu']:
            errors.append('cycle %d: %d ops in the unpipelined integer adder' % (c, n))
    ldsd_busy.sort()
    for (a0, a1), (b0, b1) in zip(ldsd_busy, ldsd_busy[1:]):
        if b0 <= a1:
            errors.append('load/store address unit used twice in cycle %d' % b0)
    for e in s.retired:
        t = e.text
        op = t.split(' ')[0]
        if len(e.exe) != 2 or e.exe[0] <= e.issue[0]:
            errors.append(t + ': EX must start after issue')
            continue
        if op in ('Ld', 'Sd'):
            ex = cfg['ldsd']['ex']
        else:
            ex = cfg[lat[op]]['ex']
        if e.exe[1] - e.exe[0] + 1 != ex:
            errors.append(t + ': EX length %d != %d' % (e.exe[1] - e.exe[0] + 1, ex))
        if e.kind == 'ld':
            if not e.mem or e.mem[0] <= e.exe[1]:
                errors.append(t + ': MEM must follow EX')
            elif len(e.mem) == 2 and e.mem[1] - e.mem[0] + 1 != cfg['ldsd']['mem']:
                errors.append(t + ': MEM length wrong')
            if not e.cdb or e.cdb[0] <= e.mem[-1]:
                errors.append(t + ': WB must follow MEM')
        if e.kind == 'alu' and (not e.cdb or e.cdb[0] <= e.exe[1]):
            errors.append(t + ': WB must follow EX')
        if e.kind in ('alu', 'ld') and e.commit[0] <= e.cdb[0]:
            errors.append(t + ': COMMIT must follow WB')
        if e.kind == 'sd' and (not e.mem or e.commit[0] != e.mem[0] or e.mem[0] <= e.exe[1]):
            errors.append(t + ': store must write memory at commit, after EX')
        if e.kind == 'br' and e.commit[0] <= e.exe[1]:
            errors.append(t + ': branch commit must follow EX')
    return errors


def compare_with_original():
    """Width 1 on t01 vs the untouched starter code in original_code/."""
    out = subprocess.run([sys.executable, 'main.py'], cwd=os.path.join(ROOT, 'original_code'),
                         capture_output=True, text=True, check=True).stdout
    orig = []
    for line in out.splitlines()[1:]:
        lists = re.findall(r'\[([^\]]*)\]', line)
        if len(lists) == 5:
            orig.append(tuple(tuple(int(x) for x in l.split(',') if x.strip()) for l in lists))
    cfg, regs, mem, ins = read_input(os.path.join(HERE, 't01_original.txt'))
    s = run(cfg, regs, mem, ins, 1)
    mine = []
    for e in s.retired:
        commit = tuple(e.commit) if e.kind != 'br' else ()   # original printed [] for branches
        mine.append((tuple(e.issue), tuple(e.exe), tuple(e.mem), tuple(e.cdb), commit))
    return orig == mine, len(orig)


def main():
    failures = 0
    rows = []
    for path in sorted(glob.glob(os.path.join(HERE, 't*.txt'))):
        name = os.path.basename(path)[:-4]
        cfg, regs, mem, ins = read_input(path)
        ref_r, ref_f, ref_m, n_dyn = reference(cfg, regs, mem, ins)
        cycles = []
        for W in (1, 2, 3, 4):
            s = run(cfg, regs, mem, ins, W)
            errs = check_pipeline(s, cfg, W)
            if s.reg_int != ref_r or s.reg_fp != ref_f or s.memory != ref_m:
                errs.append('final registers/memory differ from reference')
            if len(s.retired) != n_dyn:
                errs.append('committed %d instructions, reference ran %d' % (len(s.retired), n_dyn))
            status = 'PASS' if not errs else 'FAIL'
            failures += bool(errs)
            print('%-22s W=%d  %-4s  cycles=%3d  IPC=%.3f' % (name, W, status, s.total_cycles,
                                                           len(s.retired) / s.total_cycles))
            for e in errs:
                print('      - ' + e)
            cycles.append(s.total_cycles)
        rows.append((name, n_dyn, cycles))
    same, n = compare_with_original()
    print('\nWidth 1 vs original starter code on t01 (%d instructions): %s'
          % (n, 'IDENTICAL timing' if same else 'DIFFERENT'))
    failures += not same
    print('\n%-22s %5s %7s %7s %7s %7s %9s' % ('test', 'instr', 'W=1', 'W=2', 'W=3', 'W=4', 'speedup4'))
    for name, n_dyn, c in rows:
        print('%-22s %5d %7d %7d %7d %7d %8.2fx' % (name, n_dyn, *c, c[0] / c[3]))
    print('\n%s' % ('ALL TESTS PASSED' if failures == 0 else '%d FAILURES' % failures))
    return failures


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
