# Tomasulo Algorithm with Multi-Issue (1-4)

Assignment: Tomasulo Algorithm Implementation. Rushi Kedhar Konduru (PSID 2481344).

This repo extends the given Python Tomasulo simulator (ROB, RAT, reservation stations,
load/store queue, memory disambiguation) so it can **issue, write back and commit
1 to 4 instructions per cycle, in order**. The issue width is read from the input file.

See **[REPORT.pdf](REPORT.pdf)** (or [REPORT.md](REPORT.md)) for what I changed and the results.

## How to run

Needs Python 3 (no extra packages; matplotlib only for the chart).

```bash
cd code
python3 main.py ../tests/t02_handout_sample.txt                 # uses "Issue width" from the file
python3 main.py ../tests/t03_independent_mixed.txt --issue-width 1   # override the width (1-4)
```

Run all tests (11 test files x 4 widths, plus a check against the original code):

```bash
python3 tests/run_tests.py      # -> ALL TESTS PASSED
python3 tests/fuzz.py 1000      # 1000 random programs x 4 widths vs a reference interpreter
python3 tests/plot_results.py   # -> results/ipc_by_width.png
```

## Input file format

Same as the handout. Text is case insensitive and commas are optional.

```
                  # of rs   Cycles in EX   Cycles in Mem   # of FUs
Integer adder        2          1                              1
FP adder             3          3                              1
FP multiplier        2          20                             1
Load/store unit      3          1               4              1

ROB entries = 128
Issue width = 2
R1=10, R2=20, F2=30.1
Mem[4]=1, Mem[8]=2, Mem[12]=3.4

Add.d F1, F2, F3
Ld F4, 8(R1)
Bne R2, R3, -3
```

- `Issue width` is 1 to 4 (default 1). The simulator has the same number of CDBs and
  commits per cycle.
- Branch offsets count instructions: target = PC + 4 + offset<<2, as in the handout.
- Lines starting with `#` are comments.

## Output

Instruction status table (ISSUE, EX, MEM, WB, COMMIT cycles), register values,
non-zero memory values, and a one-line summary (cycles and IPC). Saved outputs
for every test and width are in `results/`.

## Repo layout

```
code/            the simulator (main.py, init.py, issue.py, exe.py, mem.py, wb.py, commit.py)
tests/           t01..t11 test input files, run_tests.py, fuzz.py, plot_results.py
results/         output of every test at W=1..4, test summary, IPC chart
original_code/   the starter code, unchanged (used to check that W=1 gives the same timing)
REPORT.md/.pdf   report
```

Original simulator by Qing (2017). Every file I changed lists the changes at the top.
