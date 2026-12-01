# Based on Qing's main.py (21st May 2017).
# Changes for the multi-issue assignment (Rushi Kedhar Konduru, PSID 2481344):
#   - everything is read from an input file (see read_input in init.py):
#     python main.py <input file> [--issue-width N]
#   - issue width 1-4 (default 1). The same width is used for the number of
#     CDBs and the number of commits per cycle.
#   - the loop now runs until the program has finished: the original stopped
#     as soon as the ROB was empty, which can happen right after a branch
#     resolves while instructions are still left to fetch, or while the last
#     store is still writing memory.
#   - output in the format the handout asks for: instruction status table,
#     register values, non-zero memory values (plus a short summary).

import argparse
import sys
from collections import deque

from init import read_input, build_rs, ld_sd_exe, ld_sd_mem, cdb, PC, Record
from issue import issue
from exe import exe
from mem import mem
from wb import wb
from commit import commit

MAX_CYCLES = 100000


def build_state(cfg, regs, mem_init, instructions, issue_width=None):
    s = Record()
    s.cfg = cfg
    s.issue_width = issue_width or cfg['issue_width']
    s.instructions = instructions
    '''registers, RAT, memory'''
    s.reg_int = [0] * 32
    s.reg_fp = [0.0] * 32
    for name, value in regs.items():
        if name == 'R0':
            continue                       # R0 is hardwired to 0
        if name[0] == 'R':
            s.reg_int[int(name[1:])] = value
        else:
            s.reg_fp[int(name[1:])] = float(value)
    s.rat_int = list(s.reg_int)            # RAT holds a value or a ROB tag
    s.rat_fp = list(s.reg_fp)
    s.memory = [0] * 256                   # 256 bytes, byte addressed
    for address, value in mem_init.items():
        s.memory[address] = value
    '''reservation stations, functional units, load/store queue'''
    s.rs_int_adder = build_rs(cfg['int']['rs'])
    s.rs_fp_adder = build_rs(cfg['fp_add']['rs'])
    s.rs_fp_multi = build_rs(cfg['fp_mul']['rs'])
    s.fu_int_adder, s.fu_fp_adder, s.fu_fp_multi = deque(), deque(), deque()
    s.ld_sd_queue = deque()
    s.size_ld_sd_queue = cfg['ldsd']['rs']
    s.ld_sd_exe = ld_sd_exe()
    s.ld_sd_mem = ld_sd_mem()
    '''ROB, CDBs'''
    s.ROB = deque()
    s.size_ROB = cfg['rob']
    s.rob_counter = 0
    s.seq_counter = 0
    s.results_buffer = deque()
    s.cdbs = [cdb() for _ in range(s.issue_width)]
    s.PC = PC()
    '''bookkeeping'''
    s.retired = []
    s.issued_per_cycle = {}
    s.committed_per_cycle = {}
    s.stats = {'issue_stall_cycles': 0, 'forwarded_loads': 0}
    return s


def run(cfg, regs, mem_init, instructions, issue_width=None):
    s = build_state(cfg, regs, mem_init, instructions, issue_width)
    cycle = 1
    # run until the program is fetched, the ROB is empty AND the last store
    # has finished writing memory (a store leaves the ROB when it starts
    # writing, so the original loop could stop before the write happened)
    while (len(s.ROB) > 0 or s.ld_sd_mem.busy == 1
           or (s.PC.PC < len(instructions) and s.PC.valid == 1)):
        issue(s, cycle)       # ISSUE
        exe(s, cycle)         # EX
        mem(s, cycle)         # MEM
        wb(s, cycle)          # WB (CDB)
        commit(s, cycle)      # COMMIT
        cycle += 1
        if cycle > MAX_CYCLES:
            raise RuntimeError('stopped after %d cycles (endless loop?)' % MAX_CYCLES)
    # total = last commit, or the end of the last store's memory write
    s.total_cycles = max([max(e.commit + e.mem) for e in s.retired] + [0])
    return s


def span(values):
    if not values:
        return '-'
    if len(values) == 1 or values[0] == values[-1]:
        return str(values[0])
    return '%d-%d' % (values[0], values[-1])


def fmt(value):
    if isinstance(value, float):
        return ('%.4f' % value).rstrip('0').rstrip('.') if value != int(value) else '%.1f' % value
    return str(value)


def report(s, out=sys.stdout):
    w = out.write
    w('Issue width = %d (CDBs = %d, commits/cycle = %d)\n\n'
      % (s.issue_width, len(s.cdbs), s.issue_width))
    w('%-24s%-8s%-10s%-10s%-8s%-8s\n' % ('', 'ISSUE', 'EX', 'MEM', 'WB', 'COMMIT'))
    for e in s.retired:                    # retired in program order
        w('%-24s%-8s%-10s%-10s%-8s%-8s\n' % (e.text, span(e.issue), span(e.exe),
                                             span(e.mem), span(e.cdb), span(e.commit)))
    w('\nREGISTER VALUES\n')
    for prefix, regs in (('R', s.reg_int), ('F', s.reg_fp)):
        for start in (0, 16):
            w('       ' + ''.join(('%s%d' % (prefix, i)).rjust(7) for i in range(start, start + 16)) + '\n')
            w('value: ' + ''.join(fmt(regs[i]).rjust(7) for i in range(start, start + 16)) + '\n')
    w('\nNON-ZERO MEMORY VALUES\n')
    w('%-10s%s\n' % ('Addresses', 'Values'))
    for address, value in enumerate(s.memory):
        if value != 0:
            w('%-10d%s\n' % (address, fmt(value)))
    n = len(s.retired)
    w('\nSUMMARY: %d instructions committed in %d cycles, IPC = %.3f\n'
      % (n, s.total_cycles, n / s.total_cycles if s.total_cycles else 0))


def main(argv=None):
    p = argparse.ArgumentParser(description='Multi-issue Tomasulo simulator')
    p.add_argument('input', help='input file (hardware table, init values, program)')
    p.add_argument('--issue-width', type=int, choices=[1, 2, 3, 4],
                   help='override the "Issue width" line of the input file')
    args = p.parse_args(argv)
    cfg, regs, mem_init, instructions = read_input(args.input)
    s = run(cfg, regs, mem_init, instructions, args.issue_width)
    report(s)


if __name__ == '__main__':
    main()
