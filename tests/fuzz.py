"""Random stress test: random programs and random hardware, issue width 1-4.

Every run must end with the same registers and memory as the reference
interpreter and must pass all pipeline checks from run_tests.py.

Run:  python3 tests/fuzz.py [number_of_programs]
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_tests import reference, check_pipeline, run   # noqa: E402
from init import DEFAULT_CONFIG                        # noqa: E402


def random_program(rng):
    ins = []
    n = rng.randint(4, 25)
    R = ['R%d' % i for i in range(0, 6)]
    F = ['F%d' % i for i in range(0, 6)]
    for _ in range(n):
        k = rng.random()
        if k < 0.2:
            ins.append('Addi %s %s %d' % (rng.choice(R[1:]), rng.choice(R), rng.randint(-8, 8)))
        elif k < 0.3:
            ins.append('%s %s %s %s' % (rng.choice(['Add', 'Sub']), rng.choice(R), rng.choice(R), rng.choice(R)))
        elif k < 0.5:
            ins.append('%s %s %s %s' % (rng.choice(['Add.d', 'Sub.d']), rng.choice(F), rng.choice(F), rng.choice(F)))
        elif k < 0.6:
            ins.append('Mult.d %s %s %s' % (rng.choice(F), rng.choice(F), rng.choice(F)))
        elif k < 0.8:
            # base R0 or R6 (R6 is never written) keeps addresses in range
            ins.append('Ld %s %d(%s)' % (rng.choice(F), 4 * rng.randint(0, 6), rng.choice(['R0', 'R6'])))
        else:
            ins.append('Sd %s %d(%s)' % (rng.choice(F), 4 * rng.randint(0, 6), rng.choice(['R0', 'R6'])))
    # sometimes add a small counted loop around a few instructions
    loop_end = 0
    if rng.random() < 0.4 and len(ins) > 3:
        body = rng.randint(1, 3)
        ins = (['Addi R7 R0 %d' % rng.randint(1, 3)] + ins[:body]
               + ['Addi R7 R7 -1', 'Bne R7 R0 %d' % -(body + 2)] + ins[body:])
        loop_end = body + 3
    if rng.random() < 0.3:              # a Beq that skips one instruction (after any loop)
        ins.insert(rng.randint(loop_end, len(ins)), 'Beq R0 R0 1')
    return ins


def random_config(rng):
    cfg = {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULT_CONFIG.items()}
    cfg['int'] = {'rs': rng.randint(1, 4), 'ex': rng.randint(1, 3), 'fu': rng.randint(1, 2)}
    cfg['fp_add'] = {'rs': rng.randint(1, 3), 'ex': rng.randint(1, 4), 'fu': rng.randint(1, 2)}
    cfg['fp_mul'] = {'rs': rng.randint(1, 3), 'ex': rng.randint(1, 10), 'fu': 1}
    cfg['ldsd'] = {'rs': rng.randint(1, 5), 'ex': rng.randint(1, 2), 'mem': rng.randint(1, 5), 'fu': 1}
    cfg['rob'] = rng.randint(2, 16)
    return cfg


def main(n):
    rng = random.Random(2481344)
    bad = 0
    for i in range(n):
        ins = random_program(rng)
        cfg = random_config(rng)
        regs = {'R6': 4, 'F1': 1.5, 'F2': 2.0, 'F3': -0.5, 'F4': 3.0}
        mem = {4 * k: float(k + 1) for k in range(8)}
        ref_r, ref_f, ref_m, n_dyn = reference(cfg, regs, mem, ins)
        for W in (1, 2, 3, 4):
            s = run(cfg, regs, mem, ins, W)
            errs = check_pipeline(s, cfg, W)
            if (s.reg_int, s.reg_fp, s.memory) != (ref_r, ref_f, ref_m):
                errs.append('final state differs from reference')
            if len(s.retired) != n_dyn:
                errs.append('instruction count differs')
            if errs:
                bad += 1
                print('program %d, W=%d:' % (i, W), errs[:3])
                print('  ' + '\n  '.join(ins))
                break
    print('%d random programs x 4 widths: %s' % (n, 'all correct' if not bad else '%d failed' % bad))
    return bad


if __name__ == '__main__':
    sys.exit(1 if main(int(sys.argv[1]) if len(sys.argv) > 1 else 500) else 0)
