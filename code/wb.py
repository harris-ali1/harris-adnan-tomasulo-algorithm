# Qing
# 29th May 2017
# modified for multi-issue: multiple CDBs, RAT update fix

'''
1. broadcast data on cdb
2. fetch data from results queue
3. remove entry in results queue

[multi-issue] cdbs is now a list of CDBs (one per result per cycle).
By default there are as many CDBs as the issue width, so the machine can
write back as many results per cycle as it issues.
'''
# function: find ROB entry by tag
def find_ROB_entry(ROB, tag):
    for index in range(len(ROB)):
        if ROB[index].ROB_tag == tag:
            break
    return index

# function: boroadcast
# rat_int, rat_fp, reservation stations, ld_sd_queue, ROB
def boroadcast(cdb, rat_int, rat_fp,
                rs_int_adder, rs_fp_adder, rs_fp_multi,
                ld_sd_queue, ROB, cycle):
    # dest_tag
    dest_tag = cdb.dest_tag
    index = find_ROB_entry(ROB, dest_tag)
    reg_tag = ROB[index].dest_tag
    # [multi-issue] only write the value into the RAT if the RAT still points
    # at this ROB entry. The original always overwrote it, so if a younger
    # instruction had already renamed the same register, the RAT lost that
    # newer mapping and later instructions read a stale value. With more
    # instructions in flight (multi-issue) this happens a lot more often.
    # rat_int
    if reg_tag[0] == 'R':
        if rat_int[int(reg_tag[1:])] == dest_tag:
            rat_int[int(reg_tag[1:])] = cdb.value
    # rat_fp
    if reg_tag[0] == 'F':
        if rat_fp[int(reg_tag[1:])] == dest_tag:
            rat_fp[int(reg_tag[1:])] = cdb.value
    # rs list
    rs_list = [rs_int_adder, rs_fp_adder, rs_fp_multi]
    for rs in rs_list:
        for element in rs:
            if (element.tag_1st==dest_tag)&(element.valid_1st==0):
                element.value_1st = cdb.value
                element.valid_1st = 1
            if (element.tag_2nd==dest_tag)&(element.valid_2nd==0):
                element.value_2nd = cdb.value
                element.valid_2nd = 1
    # ld_sd_queue
    for element in ld_sd_queue:
        if (element.data==dest_tag)&(element.op=='Sd'):
            element.data = cdb.value
        if (element.reg_tag==dest_tag)&(element.valid==0):
            element.reg_value = cdb.value
            element.valid = 1
    # ROB
    for element in ROB:
        if element.ROB_tag == dest_tag:
            element.value = cdb.value
            element.cdb.append(cycle)

# function: wb
# [multi-issue] same two steps as before, done for every CDB:
#   1. every CDB that was loaded last cycle broadcasts now
#   2. load up to len(cdbs) new results from the results buffer
def wb(cdbs, rat_int, rat_fp,
        rs_int_adder, rs_fp_adder, rs_fp_multi,
        ld_sd_queue, ROB, cycle,
        results_buffer):
    # broadcast
    for cdb in cdbs:
        if cdb.valid == 1:
            boroadcast(cdb, rat_int, rat_fp,
                        rs_int_adder, rs_fp_adder, rs_fp_multi,
                        ld_sd_queue, ROB, cycle)
            cdb.valid = 0
    # fetch data from results queue
    for cdb in cdbs:
        if cdb.valid == 0:
            if len(results_buffer)>0:
                cdb.valid = 1
                cdb.value = results_buffer[0].value
                cdb.dest_tag = results_buffer[0].dest_tag
                results_buffer.popleft()
