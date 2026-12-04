# Qing 
# 24th May 2017

''' 
1. calculate valid instructions
    -- for ALU instructions, write results into fu_results, remove that fu entry  
    -- for LD/SD, write address result immediately back to ld_sd_queue
2. fetch instructions into function unit with spare space
    -- remove ALU instructions from rs
    -- don't remove ld/sd instructions
'''
from init import fu_entry, fu_result

# function: check rs and return valid instruction index
def check_valid_ins_in_rs(rs):
    index = -1
    if len(rs)!=0:
        for i in range(len(rs)):
            if (rs[i].valid_1st==1)&(rs[i].valid_2nd==1)&(rs[i].busy==1):
                index = i
                break
    return index

# function: check ld_sd_queue and return valid instruction index
def check_valid_ins_in_ldsd(ldsd):
    index = -1
    if len(ldsd)!=0:
        for i in range(len(ldsd)):
            if (ldsd[i].valid==1) & (ldsd[i].ready==0):
                index = i
                break
    return index

# function: add entry into fu 
def add_entry_into_fu(fu, ins_in_rs):
    fu[-1].cycle = 0
    fu[-1].op = ins_in_rs.op
    fu[-1].value1 = ins_in_rs.value_1st
    fu[-1].value2 = ins_in_rs.value_2nd
    fu[-1].dest_tag = ins_in_rs.dest_tag

# function: find ROB entry by tag
def find_ROB_entry(ROB, tag):
    for index in range(len(ROB)):
        if ROB[index].ROB_tag == tag:
            break
    return index

# [multi-issue] remembers the last cycle each functional unit started an
# instruction, so a unit never starts two instructions in the same cycle
last_start = {}

# function: functional units execution 
# [multi-issue] only_new=True is used when an instruction that was waiting in
# the RS is moved into the unit. The original called fu_exe() a second time
# in that case, which advanced EVERY instruction already in the pipelined
# unit by an extra cycle (so they finished early). Now the second call only
# advances the new instruction. With more instructions in flight this
# happened constantly with multi-issue.
def fu_exe(fu, fu_results, ROB, time_fu, cycle, PC, only_new=False):
    if len(fu)!=0:
        if only_new:
            fu[-1].cycle += 1
        else:
            for element in fu:
                element.cycle += 1
        # write starting cycle 
        if fu[-1].cycle == 1:
            index = find_ROB_entry(ROB, fu[-1].dest_tag)
            ROB[index].exe.append(cycle)
            last_start[id(fu)] = cycle
        # finish cycle
        if fu[0].cycle == time_fu:
            index = find_ROB_entry(ROB, fu[0].dest_tag)
            ROB[index].exe.append(cycle)
            # calculation result
            fu_results.append(fu_result())
            fu_results[-1].dest_tag = fu[0].dest_tag
            if (fu[0].op=='Add')|(fu[0].op=='Add.d')|(fu[0].op=='Addi'):
                fu_results[-1].value = fu[0].value1 + fu[0].value2
            elif (fu[0].op=='Sub')|(fu[0].op=='Sub.d'):
                fu_results[-1].value = fu[0].value1 - fu[0].value2
            elif (fu[0].op=='Mult.d'):
                fu_results[-1].value = fu[0].value1 * fu[0].value2
            elif (fu[0].op=='Bne')|(fu[0].op=='Beq'):
                fu_results.pop()
                # Bne falls through when equal, Beq falls through when not equal
                equal = (fu[0].value1 == fu[0].value2)
                if (fu[0].op=='Bne' and equal) or (fu[0].op=='Beq' and not equal):
                    PC.PC += 1
                    PC.valid = 1
                else:
                    index = find_ROB_entry(ROB, fu[0].dest_tag)
                    offset = ROB[index].dest_tag
                    PC.PC = int(PC.PC + 1 + offset/4)
                    PC.valid = 1
            else:
                pass
            # remove from fu 
            fu.popleft()

# function: ld_sd_execution 
def ld_sd_execution(ld_sd_exe, time_ld_sd_exe, ld_sd_queue, ROB, cycle):
    if ld_sd_exe.busy == 1:
        # write down starting cycle
        if ld_sd_exe.cycle == 0:            
            ld_sd_exe.last_start = cycle
            for element in ld_sd_queue:
                if element.ld_sd_tag == ld_sd_exe.dest_tag:
                    break
            index = find_ROB_entry(ROB, element.dest_tag)
            ROB[index].exe.append(cycle)
            # execute 
            ld_sd_exe.cycle += 1
        # write address back to ld_sd_queue
        if ld_sd_exe.cycle == time_ld_sd_exe:
            address = ld_sd_exe.value1 + ld_sd_exe.value2
            for element in ld_sd_queue:
                if element.ld_sd_tag == ld_sd_exe.dest_tag:
                    element.address = address
                    element.ready = 1
                    break
            # write down finish cycle
            index = find_ROB_entry(ROB, element.dest_tag)
            ROB[index].exe.append(cycle)
            ld_sd_exe.busy = 0

# function: execution
def exe(fu_int_adder, time_fu_int_adder,
        fu_fp_adder, time_fu_fp_adder,
        fu_fp_multi, time_fu_fp_multi, results_buffer,
        rs_int_adder, rs_fp_adder, rs_fp_multi, 
        ld_sd_exe, time_ld_sd_exe, ld_sd_queue,
        cycle, ROB, PC):
    '''execution in fu and ld_sd address calculation'''
    ld_sd_execution(ld_sd_exe, time_ld_sd_exe, ld_sd_queue, ROB, cycle) 
    # functional units 
    fu_exe(fu_int_adder, results_buffer, ROB, time_fu_int_adder, cycle, PC)
    fu_exe(fu_fp_adder, results_buffer, ROB, time_fu_fp_adder, cycle, PC)
    fu_exe(fu_fp_multi, results_buffer, ROB, time_fu_fp_multi, cycle, PC)
    '''fetch instructions from rs and ld_sd_queue'''
    # from ld_sd_queue
    # check valid ins in ld_sd_queue 
    index = check_valid_ins_in_ldsd(ld_sd_queue)
    # put ins into ld_sd_exe
    if (index>=0)&(ld_sd_exe.busy==0):
        ld_sd_exe.busy = 1
        ld_sd_exe.cycle = 0
        ld_sd_exe.value1 = ld_sd_queue[index].reg_value
        ld_sd_exe.value2 = ld_sd_queue[index].immediate
        ld_sd_exe.dest_tag = ld_sd_queue[index].ld_sd_tag
        # [multi-issue] only start right away if the address unit didn't
        # already start another load/store this cycle
        if (ROB[find_ROB_entry(ROB, ld_sd_queue[index].dest_tag)].issue[0] < cycle) & (getattr(ld_sd_exe, 'last_start', 0) != cycle):
            ld_sd_execution(ld_sd_exe, time_ld_sd_exe, ld_sd_queue, ROB, cycle)
    # from rs 
    # int_adder
    # fetch valid instruction 
    # [multi-issue] the handout says the integer adder is NOT pipelined, so
    # only send it a new instruction when it is empty (the original code
    # pipelined it; with the default 1-cycle latency there's no difference)
    if (check_valid_ins_in_rs(rs_int_adder)>=0) & (len(fu_int_adder)==0):
        index = check_valid_ins_in_rs(rs_int_adder)
        fu_int_adder.append(fu_entry())
        add_entry_into_fu(fu_int_adder, rs_int_adder[index])
        # check if it's a waiting instruction
        # [multi-issue] and that the unit hasn't started something else this cycle
        if (ROB[find_ROB_entry(ROB, rs_int_adder[index].dest_tag)].issue[0] < cycle) & (last_start.get(id(fu_int_adder)) != cycle):
            fu_exe(fu_int_adder, results_buffer, ROB, time_fu_int_adder, cycle, PC, only_new=True)
        # remove ins from rs 
        rs_int_adder[index].busy = 0
    # fp_adder
    if check_valid_ins_in_rs(rs_fp_adder)>=0:
        index = check_valid_ins_in_rs(rs_fp_adder)
        fu_fp_adder.append(fu_entry())
        add_entry_into_fu(fu_fp_adder, rs_fp_adder[index])
        if (ROB[find_ROB_entry(ROB, rs_fp_adder[index].dest_tag)].issue[0] < cycle) & (last_start.get(id(fu_fp_adder)) != cycle):
            fu_exe(fu_fp_adder, results_buffer, ROB, time_fu_fp_adder, cycle, PC, only_new=True)
        # remove ins from rs 
        rs_fp_adder[index].busy = 0
    # fp_multi
    if check_valid_ins_in_rs(rs_fp_multi)>=0:
        index = check_valid_ins_in_rs(rs_fp_multi)
        fu_fp_multi.append(fu_entry())
        add_entry_into_fu(fu_fp_multi, rs_fp_multi[index])
        if (ROB[find_ROB_entry(ROB, rs_fp_multi[index].dest_tag)].issue[0] < cycle) & (last_start.get(id(fu_fp_multi)) != cycle):
            fu_exe(fu_fp_multi, results_buffer, ROB, time_fu_fp_multi, cycle, PC, only_new=True)
        # remove ins from rs 
        rs_fp_multi[index].busy = 0

