# config.py
# Reads a test case file (hardware config + initial values + instructions).
# Added for the multi-issue assignment. The original code had everything
# hard-coded in main.py and read only the instructions from code.in.
#
# Example input (case insensitive):
#
#                    # of rs   Cycles in EX   Cycles in Mem   # of FUs
#   Integer adder    4         1                              1
#   FP adder         3         4                              1
#   FP multiplier    2         15                             1
#   Load/store unit  5         1              5               1
#
#   ROB entries = 64
#   Issue width = 2          <- new, 1 to 4, default 1
#   CDBs = 2                 <- optional, default = issue width
#   R1=12, R2=32, F20=3.0
#   Mem[4]=3.0, Mem[8]=2.0
#
#   Ld F2 0(R1)
#   ...

import re

# canonical spelling of each opcode (the rest of the code compares strings)
OPCODES = {
    'ld': 'Ld', 'sd': 'Sd',
    'add': 'Add', 'addi': 'Addi', 'sub': 'Sub',
    'add.d': 'Add.d', 'sub.d': 'Sub.d', 'mult.d': 'Mult.d',
    'bne': 'Bne', 'beq': 'Beq',
}

UNITS = {
    'integer adder': 'int_adder',
    'fp adder': 'fp_adder',
    'fp multiplier': 'fp_multi',
    'load/store unit': 'ld_sd',
}


def parse_number(text):
    if '.' in text:
        return float(text)
    return int(text)


def normalize_instruction(line):
    # "ld f4, 8(r1)" -> "Ld F4 8(R1)"
    tokens = line.replace(',', ' ').split()
    op = OPCODES.get(tokens[0].lower())
    if op is None:
        raise ValueError('unknown instruction: ' + line)
    rest = [t.upper() for t in tokens[1:]]
    return ' '.join([op] + rest)


def default_config():
    return {
        'int_adder': {'rs': 4, 'ex': 1, 'fus': 1},
        'fp_adder': {'rs': 3, 'ex': 4, 'fus': 1},
        'fp_multi': {'rs': 2, 'ex': 15, 'fus': 1},
        'ld_sd': {'rs': 5, 'ex': 1, 'mem': 5, 'fus': 1},
        'rob_entries': 64,
        'issue_width': 1,
        'cdbs': None,          # None = same as issue width
        'reg_int': {},
        'reg_fp': {},
        'memory': {},
        'instructions': [],
    }


def read_config(filename):
    cfg = default_config()
    with open(filename) as f:
        lines = f.read().splitlines()

    for raw in lines:
        line = raw.strip()
        low = line.lower()
        if line == '' or low.startswith('#'):
            continue

        # hardware table rows
        unit = None
        for name in UNITS:
            if low.startswith(name):
                unit = UNITS[name]
                nums = [int(x) for x in low[len(name):].split()]
                break
        if unit is not None:
            if unit == 'ld_sd':
                cfg[unit] = {'rs': nums[0], 'ex': nums[1], 'mem': nums[2], 'fus': nums[3]}
            else:
                cfg[unit] = {'rs': nums[0], 'ex': nums[1], 'fus': nums[2]}
            continue

        m = re.match(r'rob entries\s*=\s*(\d+)', low)
        if m:
            cfg['rob_entries'] = int(m.group(1))
            continue
        m = re.match(r'issue width\s*=\s*(\d+)', low)
        if m:
            cfg['issue_width'] = int(m.group(1))
            continue
        m = re.match(r'cdbs?\s*=\s*(\d+)', low)
        if m:
            cfg['cdbs'] = int(m.group(1))
            continue

        # memory initial values: Mem[4]=3.0, Mem[8]=2.0
        if low.startswith('mem['):
            for addr, val in re.findall(r'mem\[(\d+)\]\s*=\s*(-?[\d.]+)', low):
                cfg['memory'][int(addr)] = parse_number(val)
            continue

        # register initial values: R1=12, R2=32, F20=3.0
        if re.match(r'[rf]\d+\s*=', low):
            for reg, num, val in re.findall(r'([rf])(\d+)\s*=\s*(-?[\d.]+)', low):
                if reg == 'r':
                    cfg['reg_int'][int(num)] = int(float(val))
                else:
                    cfg['reg_fp'][int(num)] = float(val)
            continue

        # anything else is an instruction
        cfg['instructions'].append(normalize_instruction(line))

    if not 1 <= cfg['issue_width'] <= 4:
        raise ValueError('issue width must be between 1 and 4')
    if cfg['cdbs'] is None:
        cfg['cdbs'] = cfg['issue_width']
    return cfg
