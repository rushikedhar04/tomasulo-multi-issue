# Based on Qing's wb.py (29th May 2017).
# Changes for the multi-issue assignment (Rushi Kedhar Konduru, PSID 2481344):
#   - there are now `num_cdb` common data buses (= issue width), so up to
#     issue_width results can be written back in one cycle. Results still wait
#     in results_buffer (in the order they finished) when all buses are busy.
#   - bug fix: a broadcast only clears the RAT if the RAT still points to the
#     broadcasting ROB tag. The original always overwrote the RAT, which wipes
#     out a newer rename of the same register (WAW). With multi-issue this
#     happens much more often.


# function: broadcast one CDB to RAT, reservation stations, ld_sd_queue and ROB
def broadcast(bus, state, cycle):
    dest_tag = bus.dest_tag
    # RAT: only if this ROB entry is still the newest writer of the register
    for rat in (state.rat_int, state.rat_fp):
        for i in range(len(rat)):
            if rat[i] == dest_tag:
                rat[i] = bus.value
    # reservation stations
    for rs in (state.rs_int_adder, state.rs_fp_adder, state.rs_fp_multi):
        for element in rs:
            if element.busy == 1:
                if element.valid_1st == 0 and element.tag_1st == dest_tag:
                    element.value_1st, element.valid_1st = bus.value, 1
                if element.valid_2nd == 0 and element.tag_2nd == dest_tag:
                    element.value_2nd, element.valid_2nd = bus.value, 1
    # ld_sd_queue (store data and base registers)
    for element in state.ld_sd_queue:
        if element.op == 'Sd' and element.data == dest_tag:
            element.data = bus.value
        if element.valid == 0 and element.reg_tag == dest_tag:
            element.reg_value, element.valid = bus.value, 1
    # ROB
    for element in state.ROB:
        if element.ROB_tag == dest_tag:
            element.value = bus.value
            element.cdb.append(cycle)


# function: wb stage
def wb(state, cycle):
    # broadcast everything that was put on a bus last cycle
    for bus in state.cdbs:
        if bus.valid == 1:
            broadcast(bus, state, cycle)
            bus.valid = 0
    # load waiting results onto free buses
    for bus in state.cdbs:
        if bus.valid == 0 and len(state.results_buffer) > 0:
            result = state.results_buffer.popleft()
            bus.valid, bus.value, bus.dest_tag = 1, result.value, result.dest_tag
