# Based on Qing's exe.py (24th May 2017).
# Changes for the multi-issue assignment (Rushi Kedhar Konduru, PSID 2481344):
#   - each functional-unit type can start up to `fu` new operations per cycle
#     (the "# of FUs" column of the input file). FP adder and FP multiplier
#     are pipelined; the integer adder is unpipelined (as the handout says).
#   - when several instructions are ready, the OLDEST one (program order) is
#     sent first. The original picked the lowest RS slot.
#   - bug fix: the original called fu_exe() a second time in the same cycle to
#     start a newly dispatched instruction, which also advanced every operation
#     already in that unit by an extra cycle. Now only the new entry is started.
#   - bug fix: a unit could start two operations in the same cycle (one that
#     was waiting to start plus a newly dispatched one); now at most `fu`
#     operations start per cycle, and the load/store address unit does one at a time.
#   - Beq added. The branch target uses the branch's own PC:
#     target = PC + 1 + offset (offset counted in instructions, i.e. PC+4+offset<<2).

from init import fu_entry, fu_result


# function: find ROB entry by tag (returns None if it is not in the ROB)
def find_ROB_entry(ROB, tag):
    for entry in ROB:
        if entry.ROB_tag == tag:
            return entry
    return None


# function: ready instructions in a reservation station, oldest first
def ready_ins_in_rs(rs):
    ready = [e for e in rs if e.busy == 1 and e.valid_1st == 1 and e.valid_2nd == 1]
    return sorted(ready, key=lambda e: e.seq)


# function: check ld_sd_queue and return the oldest entry whose base register is ready
def check_valid_ins_in_ldsd(ldsd):
    for i in range(len(ldsd)):
        if ldsd[i].valid == 1 and ldsd[i].ready == 0:
            return i
    return -1


# function: compute an ALU result
def alu(op, a, b):
    if op in ('Add', 'Add.d', 'Addi'):
        return a + b
    if op in ('Sub', 'Sub.d'):
        return a - b
    if op == 'Mult.d':
        return a * b
    raise ValueError(op)


# function: move one FU operation forward by one cycle
# returns 1 if the operation STARTED this cycle (used to limit starts per cycle)
def advance(fu, element, results_buffer, state, time_fu, cycle):
    element.cycle += 1
    rob = find_ROB_entry(state.ROB, element.dest_tag)
    started = 0
    if element.cycle == 1:
        rob.exe.append(cycle)                  # EX start
        started = 1
    if element.cycle == time_fu:
        rob.exe.append(cycle)                  # EX end
        if element.op in ('Bne', 'Beq'):
            equal = element.value1 == element.value2
            taken = equal if element.op == 'Beq' else not equal
            rob.taken = taken
            state.PC.PC = rob.PC + 1 + (rob.offset if taken else 0)
            state.PC.valid = 1                 # fetch resumes next cycle
        else:
            results_buffer.append(fu_result(alu(element.op, element.value1, element.value2),
                                            element.dest_tag))
        fu.remove(element)
    return started


# function: functional units execution (all in-flight operations)
# returns how many operations started this cycle
def fu_exe(fu, results_buffer, state, time_fu, cycle):
    started = 0
    for element in list(fu):
        started += advance(fu, element, results_buffer, state, time_fu, cycle)
    return started


# function: ld_sd address calculation (one unit, as in the original)
def ld_sd_execution(state, time_ld_sd_exe, cycle):
    unit = state.ld_sd_exe
    if unit.busy == 1:
        entry = next(e for e in state.ld_sd_queue if e.ld_sd_tag == unit.dest_tag)
        rob = find_ROB_entry(state.ROB, entry.dest_tag)
        if unit.cycle == 0:
            rob.exe.append(cycle)              # EX start
        unit.cycle += 1
        if unit.cycle == time_ld_sd_exe:
            entry.address = unit.value1 + unit.value2
            entry.ready = 1
            entry.addr_cycle = cycle           # MEM / forwarding can start next cycle
            rob.exe.append(cycle)              # EX end
            unit.busy = 0


# function: send ready instructions from one RS group to its functional unit
# `started` = operations that already started in this unit this cycle; with
# num_fu units, at most num_fu operations may start (or be sent) per cycle.
# (The original could start two operations in one unit in the same cycle.)
# An unpipelined unit (the integer adder, per the handout) holds one operation
# from start to finish, so it only takes a new one when a unit is empty.
# busy_before = operations that were in the unit at the start of this cycle
# (they used it this cycle, even if one of them just finished).
def dispatch(rs, fu, num_fu, results_buffer, state, time_fu, cycle, started,
             pipelined=True, busy_before=0):
    free = num_fu - started if pipelined else num_fu - busy_before
    for rs_item in ready_ins_in_rs(rs)[:max(0, free)]:
        element = fu_entry()
        element.cycle = 0
        element.op = rs_item.op
        element.value1 = rs_item.value_1st
        element.value2 = rs_item.value_2nd
        element.dest_tag = rs_item.dest_tag
        fu.append(element)
        rs_item.busy = 0                       # RS freed when execution starts
        # an instruction issued in an earlier cycle starts EX now;
        # one issued this cycle starts next cycle
        if find_ROB_entry(state.ROB, rs_item.dest_tag).issue[0] < cycle:
            advance(fu, element, results_buffer, state, time_fu, cycle)


# function: execution stage
def exe(state, cycle):
    cfg = state.cfg
    buf = state.results_buffer
    '''execution in fu and ld_sd address calculation'''
    ldsd_worked = state.ld_sd_exe.busy == 1    # address unit used this cycle
    int_busy = len(state.fu_int_adder)          # integer adders used this cycle
    ld_sd_execution(state, cfg['ldsd']['ex'], cycle)
    s_int = fu_exe(state.fu_int_adder, buf, state, cfg['int']['ex'], cycle)
    s_fpa = fu_exe(state.fu_fp_adder, buf, state, cfg['fp_add']['ex'], cycle)
    s_fpm = fu_exe(state.fu_fp_multi, buf, state, cfg['fp_mul']['ex'], cycle)
    '''fetch instructions from ld_sd_queue and rs'''
    index = check_valid_ins_in_ldsd(state.ld_sd_queue)
    if index >= 0 and state.ld_sd_exe.busy == 0:
        e = state.ld_sd_queue[index]
        state.ld_sd_exe.busy = 1
        state.ld_sd_exe.cycle = 0
        state.ld_sd_exe.value1 = e.reg_value
        state.ld_sd_exe.value2 = e.immediate
        state.ld_sd_exe.dest_tag = e.ld_sd_tag
        # the address unit is not pipelined: if it already worked this cycle,
        # the new load/store starts next cycle
        if find_ROB_entry(state.ROB, e.dest_tag).issue[0] < cycle and not ldsd_worked:
            ld_sd_execution(state, cfg['ldsd']['ex'], cycle)
    dispatch(state.rs_int_adder, state.fu_int_adder, cfg['int']['fu'], buf, state, cfg['int']['ex'], cycle, s_int,
             pipelined=False, busy_before=int_busy)   # handout: integer adder is unpipelined
    dispatch(state.rs_fp_adder, state.fu_fp_adder, cfg['fp_add']['fu'], buf, state, cfg['fp_add']['ex'], cycle, s_fpa)
    dispatch(state.rs_fp_multi, state.fu_fp_multi, cfg['fp_mul']['fu'], buf, state, cfg['fp_mul']['ex'], cycle, s_fpm)
