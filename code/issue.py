# Based on Qing's issue.py (21st May 2017).
# Changes for the multi-issue assignment (Rushi Kedhar Konduru, PSID 2481344):
#   - issue() now issues up to `issue_width` instructions per cycle, in program
#     order. It stops early at the first instruction that cannot issue
#     (ROB / RS / load-store queue full), because issue is in order, and it stops
#     after a branch, because fetch waits until the branch is resolved.
#   - instructions issued in the same cycle rename registers one after another,
#     so a later instruction in the group sees the ROB tag of an earlier one
#     (RAW, WAR and WAW inside one issue group are handled by the RAT).
#   - Beq added (only Bne existed). R0 is never renamed (it is hardwired to 0).
#   - Ld/Sd operands are parsed with a regex, so R10..R31 and any offset work
#     (the original sliced fixed character positions).
#   - ROB tags come from a running counter (mod ROB size).

from init import ld_sd_entry, ROB_entry, parse_mem_operand

INT_OPS = ('Add', 'Addi', 'Sub')
FP_ADD_OPS = ('Add.d', 'Sub.d')
FP_MUL_OPS = ('Mult.d',)
BRANCH_OPS = ('Bne', 'Beq')


# function: read a source operand through the RAT
# returns (tag, value, valid)
def read_operand(register, rat_int, rat_fp):
    if register == 'R0':
        return None, 0, 1
    if register[0] in 'RF' and register[1:].isdigit():
        rat = rat_int if register[0] == 'R' else rat_fp
        entry = rat[int(register[1:])]
        if type(entry) == str:          # renamed: wait for this ROB tag
            return entry, None, 0
        return None, entry, 1           # value is available
    return None, int(register), 1       # immediate number


# function: find a free tag for a new ld_sd_queue entry
def find_tag_new_ldsd_entry(ld_sd_queue, size_ld_sd_queue):
    used = {e.ld_sd_tag for e in ld_sd_queue}
    for i in range(size_ld_sd_queue):
        if 'ldsd' + str(i) not in used:
            return 'ldsd' + str(i)


# function: put ins into ROB
def put_ins_into_ROB(state, cycle, ins, ldsd_tag):
    op, args = ins.split(' ')[0], ins.split(' ')[1:]
    entry = ROB_entry()
    entry.ROB_tag = 'ROB' + str(state.rob_counter % state.size_ROB)
    state.rob_counter += 1
    entry.seq = state.seq_counter         # program-order number (for printing)
    state.seq_counter += 1
    entry.PC = state.PC.PC
    entry.text = ins
    if op == 'Sd':
        entry.kind = 'sd'
        entry.dest_tag = ldsd_tag
    elif op in BRANCH_OPS:
        entry.kind = 'br'
        entry.dest_tag = None
        entry.offset = int(args[-1])
    else:  # ALU and Ld
        entry.kind = 'ld' if op == 'Ld' else 'alu'
        entry.dest_tag = args[0]
    entry.issue = [cycle]
    entry.exe, entry.mem, entry.cdb, entry.commit = [], [], [], []
    state.ROB.append(entry)
    return entry


# function: put ALU / branch instruction into a reservation station
def put_ins_into_rs(station, index, ins, rob_entry, rat_int, rat_fp):
    op, args = ins.split(' ')[0], ins.split(' ')[1:]
    src = args[0:2] if op in BRANCH_OPS else args[1:3]
    entry = station[index]
    entry.busy = 1
    entry.op = op
    entry.tag_1st, entry.value_1st, entry.valid_1st = read_operand(src[0], rat_int, rat_fp)
    entry.tag_2nd, entry.value_2nd, entry.valid_2nd = read_operand(src[1], rat_int, rat_fp)
    entry.dest_tag = rob_entry.ROB_tag
    entry.seq = rob_entry.seq


# function: put ins into ld_sd_queue
def put_ins_into_ldsd(ldsd_tag, ld_sd_queue, ins, rob_entry, rat_int, rat_fp):
    op, args = ins.split(' ')[0], ins.split(' ')[1:]
    e = ld_sd_entry()
    e.ld_sd_tag = ldsd_tag
    e.ready = 0                        # address not computed yet
    e.op = op
    if op == 'Sd':                     # data to store: value or ROB tag
        tag, value, valid = read_operand(args[0], rat_int, rat_fp)
        e.data = value if valid else tag
    e.dest_tag = rob_entry.ROB_tag
    e.immediate, base = parse_mem_operand(args[1])
    e.reg_tag, e.reg_value, e.valid = read_operand(base, rat_int, rat_fp)
    ld_sd_queue.append(e)


# function: check space of reservation station
def check_rs_space(station):
    for i in range(len(station)):
        if station[i].busy == 0:
            return i
    return -1


# update RAT for the destination register
def update_rat(rob_entry, rat_int, rat_fp):
    dest = rob_entry.dest_tag
    if rob_entry.kind not in ('alu', 'ld') or dest == 'R0':
        return
    if dest[0] == 'F':
        rat_fp[int(dest[1:])] = rob_entry.ROB_tag
    elif dest[0] == 'R':
        rat_int[int(dest[1:])] = rob_entry.ROB_tag


# function: try to issue ONE instruction (the original issue() body)
# returns 'ok', 'branch' or 'stall'
def issue_one(state, cycle):
    ins = state.instructions[state.PC.PC]
    op = ins.split(' ')[0]
    if len(state.ROB) >= state.size_ROB:
        return 'stall'
    if op in ('Ld', 'Sd'):
        if len(state.ld_sd_queue) >= state.size_ld_sd_queue:
            return 'stall'
        ldsd_tag = find_tag_new_ldsd_entry(state.ld_sd_queue, state.size_ld_sd_queue)
        rob = put_ins_into_ROB(state, cycle, ins, ldsd_tag)
        put_ins_into_ldsd(ldsd_tag, state.ld_sd_queue, ins, rob, state.rat_int, state.rat_fp)
    else:
        if op in INT_OPS or op in BRANCH_OPS:
            station = state.rs_int_adder
        elif op in FP_ADD_OPS:
            station = state.rs_fp_adder
        elif op in FP_MUL_OPS:
            station = state.rs_fp_multi
        else:
            raise ValueError('unknown instruction: ' + ins)
        index = check_rs_space(station)
        if index < 0:
            return 'stall'
        rob = put_ins_into_ROB(state, cycle, ins, '')
        put_ins_into_rs(station, index, ins, rob, state.rat_int, state.rat_fp)
    update_rat(rob, state.rat_int, state.rat_fp)
    if op in BRANCH_OPS:
        state.PC.valid = 0      # stop fetching until the branch is resolved
        return 'branch'
    state.PC.PC += 1
    return 'ok'


# function: issue up to issue_width instructions this cycle (in order)
def issue(state, cycle):
    issued = 0
    while (issued < state.issue_width and state.PC.valid == 1
           and state.PC.PC < len(state.instructions)):
        result = issue_one(state, cycle)
        if result == 'stall':
            state.stats['issue_stall_cycles'] += 1
            break
        issued += 1
        if result == 'branch':
            break
    state.issued_per_cycle[cycle] = issued
    return issued
