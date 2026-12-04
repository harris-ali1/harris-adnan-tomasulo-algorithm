# Qing
# 21st May 2017
# modified for multi-issue (issue width 1-4)
#
# usage:  python main.py <test case file> [--issue-width N] [--cdbs N]
#   e.g.  python main.py ../tests/test0_given_loop.txt
#         python main.py ../tests/test0_given_loop.txt --issue-width 4
# --issue-width overrides the "Issue width = N" line in the file.

import sys
from copy import deepcopy
from collections import deque, namedtuple
from init import read_instruction, build_rs, ld_sd_entry, ld_sd_exe, ld_sd_mem, cdb, ROB_entry, PC
from print_status import ps, pss
from issue import issue, check_rs_space
from exe import exe
from mem import mem
from wb import wb
from commit import commit
from config import read_config

'''read command line'''
args = sys.argv[1:]
input_file = '../tests/test0_given_loop.txt'
width_override = None
cdb_override = None
i = 0
while i < len(args):
    if args[i] == '--issue-width':
        width_override = int(args[i+1]); i += 2
    elif args[i] == '--cdbs':
        cdb_override = int(args[i+1]); i += 2
    else:
        input_file = args[i]; i += 1

'''initialize'''
cfg = read_config(input_file)
if width_override is not None:
    cfg['issue_width'] = width_override
    if cdb_override is None:
        cfg['cdbs'] = width_override
if cdb_override is not None:
    cfg['cdbs'] = cdb_override
if not 1 <= cfg['issue_width'] <= 4:
    print('issue width must be between 1 and 4')
    sys.exit(1)
issue_width = cfg['issue_width']

# read instructions into a list
instructions = cfg['instructions']
'''initialize regs, RAT, memory'''
# integer REG
reg_int = []
for i in range(32):
    reg_int.extend([0])
for r, v in cfg['reg_int'].items():
    if r != 0:              # R0 is hardwired to 0
        reg_int[r] = v
rat_int = deepcopy(reg_int)
# fp REG
reg_fp = []
for i in range(32):
    reg_fp.extend([0])
for r, v in cfg['reg_fp'].items():
    reg_fp[r] = v
rat_fp = deepcopy(reg_fp)
# memory (256 bytes, byte addressed)
memory = []
for i in range(256):
    memory.extend([0])
for a, v in cfg['memory'].items():
    memory[a] = v
'''intialize reservation stations'''
size_rs_int_adder = cfg['int_adder']['rs']
rs_int_adder = build_rs(size_rs_int_adder)
size_rs_fp_adder = cfg['fp_adder']['rs']
rs_fp_adder = build_rs(size_rs_fp_adder)
size_rs_fp_multi = cfg['fp_multi']['rs']
rs_fp_multi = build_rs(size_rs_fp_multi)
'''initilize function unit'''
fu_int_adder = deque()
time_fu_int_adder = cfg['int_adder']['ex']
fu_fp_adder = deque()
time_fu_fp_adder = cfg['fp_adder']['ex']
fu_fp_multi = deque()
time_fu_fp_multi = cfg['fp_multi']['ex']
'''initialize load/store queue'''
ld_sd_queue = deque()
size_ld_sd_queue = cfg['ld_sd']['rs']
ld_sd_exe = ld_sd_exe()
ld_sd_exe.busy = 0
time_ld_sd_exe = cfg['ld_sd']['ex']
ld_sd_mem = ld_sd_mem()
ld_sd_mem.busy = 0
time_ld_sd_mem = cfg['ld_sd']['mem']
'''initialize ROB'''
ROB = deque()
size_ROB = cfg['rob_entries']
'''initialize CDBs'''
# [multi-issue] one CDB per result written back per cycle
results_buffer = deque()
cdbs = []
for _ in range(cfg['cdbs']):
    c = cdb()
    c.valid = 0
    cdbs.append(c)
"""issue first instruction"""
# instruction pointer
PC = PC()
PC.PC = 0
PC.valid = 1
cycle = 1
rows = []

print('Input: ' + input_file)
print('Issue width = %d, CDBs = %d, ROB entries = %d' % (issue_width, cfg['cdbs'], size_ROB))
print('')

# print title
item = ''.ljust(30)
item += 'ISSUE'.ljust(15)
item += 'EXE'.ljust(15)
item += 'MEM'.ljust(15)
item += 'WB'.ljust(15)
item += 'COMMIT'.ljust(15)
print (item)

# main
# [multi-issue] the original loop stopped as soon as the ROB was empty. A
# store leaves the ROB when it STARTS writing memory, so if a store was the
# last thing to finish, the run ended before the write happened and memory
# was wrong. Multi-issue finishes everything else sooner, so this showed up
# right away. Now we also wait for the memory unit and the ld/sd queue, and
# keep going while there are instructions left to issue.
MAX_CYCLES = 100000
while (len(ROB)>0) | (PC.PC < len(instructions)) | (ld_sd_mem.busy==1) | (len(ld_sd_queue)>0):

    '''ISSUE stage'''
    if (PC.PC<len(instructions))&(PC.valid==1):
        issue(cycle, PC, instructions, ROB, size_ROB,
                rs_int_adder,
                rs_fp_adder,
                rs_fp_multi,
                ld_sd_queue, size_ld_sd_queue,
                rat_int, rat_fp, issue_width)

    '''EXE stage'''
    exe(fu_int_adder, time_fu_int_adder,
        fu_fp_adder, time_fu_fp_adder,
        fu_fp_multi, time_fu_fp_multi, results_buffer,
        rs_int_adder, rs_fp_adder, rs_fp_multi,
        ld_sd_exe, time_ld_sd_exe, ld_sd_queue,
        cycle, ROB, PC)

    '''MEM stage'''
    mem(ld_sd_queue, ld_sd_mem, time_ld_sd_mem, results_buffer,
        memory, ROB, cycle)

    '''CDB stage'''
    wb(cdbs, rat_int, rat_fp,
        rs_int_adder, rs_fp_adder, rs_fp_multi,
        ld_sd_queue, ROB, cycle,
        results_buffer)

    '''COMMIT stage'''
    commit(ROB, reg_int, reg_fp, cycle, instructions, issue_width, rows)

    # cycle number
    cycle +=1
    if cycle > MAX_CYCLES:
        print('stopped after %d cycles (deadlock?)' % MAX_CYCLES)
        break

'''print results'''
for r in rows:
    print(r)

def fmt(v):
    if isinstance(v, float):
        return ('%.4f' % v).rstrip('0').rstrip('.') if v != int(v) else '%.1f' % v
    return str(v)

print('')
print('REGISTER VALUES')
for prefix, regs in (('R', reg_int), ('F', reg_fp)):
    for start in range(0, 32, 8):
        print(''.ljust(8) + ''.join((prefix + str(n)).ljust(10) for n in range(start, start+8)))
        print('value:'.ljust(8) + ''.join(fmt(regs[n]).ljust(10) for n in range(start, start+8)))
print('')
print('NON-ZERO MEMORY VALUES')
print('Addresses'.ljust(12) + 'Values')
for a in range(len(memory)):
    if memory[a] != 0:
        print(str(a).ljust(12) + fmt(memory[a]))
print('')
# total cycles = the last cycle that shows up anywhere in the table
from commit import retired
total = 0
for e in retired:
    for stage in (e.issue, e.exe, e.mem, e.cdb, e.commit):
        if len(stage) > 0:
            total = max(total, max(stage))
print('Total cycles: %d' % total)
