# Tomasulo Algorithm with Multi-Issue

Harris Adnan

This is the Tomasulo simulator we were given (Python, single issue), with support added for issuing 1 to 4 instructions per cycle. The report is in `REPORT.md`.

## Folders

- `code/`: the simulator (`main.py` is the entry point)
- `tests/`: test case files and `run_tests.py`, which checks all of them
- `results/`: saved output of every test at issue widths 1 to 4

## How to run

You need Python 3. No extra packages are needed.

```
cd code
python3 main.py ../tests/test0_given_loop.txt
```

The issue width comes from the `Issue width = N` line in the test file (default 1). You can also override it from the command line:

```
python3 main.py ../tests/test0_given_loop.txt --issue-width 4
```

By default there are as many CDBs as the issue width. To change that, add `CDBs = N` to the test file or pass `--cdbs N`.

## Running all the tests

```
cd tests
python3 run_tests.py --summary
```

This runs every test file at widths 1, 2, 3 and 4. For each run it checks that the final registers and memory are correct and that the timing follows the pipeline rules, then prints a cycle-count table.

## Test file format

```
                # of rs     Cycles in EX    Cycles in Mem   # of FUs
Integer adder   4           1                               1
FP adder        3           4                               1
FP multiplier   2           15                              1
Load/store unit 5           1               5               1

ROB entries = 64
Issue width = 2
R1=12, R2=32, F20=3.0
Mem[4]=3.0, Mem[8]=2.0

Ld F2 0(R1)
Mult.d F4 F2 F20
...
```

Instructions can be written with or without commas, in any case (`Ld F4, 8(R1)` and `ld f4 8(r1)` both work).
