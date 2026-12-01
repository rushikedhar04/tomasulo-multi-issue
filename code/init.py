# Based on Qing's init.py (21st May 2017).
# Changes for the multi-issue assignment (Rushi Kedhar Konduru, PSID 2481344):
#   - the namedtuple-class trick is replaced by a small Record class (same fields)
#   - read_input() parses the whole input file: unit table, ROB entries,
#     issue width (1-4, default 1), register/memory initial values, and the
#     program. The original code hard-coded all of these in main.py.
#   - instructions are normalised (case-insensitive, commas allowed)

import re


class Record:
    """Plain mutable record. Fields not set yet read as None."""

    def __init__(self, **kw):
        self.__dict__.update(kw)

    def __getattr__(self, name):  # only called when the field is missing
        return None


'''define data types (same fields as the original code)'''
# reservation station
def rs_entry():
    return Record(busy=0, op=None, tag_1st=None, value_1st=None, valid_1st=0,
                  tag_2nd=None, value_2nd=None, valid_2nd=0, dest_tag=None)

# functional unit (one in-flight operation)
def fu_entry():
    return Record(cycle=0, op=None, value1=None, value2=None, dest_tag=None)

# function result waiting for a CDB
def fu_result(value=None, dest_tag=None):
    return Record(value=value, dest_tag=dest_tag)

# ld/sd queue entry
def ld_sd_entry():
    return Record(ld_sd_tag=None, ready=0, op=None, address=None, data=None,
                  dest_tag=None, immediate=None, reg_tag=None, reg_value=None, valid=0)

# ld/sd address unit
def ld_sd_exe():
    return Record(busy=0, cycle=0, value1=None, value2=None, dest_tag=None)

# ld/sd memory unit
def ld_sd_mem():
    return Record(busy=0, cycle=0, op=None, data=None, address=None, dest_tag=None)

# one common data bus
def cdb():
    return Record(valid=0, value=None, dest_tag=None)

# ROB entry
def ROB_entry():
    return Record(ROB_tag=None, PC=None, value=None, dest_tag=None, kind=None,
                  issue=[], exe=[], mem=[], cdb=[], commit=[])

# program counter
def PC():
    return Record(PC=0, valid=1)

# function: build rs
def build_rs(num):
    return [rs_entry() for _ in range(num)]


'''input file'''
OPS = {'ld': 'Ld', 'sd': 'Sd', 'add': 'Add', 'addi': 'Addi', 'sub': 'Sub',
       'add.d': 'Add.d', 'sub.d': 'Sub.d', 'mult.d': 'Mult.d',
       'bne': 'Bne', 'beq': 'Beq'}

UNITS = {'integer adder': 'int', 'fp adder': 'fp_add',
         'fp multiplier': 'fp_mul', 'load/store unit': 'ldsd'}

# defaults = the hardware used by the original main.py
DEFAULT_CONFIG = {
    'int':    {'rs': 4, 'ex': 1, 'fu': 1},
    'fp_add': {'rs': 3, 'ex': 4, 'fu': 1},
    'fp_mul': {'rs': 2, 'ex': 15, 'fu': 1},
    'ldsd':   {'rs': 5, 'ex': 1, 'mem': 5, 'fu': 1},
    'rob': 64,
    'issue_width': 1,
}


def normalise_instruction(line):
    """'ADD.D f1, F2,f3' -> 'Add.d F1 F2 F3'. Returns None if not an instruction."""
    tokens = line.replace(',', ' ').split()
    if not tokens or tokens[0].lower() not in OPS:
        return None
    op = OPS[tokens[0].lower()]
    args = [t.upper() for t in tokens[1:]]
    expected = 2 if op in ('Ld', 'Sd') else 3
    if len(args) != expected:
        raise ValueError('bad instruction (wrong number of operands): ' + line.strip())
    return ' '.join([op] + args)


def _number(text):
    text = text.strip()
    return float(text) if ('.' in text or 'e' in text.lower()) else int(text)


def read_input(path):
    """Parse an input file in the format given in the assignment handout."""
    cfg = {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULT_CONFIG.items()}
    regs, mem, instructions = {}, {}, []
    with open(path) as f:
        lines = f.read().splitlines()
    for raw in lines:
        # the table header line contains '# of rs'; drop it
        if '# of rs' in raw.lower() or 'cycles in ex' in raw.lower():
            continue
        # '#' or ';' start a comment
        line = re.split(r'[#;]', raw, maxsplit=1)[0].strip()
        if not line:
            continue
        low = line.lower()
        # functional unit table rows
        unit = next((u for u in UNITS if low.startswith(u)), None)
        if unit:
            nums = [int(n) for n in re.findall(r'-?\d+', low[len(unit):])]
            key = UNITS[unit]
            if key == 'ldsd':
                cfg[key].update(dict(zip(['rs', 'ex', 'mem', 'fu'], nums)))
            else:
                cfg[key].update(dict(zip(['rs', 'ex', 'fu'], nums)))
            continue
        m = re.match(r'rob\s*entries\s*=\s*(\d+)', low)
        if m:
            cfg['rob'] = int(m.group(1))
            continue
        m = re.match(r'issue\s*width\s*=\s*(\d+)', low)
        if m:
            cfg['issue_width'] = int(m.group(1))
            continue
        # register / memory initial values, e.g. "R1=10, F2=30.1, Mem[4]=1"
        if '=' in line:
            for item in line.split(','):
                if not item.strip():
                    continue
                name, value = item.split('=')
                name = name.strip().upper()
                m = re.match(r'MEM\[(\d+)\]', name)
                if m:
                    mem[int(m.group(1))] = _number(value)
                elif re.match(r'[RF]\d+$', name):
                    regs[name] = _number(value)
                else:
                    raise ValueError('cannot read initial value: ' + item.strip())
            continue
        ins = normalise_instruction(line)
        if ins is None:
            raise ValueError('cannot read line: ' + raw)
        instructions.append(ins)
    if not 1 <= cfg['issue_width'] <= 4:
        raise ValueError('issue width must be 1 to 4')
    return cfg, regs, mem, instructions


def parse_mem_operand(operand):
    """'8(R1)' -> (8, 'R1')"""
    m = re.match(r'(-?\d+)\((R\d+)\)$', operand)
    if not m:
        raise ValueError('bad memory operand: ' + operand)
    return int(m.group(1)), m.group(2)
