---
title: "Assignment: Tomasulo Algorithm Implementation (Multi-Issue)"
---

**Name:** Rushi Kedhar Konduru  
**PeopleSoft ID:** 2481344  
**GitHub repository:** https://github.com/rushikedhar04/tomasulo-multi-issue

## 1. Summary

I started from the given Python Tomasulo simulator (single issue, with ROB, RAT,
reservation stations and a load/store queue) and added in-order **multi-issue with an
issue width of 1 to 4**, read from the input file.

What I added:

1. **Multi-issue.** Up to W instructions issue per cycle, in program order.
2. **Multiple write-backs.** There are W CDBs, so up to W results broadcast per cycle.
3. **Multiple commits.** Up to W instructions commit per cycle, in order.
4. **Input file.** The simulator now reads everything from the input file in the handout
   format: the unit table, ROB entries, issue width, initial register and memory values,
   and the program. Before this, all of it was hard-coded in `main.py`.
5. **Output.** It prints the format the handout asks for: the instruction status table,
   register values, and non-zero memory values.
6. **Bug fixes.** I fixed bugs in the starter code that gave wrong results or impossible
   timing (Section 3.6). Most of them only show up with multi-issue.
7. **Tests.** I wrote 11 test files, a test runner, and a random stress test.

**What works:** every test passes at every issue width (1 to 4). The final registers and
memory always match a simple in-order reference interpreter. With width 1, the simulator
gives exactly the same cycle-by-cycle timing as the original code on the original test
case. 1000 random programs on random hardware configurations, each run at all 4 widths,
also match the reference.

**Limitations:** see Section 6. The main one: branches are not predicted. Fetch stops
after a branch until the branch resolves in EX, as in the original code.

## 2. How to run

```
cd code
python3 main.py ../tests/t03_independent_mixed.txt                  # width from the file
python3 main.py ../tests/t03_independent_mixed.txt --issue-width 1  # override (1-4)
python3 ../tests/run_tests.py                                       # all tests, all widths
```

## 3. Code changes

The file layout is the same as the starter code. Every file I changed lists its changes
in a comment at the top.

### 3.1 Issue: up to W instructions per cycle (`issue.py`)

The original `issue()` fetched exactly one instruction. I moved that body into
`issue_one()` and call it in a loop:

```python
# Initial version
def issue(cycle, PC, instructions, ROB, size_ROB, rs_int_adder, rs_fp_adder,
          rs_fp_multi, ld_sd_queue, size_ld_sd_queue, rat_int, rat_fp):
    # fetch 1 instruction
    ins = instructions[PC.PC]
    ...

# My version
def issue(state, cycle):
    issued = 0
    while (issued < state.issue_width and state.PC.valid == 1
           and state.PC.PC < len(state.instructions)):
        result = issue_one(state, cycle)   # the original body, for one instruction
        if result == 'stall':              # ROB / RS / LSQ full -> stop (in order)
            break
        issued += 1
        if result == 'branch':             # fetch waits for the branch
            break
```

Three rules keep issue correct:

- **In order.** If one instruction cannot issue because its ROB, RS or load/store
  queue entry is not free, the instructions after it wait too, even if they could go.
- **Dependences inside one issue group.** Each instruction in the group reads the RAT
  and then renames its own destination before the next one is issued. So a later
  instruction in the same cycle sees the ROB tag of an earlier one. This handles RAW,
  WAR and WAW hazards inside the group. Test 6 checks this.
- **Branches end the group.** After a branch, fetch stops until the branch resolves.

Other changes in `issue.py`: I added `Beq` (only `Bne` existed). R0 is never renamed,
because it is hardwired to 0. Ld/Sd operands are parsed with a regex. The original
sliced fixed character positions, so it broke for registers like R10 and for some
offsets.

### 3.2 Write-back: W common data buses (`wb.py`)

`cdb` is now a list of `W` buses. Each cycle, every bus that was loaded last cycle
broadcasts its result. Then the free buses take the oldest waiting results from
`results_buffer`.

```python
def wb(state, cycle):
    for bus in state.cdbs:                      # broadcast
        if bus.valid == 1:
            broadcast(bus, state, cycle)
            bus.valid = 0
    for bus in state.cdbs:                      # load waiting results
        if bus.valid == 0 and len(state.results_buffer) > 0:
            result = state.results_buffer.popleft()
            bus.valid, bus.value, bus.dest_tag = 1, result.value, result.dest_tag
```

### 3.3 Commit: up to W per cycle (`commit.py`)

Commit retires instructions from the head of the ROB, in order. Up to W register-writing
instructions can commit per cycle. As in the original code, stores and branches do not
use a commit slot. A store commits when it starts writing memory, and a branch leaves once
it is resolved. Both still leave strictly in order. Branches now also get a commit cycle
in the output (the original printed `[]`).

### 3.4 Execution units (`exe.py`)

- The "# of FUs" column is used: each unit type can start up to that many operations
  per cycle.
- The **integer adder is unpipelined**, as the handout says, so each integer adder holds
  one operation from start to end. The FP adder and FP multiplier are pipelined.
- When several instructions are ready, the oldest goes first.

### 3.5 Input and output (`init.py`, `main.py`)

`read_input()` reads the handout's format. Text is case insensitive, commas are
optional, and `#` starts a comment. The output is the status table, the 32 R and 32 F
register values, the non-zero memory values, and a one-line summary with cycles and IPC.
`--issue-width N` overrides the width in the file, so one test file can be run at every
width.

### 3.6 Bugs fixed in the starter code

| Where | Bug in the original | Effect | Fix |
|---|---|---|---|
| `wb.py` | The broadcast always wrote the value into the RAT. | It erased a newer rename of the same register (WAW), so later instructions could read an old value. This is much more common with multi-issue. | Clear the RAT only if it still holds this ROB tag. |
| `main.py` | The loop stopped when the ROB was empty. | A store leaves the ROB when it starts writing memory, so the last store's write was lost. The original test lost `Mem[32]` at width 2. | Also wait for the memory unit and for any instructions left to fetch. |
| `exe.py` | A newly dispatched instruction was started by calling `fu_exe()` again. | Every operation already in that unit advanced twice in one cycle. | Start only the new entry. |
| `exe.py` | A unit could start two operations in the same cycle. | Two starts in one cycle on one unit. | Limit starts to "# of FUs" per cycle. Integer adder and address unit are unpipelined. |
| `mem.py` | `check_if_sd_committable` was used without `()`, so the check was always true. The function also read a field that does not exist. | A store could write memory before older instructions committed. | A store writes memory only when it is the oldest ROB entry. |
| `mem.py` | The forwarding loop reused the variable `index` for the ROB position. | The loop over the queue broke. | Use separate variables. |
| `mem.py` | Store-to-load forwarding could happen in the same cycle as the load's address calculation. | MEM in the same cycle as EX. | Forward from the next cycle (in the MEM stage). |
| `mem.py` | The load check read the data field of entry 0 instead of the load. | Loads could be blocked for no reason. | Check the load itself. Forwarding also now finds the nearest store with the same address. |
| `issue.py` | Ld/Sd registers were cut out by fixed string positions. | R10 to R31 broke. | Regex parse. |

## 4. Test cases

All test files are in `tests/`. Each one is run at W = 1, 2, 3 and 4.

| Test | What it checks |
|---|---|
| t01_original | The test case that came with the code (loop with `Bne`). |
| t02_handout_sample | The handout's sample input and hardware. I added R3=20, because with R3=0 the sample's `Bne R2, R3, -3` loops forever. |
| t03_independent_mixed | 12 independent instructions over all unit types (high ILP). |
| t04_independent_int_4fu | 12 independent integer instructions, 4 integer adders. Only the issue width limits speed. |
| t05_raw_chain | A chain of true dependences. Wider issue should not help. |
| t06_renaming_same_group | RAW, WAR and WAW hazards between instructions issued in the same cycle. |
| t07_memory_forwarding | Stores and loads to the same and different addresses, forwarding. |
| t08_loop_branches | A Bne loop summing 4 array elements, then a taken Beq that skips one instruction. |
| t09_structural_stalls | ROB of 4 and 1 RS per unit, so issue keeps stalling on full structures. |
| t10_r0_and_negatives | Writes to R0 ignored, negative numbers, Sub, mixed-case input. |
| t11_slow_int_unpipelined | 3-cycle unpipelined integer adder with 2 units. |

**How correctness is checked (`tests/run_tests.py`).** For every test and every width:

1. The final registers and memory must equal a simple in-order interpreter of the same
   program, and the number of committed instructions must match.
2. Pipeline rules must hold for every instruction:
   - issue in program order, at most W per cycle
   - EX starts after issue and lasts exactly the unit's latency
   - MEM after EX, WB after MEM or EX, commit after WB, in program order
   - at most W CDB broadcasts and W register commits per cycle
   - unit limits are respected (unpipelined integer adder, single address unit, single memory port)
3. With W = 1, t01 must give exactly the same timing as the unchanged starter code
   (kept in `original_code/`). It does: all 15 rows match.

I also ran `tests/fuzz.py`, which makes 1000 random programs and random hardware
configurations and runs each at all 4 widths: **all 4000 runs are correct.**

## 5. Results under different issue widths

Total cycles (until the last instruction commits or the last store finishes writing):

| Test | Instr. | W=1 | W=2 | W=3 | W=4 | Speedup W=4 |
|---|---:|---:|---:|---:|---:|---:|
| t01_original | 15 | 39 | 35 | 35 | 35 | 1.11x |
| t02_handout_sample | 3 | 9 | 8 | 8 | 8 | 1.12x |
| t03_independent_mixed | 12 | 20 | 13 | 11 | 10 | 2.00x |
| t04_independent_int_4fu | 12 | 15 | 9 | 7 | 6 | 2.50x |
| t05_raw_chain | 6 | 30 | 30 | 30 | 30 | 1.00x |
| t06_renaming_same_group | 9 | 23 | 20 | 19 | 19 | 1.21x |
| t07_memory_forwarding | 8 | 37 | 37 | 37 | 37 | 1.00x |
| t08_loop_branches | 19 | 33 | 29 | 25 | 25 | 1.32x |
| t09_structural_stalls | 9 | 29 | 29 | 29 | 29 | 1.00x |
| t10_r0_and_negatives | 6 | 14 | 12 | 11 | 11 | 1.27x |
| t11_slow_int_unpipelined | 8 | 15 | 12 | 12 | 12 | 1.25x |

![IPC of each test at issue width 1-4](results/ipc_by_width.png)

**What the numbers show:**

- **Wide issue helps when there is independent work.** In t04, IPC goes from 0.80 to
  2.00, because there are enough integer adders. In t03, IPC goes from 0.60 to 1.20.
  t03 can't reach W because the integer, FP add, FP multiply and address units are one
  of each.
- **It does not help a dependence chain.** In t05, every instruction waits for the one
  before it, so all widths take 30 cycles.
- **Other bottlenecks cap it.** t07 is limited by the single memory port and by the
  dependences through memory. t09 is limited by its 4-entry ROB.
- **Branches cap it.** In t01 and t08, fetch stops at each branch, so each group is at
  most one loop body. W = 3 and W = 4 give the same result in t08.

**Example: t03 at W = 1 and W = 4** (first 6 instructions):

```
W=1                   ISSUE  EX    MEM   WB  COMMIT  |  W=4  ISSUE  EX    MEM   WB  COMMIT
Addi R3 R0 1          1      2     -     3   4       |       1      2     -     3   4
Add.d F5 F1 F2        2      3-5   -     6   7       |       1      2-4   -     5   6
Mult.d F6 F3 F4       3      4-8   -     9   10      |       1      2-6   -     7   8
Ld F7 0(R1)           4      5     6-7   8   11      |       1      2     3-4   5   8
Addi R4 R0 2          5      6     -     7   12      |       2      3     -     4   8
Sub.d F8 F4 F1        6      7-9   -     10  13      |       2      3-5   -     6   8
```

At W = 4, four instructions issue in cycle 1, and four commit together in cycle 8.

**Example: t06 at W = 4** (hazards inside one issue group):

```
                        ISSUE   EX        MEM       WB      COMMIT
Addi R1 R0 5            1       2         -         3       4
Addi R2 R1 1            1       4         -         5       6      <- waits for R1 = 5 (RAW)
Add R4 R1 R0            1       4         -         5       6      <- reads the OLD R1 (5)
Addi R1 R0 7            1       2         -         3       6      <- new R1 (WAW), same cycle
Add R3 R1 R2            2       6         -         7       8      <- reads the new R1 = 7
```

The final values are R1 = 7, R2 = 6, R3 = 13, R4 = 5, which are correct. Before my RAT
fix, the broadcast of the first `Addi R1` would have overwritten the RAT entry of the
second one.

The full output for every test and width (status table, registers, memory) is in
`results/`.

## 6. What does not work / limitations

- **No branch prediction.** The handout describes a 1-bit predictor and an 8-entry BTB,
  but the starter code does not have them: its README says "doesn't include branch
  prediction", and it stalls fetch after a branch. I kept that. So there is no
  speculation and no misprediction recovery. A branch always ends the issue group, and
  fetch restarts the cycle after the branch resolves.
- **CDBs and commit width equal the issue width.** They are not separate settings.
- **Stores and branches don't use a commit slot.** I kept this from the original code.
  Only register-writing instructions count toward the W commits per cycle.
- **One load/store address unit and one memory port**, as in the handout. The "# of FUs"
  value for the load/store unit is read but not used.
- **Memory is 256 bytes.** An address outside 0..255 stops the simulator with an error.

## 7. Code used

The starting point is the given Tomasulo Python code (Qing, 2017), kept unchanged in
`original_code/`. Everything else in `code/` and `tests/` is my own change to it.
