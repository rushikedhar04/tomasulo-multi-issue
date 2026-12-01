# Based on Qing's commit.py (29th May 2017).
# Changes for the multi-issue assignment (Rushi Kedhar Konduru, PSID 2481344):
#   - commit() now retires up to `issue_width` register-writing instructions
#     per cycle, always from the head of the ROB (in order).
#   - as in the original, stores and branches do not use a commit slot:
#     a store commits when it starts writing memory (mem.py) and a branch
#     leaves the ROB once it is resolved. They still leave strictly in order.
#   - branches now get a commit cycle in the output (the original printed []).
#   - writes to R0 are ignored (R0 is hardwired to 0).
#   - retired entries are saved so main.py can print one table at the end.


# function: modify architectural register
def modify_arch_reg(entry, reg_int, reg_fp):
    dest = entry.dest_tag
    if dest[0] == 'F':
        reg_fp[int(dest[1:])] = float(entry.value)   # F registers hold floats
    elif dest[0] == 'R' and dest != 'R0':
        reg_int[int(dest[1:])] = entry.value


# function: commit stage
def commit(state, cycle):
    ROB = state.ROB
    slots = 0                               # register writes this cycle
    while len(ROB) > 0:
        head = ROB[0]
        if head.kind == 'br':
            if len(head.exe) < 2:           # not resolved yet
                break
            head.commit.append(cycle + 1)
        elif head.kind == 'sd':
            if len(head.commit) == 0:       # has not started writing memory
                break
        else:
            if len(head.cdb) == 0 or slots >= state.issue_width:
                break
            head.commit.append(cycle + 1)
            modify_arch_reg(head, state.reg_int, state.reg_fp)
            slots += 1
        state.retired.append(ROB.popleft())
    state.committed_per_cycle[cycle + 1] = slots
