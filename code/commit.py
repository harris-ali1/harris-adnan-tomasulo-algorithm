# Qing
# 29th may 2017
# modified for multi-issue: commit up to issue_width instructions per cycle
'''
1. commit ROB_buffer
2. fetch header into ROB_buffer
'''

# function: print ROB entry
# [multi-issue] rows are collected in a list and printed at the end
# (together with the register and memory values) instead of right away
def format_ROB(entry, instructions):
    item = instructions[entry.PC].ljust(30)
    item += str(entry.issue).ljust(15)
    item += str(entry.exe).ljust(15)
    item += str(entry.mem).ljust(15)
    item += str(entry.cdb).ljust(15)
    item += str(entry.commit)
    return item

# every instruction that leaves the ROB, used to report the total cycle count
retired = []

def print_ROB(entry, instructions, rows=None):
    retired.append(entry)
    if rows is None:
        print(format_ROB(entry, instructions))
    else:
        rows.append(format_ROB(entry, instructions))

# function: modify architectual reg
def modify_arch_reg(entry, reg_int, reg_fp):
    if entry.dest_tag[0] == 'F':
        reg_fp[int(entry.dest_tag[1:])] = entry.value
    elif entry.dest_tag[0] == 'R':
        if int(entry.dest_tag[1:]) != 0:     # R0 is hardwired to 0
            reg_int[int(entry.dest_tag[1:])] = entry.value
    else:
        pass

def is_branch(instructions, entry):
    return instructions[entry.PC].split(' ')[0] in ('Bne', 'Beq')

# function: commit
# [multi-issue] The original committed one instruction per cycle. Now we keep
# committing from the head of the ROB, in order, until issue_width
# instructions have committed or the head isn't ready.
#   - a normal instruction is ready once it has been broadcast on a CDB;
#     its commit cycle is recorded as cycle+1, same as the original code
#   - a branch retires as soon as it has executed (no value to write)
#   - a store "commits" when it starts writing memory (mem.py records that
#     cycle), so here it is just removed from the ROB
# Like the original code, branches and stores leaving the ROB don't use up a
# commit slot, so with issue_width = 1 the timing matches the original.
def commit(ROB, reg_int, reg_fp, cycle, instructions, issue_width=1, rows=None):
    committed = 0
    while (len(ROB) > 0) and (committed < issue_width):
        head = ROB[0]
        if is_branch(instructions, head):
            if len(head.exe) != 0:      # branch resolved
                entry = ROB.popleft()
                print_ROB(entry, instructions, rows)
                continue
            break
        if len(head.cdb) != 0:          # broadcasted instruction
            head.commit.append(cycle+1)
            entry = ROB.popleft()
            modify_arch_reg(entry, reg_int, reg_fp)
            print_ROB(entry, instructions, rows)
            committed += 1
        elif len(head.commit) != 0:     # Sd that already went to memory
            entry = ROB.popleft()
            print_ROB(entry, instructions, rows)
        else:
            break
