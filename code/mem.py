# Based on Qing's mem.py (26th May 2017).
# Changes for the multi-issue assignment (Rushi Kedhar Konduru, PSID 2481344):
#   - bug fix: a store now writes memory only when it is the oldest
#     instruction in the ROB (stores write memory at commit). In the original,
#     check_if_sd_committable was used without () so this test was always true,
#     and the function itself read a field that does not exist (ldsd_tag).
#   - bug fix: the forwarding loop reused the variable `index` for the ROB
#     position, which broke the loop over the queue.
#   - bug fix: when choosing a load to send to memory, the original checked the
#     data field of queue entry 0 instead of the load itself.
#   - forwarding now looks back to the nearest store with the SAME address and
#     only forwards if every store in between has a known, different address.
#     (The original only looked at the nearest store of any address.)
#   - memory is single-ported: one access at a time, as before.

from init import fu_result
from exe import find_ROB_entry


def has_data(value):
    return type(value) in (int, float)


# function: forward check from an older store
# returns [data] if forwarding is possible this cycle, else []
def forward_check_from_sd(ld_sd_queue, index):
    load = ld_sd_queue[index]
    for i in reversed(range(index)):
        older = ld_sd_queue[i]
        if older.op != 'Sd':
            continue
        if older.ready == 0:                  # unknown address: must wait
            return []
        if older.address == load.address:     # nearest matching store
            return [older.data] if has_data(older.data) else []
    return []


# function: check if all previous Sd are ready and do not match the load address
def check_all_previous_Sd_no_match(ld_sd_queue, index):
    for i in range(index):
        e = ld_sd_queue[i]
        if e.op == 'Sd' and (e.ready == 0 or e.address == ld_sd_queue[index].address):
            return False
    return True


# function: put entry into ld_sd_mem
def put_entry_into_ld_sd_mem(unit, entry):
    unit.busy = 1
    unit.cycle = 0
    unit.address = entry.address
    unit.dest_tag = entry.dest_tag
    unit.op = entry.op
    if entry.op == 'Sd':
        unit.data = entry.data


# function: a store may write memory only when it is the oldest ROB entry
def check_if_sd_committable(ld_sd_queue, ROB):
    return len(ROB) > 0 and ROB[0].kind == 'sd' and ROB[0].ROB_tag == ld_sd_queue[0].dest_tag


def check_address(memory, address):
    if not (0 <= address < len(memory)):
        raise IndexError('memory address %d is outside 0..%d' % (address, len(memory) - 1))


# function: mem stage
def mem(state, cycle):
    queue, unit, ROB = state.ld_sd_queue, state.ld_sd_mem, state.ROB
    time_ld_sd_mem = state.cfg['ldsd']['mem']
    '''forwarding check for all ready loads'''
    remove_list = []
    for index, element in enumerate(queue):
        # address must have been computed in an EARLIER cycle (forwarding is
        # done in the MEM stage, after EX)
        if (index >= 1 and element.op == 'Ld' and element.ready == 1
                and element.addr_cycle < cycle):
            data = forward_check_from_sd(queue, index)
            if data:
                state.results_buffer.append(fu_result(data[0], element.dest_tag))
                remove_list.append(element)
                find_ROB_entry(ROB, element.dest_tag).mem.append(cycle)
                state.stats['forwarded_loads'] += 1
    for element in remove_list:
        queue.remove(element)

    '''ld_sd_mem execution'''
    if unit.busy == 1:
        if unit.cycle == 0:
            rob = find_ROB_entry(ROB, unit.dest_tag)
            rob.mem.extend([cycle, cycle + time_ld_sd_mem - 1])
            if unit.op == 'Sd':
                rob.commit.append(cycle)     # a store commits when it starts writing
        unit.cycle += 1
        if unit.cycle == time_ld_sd_mem:
            unit.busy = 0
            check_address(state.memory, unit.address)
            if unit.op == 'Ld':
                state.results_buffer.append(fu_result(state.memory[unit.address], unit.dest_tag))
            else:
                state.memory[unit.address] = unit.data

    '''fetch new instruction into ld_sd_mem'''
    if unit.busy == 0 and len(queue) > 0:
        head = queue[0]
        if (head.op == 'Sd' and head.ready == 1 and has_data(head.data)
                and check_if_sd_committable(queue, ROB)):
            put_entry_into_ld_sd_mem(unit, queue.popleft())
            return
        for index in range(len(queue)):
            e = queue[index]
            if e.op == 'Ld' and e.ready == 1 and check_all_previous_Sd_no_match(queue, index):
                put_entry_into_ld_sd_mem(unit, e)
                del queue[index]
                return
