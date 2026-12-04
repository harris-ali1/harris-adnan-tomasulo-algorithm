# Tomasulo Algorithm Assignment Report: Multi-Issue

Harris Adnan

## 1. What I added

I started from the given Python Tomasulo simulator, which issues, writes back and commits one instruction per cycle. I added support for an issue width of 1 to 4 (default 1). Every change in the code is marked with a `[multi-issue]` comment.

### 1.1 Multi-issue

**Issue (`issue.py`).** I split the old `issue()` into `issue_one()`, which is the original code for one instruction and now returns whether it issued, and a new `issue()` that calls it up to `issue_width` times per cycle. Instructions still issue in program order, so the loop stops early if:
- the next instruction can't issue because the ROB, its reservation station or the load/store queue is full (nothing after it can issue either)
- a branch was just issued (the original code stops fetching until the branch resolves in EX, and I kept that)
- there are no instructions left

Each instruction in the group reads the RAT after the previous one updated it. So if two instructions issued in the same cycle depend on each other, the second one correctly waits on the first one's ROB tag.

**Write-back (`wb.py`).** There used to be one CDB object. Now there's a list of CDBs, and each cycle every loaded CDB broadcasts and then up to that many new results get loaded from the results buffer. By default the number of CDBs equals the issue width, since otherwise the machine can issue 4 per cycle but only write back 1. It can be set separately with `CDBs = N` in the test file or `--cdbs N`.

**Commit (`commit.py`).** Commit now keeps committing from the head of the ROB, in order, until `issue_width` instructions have committed or the head isn't ready. I kept the original rules for when something can commit. A normal instruction commits after it's been broadcast, and its commit cycle is recorded as the next cycle like before. A branch leaves the ROB once it has executed. A store "commits" when it starts writing memory. Like in the original, branches and stores leaving the ROB don't use a commit slot, so width 1 gives exactly the same timing as the original code.

### 1.2 Input and output

- **Input (`config.py`, new).** The original code had the whole hardware configuration hard-coded in `main.py` and only read the instructions from `code.in`. I added a parser for the input format from the handout: the hardware table, `ROB entries`, the new `Issue width` line, initial register and memory values, then the instructions. Opcodes are case insensitive and commas are optional.
- **Output (`main.py`).** Besides the timing table, it now prints all register values, the non-zero memory values and the total number of cycles, like the handout asks.
- I also added Beq (it's in the ISA but the original only handled Bne) and made R0 always 0.

### 1.3 Bugs I had to fix

Several existing bugs either broke multi-issue or became much more likely with it.

1. **Two starts per cycle in one unit (`exe.py`).** When an instruction was already waiting in a reservation station, the code moved it into the unit and called `fu_exe()` a second time in the same cycle. That second call advanced every instruction already in the pipelined unit by an extra cycle, and it could start a second instruction in a unit that had already started one that cycle. With width 3 and 4 I saw two loads computing their address in the same cycle and two `Addi`s starting together in the single integer adder. Now the second call only advances the new instruction, and a unit can't start two instructions in one cycle. The address unit got the same fix.
2. **Integer adder pipelining (`exe.py`).** The handout says the integer adder is not pipelined, but the code pipelined it. I made it wait until it's empty. With the default 1-cycle latency this doesn't change anything.
3. **RAT overwritten by older results (`wb.py`).** On a broadcast, the code always wrote the value into the RAT. If a younger instruction had already renamed the same register, that newer mapping was lost and later instructions read the wrong value. Now the RAT is only updated if it still points to the broadcasting ROB entry. With more instructions in flight this happens a lot more.
4. **Stores could write memory too early (`mem.py`).** The code had `if (check_if_sd_committable):` without calling the function, so the check was always true. A store could write memory before older instructions committed. I replaced it with `sd_can_commit()`, which only lets the store go when every older instruction in the ROB is done. In the same function, a load was checking `ld_sd_queue[0].data` instead of its own entry, which I also fixed.
5. **Simulation ending before the last store (`main.py`).** The main loop stopped when the ROB was empty, but a store leaves the ROB when it starts writing memory, which takes several cycles. If a store was the last thing to finish, the program ended before memory was updated. This showed up right away with multi-issue (the given test case gave Mem[32]=4.0 instead of 7.0 at width 2 and up), and in my memory and branch tests even at width 1. The loop now also waits for the memory unit and the load/store queue.
6. **Small things.**
   - Load/store tags were picked from a Python set, whose order changes between runs.
   - `offset(Rn)` parsing only worked for R0–R9.

## 2. How I tested it

I wrote 6 test cases in addition to the given one (all in `tests/`):

| Test | What it checks |
|---|---|
| test0_given_loop | The test case we were given (loop with Ld/Mult/Add/Sd and Bne) |
| test1_independent | 12 independent int and FP instructions, best case for multi-issue |
| test2_dependency_chain | Every instruction depends on the one before it, worst case |
| test3_same_group_renaming | Dependencies and the same register renamed twice inside one issue group |
| test4_memory | Store-to-load forwarding, loads bypassing stores to different addresses, three stores |
| test5_branch_loop | A 4-iteration loop with Ld/Add.d/Sd, plus a Bne and a taken Beq |
| test6_structural | 1 reservation station per unit and only 4 ROB entries, so issue keeps stalling |

`tests/run_tests.py` runs every test at widths 1, 2, 3 and 4 (28 runs) and checks two things.

1. **The final registers and memory are correct.** I wrote a simple interpreter that runs the program one instruction at a time with no pipeline. The simulator's final registers and memory have to match it exactly at every width.
2. **The timing table follows the rules:**
   - at most W instructions issue per cycle, in program order
   - at most W instructions commit per cycle, in program order
   - no more write-backs per cycle than there are CDBs
   - each unit starts at most one instruction per cycle
   - memory accesses never overlap (single-ported memory)
   - every instruction goes issue < EX < WB < commit

All 28 runs pass. I also checked that width 1 on the given test case prints exactly the same table as the original code.

## 3. Results

Total cycles for each test at each issue width:

| Test | W=1 | W=2 | W=3 | W=4 | Speedup (W=4 vs W=1) |
|---|---|---|---|---|---|
| test0_given_loop | 39 | 35 | 35 | 35 | 1.11x |
| test1_independent | 24 | 18 | 16 | 15 | 1.60x |
| test2_dependency_chain | 29 | 27 | 26 | 26 | 1.12x |
| test3_same_group_renaming | 21 | 18 | 17 | 17 | 1.24x |
| test4_memory | 24 | 24 | 24 | 24 | 1.00x |
| test5_branch_loop | 41 | 38 | 38 | 38 | 1.08x |
| test6_structural | 23 | 21 | 21 | 21 | 1.10x |

The final register and memory values are the same at every width (they're in the files in `results/`). For example, the given test always ends with F2=1.0, F4=3.0, F6=7.0, F20=2.0, R2=20 and Mem[32]=7.0.

What I noticed:

- **Independent instructions benefit the most (test1, 1.60x),** since there's nothing stopping them from issuing together. It still doesn't reach 4x because there's only one of each unit and 4 instructions can't all start in the same unit in one cycle.
- **Dependency chains barely improve (test2).** Instructions issue earlier, but each one still has to wait for the result before it.
- **Memory-heavy code doesn't improve at all (test4).** Memory is single-ported and stores write at commit, so the three stores take 4 cycles each, one after another, no matter how fast things issue.
- **Branches limit it (test0, test5).** There's no branch prediction, so issue stops at every branch until it resolves. Each loop iteration is only 3 instructions, so widths above 2 don't help.
- **A small machine limits it (test6).** With 1 RS per unit and 4 ROB entries, issue stalls on structural hazards no matter the width.
- **Width 2 gets most of the benefit** on everything except the fully independent test.

### Given test case at each width

**Width 1** (same as the original code):

```
                              ISSUE          EXE            MEM            WB             COMMIT
Ld F2 0(R1)                   [1]            [2, 2]         [3, 7]         [9]            [10]
Mult.d F4 F2 F20              [2]            [10, 24]       []             [25]           [26]
Ld F6 0(R2)                   [3]            [4, 4]         [8, 12]        [14]           [27]
Add.d F6 F4 F6                [4]            [26, 29]       []             [30]           [31]
Sd F6 0(R2)                   [5]            [6, 6]         [32, 36]       []             [32]
Addi R1 R1 -4                 [6]            [7, 7]         []             [8]            [33]
Addi R2 R2 -4                 [7]            [8, 8]         []             [10]           [34]
Bne R1 R0 -12                 [8]            [9, 9]         []             []             []
Addi R1 R1 -4                 [10]           [11, 11]       []             [12]           [35]
Addi R2 R2 -4                 [11]           [12, 12]       []             [13]           [36]
Bne R1 R0 -12                 [12]           [13, 13]       []             []             []
Addi R1 R1 -4                 [14]           [15, 15]       []             [16]           [37]
Addi R2 R2 -4                 [15]           [16, 16]       []             [17]           [38]
Bne R1 R0 -12                 [16]           [17, 17]       []             []             []
Add.d F20 F2 F2               [18]           [19, 22]       []             [23]           [39]
Total cycles: 39
```

**Width 2:**

```
                              ISSUE          EXE            MEM            WB             COMMIT
Ld F2 0(R1)                   [1]            [2, 2]         [3, 7]         [8]            [9]
Mult.d F4 F2 F20              [1]            [9, 23]        []             [24]           [25]
Ld F6 0(R2)                   [2]            [3, 3]         [8, 12]        [13]           [25]
Add.d F6 F4 F6                [2]            [25, 28]       []             [29]           [30]
Sd F6 0(R2)                   [3]            [4, 4]         [31, 35]       []             [31]
Addi R1 R1 -4                 [3]            [4, 4]         []             [5]            [32]
Addi R2 R2 -4                 [4]            [5, 5]         []             [6]            [32]
Bne R1 R0 -12                 [4]            [6, 6]         []             []             []
Addi R1 R1 -4                 [7]            [8, 8]         []             [9]            [33]
Addi R2 R2 -4                 [7]            [9, 9]         []             [10]           [33]
Bne R1 R0 -12                 [8]            [10, 10]       []             []             []
Addi R1 R1 -4                 [11]           [12, 12]       []             [13]           [34]
Addi R2 R2 -4                 [11]           [13, 13]       []             [14]           [34]
Bne R1 R0 -12                 [12]           [14, 14]       []             []             []
Add.d F20 F2 F2               [15]           [16, 19]       []             [20]           [35]
Total cycles: 35
```

**Width 3:**

```
                              ISSUE          EXE            MEM            WB             COMMIT
Ld F2 0(R1)                   [1]            [2, 2]         [3, 7]         [8]            [9]
Mult.d F4 F2 F20              [1]            [9, 23]        []             [24]           [25]
Ld F6 0(R2)                   [1]            [3, 3]         [8, 12]        [13]           [25]
Add.d F6 F4 F6                [2]            [25, 28]       []             [29]           [30]
Sd F6 0(R2)                   [2]            [4, 4]         [31, 35]       []             [31]
Addi R1 R1 -4                 [2]            [3, 3]         []             [4]            [32]
Addi R2 R2 -4                 [3]            [4, 4]         []             [5]            [32]
Bne R1 R0 -12                 [3]            [5, 5]         []             []             []
Addi R1 R1 -4                 [6]            [7, 7]         []             [8]            [32]
Addi R2 R2 -4                 [6]            [8, 8]         []             [9]            [33]
Bne R1 R0 -12                 [6]            [9, 9]         []             []             []
Addi R1 R1 -4                 [10]           [11, 11]       []             [12]           [33]
Addi R2 R2 -4                 [10]           [12, 12]       []             [13]           [33]
Bne R1 R0 -12                 [10]           [13, 13]       []             []             []
Add.d F20 F2 F2               [14]           [15, 18]       []             [19]           [34]
Total cycles: 35
```

**Width 4:**

```
                              ISSUE          EXE            MEM            WB             COMMIT
Ld F2 0(R1)                   [1]            [2, 2]         [3, 7]         [8]            [9]
Mult.d F4 F2 F20              [1]            [9, 23]        []             [24]           [25]
Ld F6 0(R2)                   [1]            [3, 3]         [8, 12]        [13]           [25]
Add.d F6 F4 F6                [1]            [25, 28]       []             [29]           [30]
Sd F6 0(R2)                   [2]            [4, 4]         [31, 35]       []             [31]
Addi R1 R1 -4                 [2]            [3, 3]         []             [4]            [32]
Addi R2 R2 -4                 [2]            [4, 4]         []             [5]            [32]
Bne R1 R0 -12                 [2]            [5, 5]         []             []             []
Addi R1 R1 -4                 [6]            [7, 7]         []             [8]            [32]
Addi R2 R2 -4                 [6]            [8, 8]         []             [9]            [32]
Bne R1 R0 -12                 [6]            [9, 9]         []             []             []
Addi R1 R1 -4                 [10]           [11, 11]       []             [12]           [33]
Addi R2 R2 -4                 [10]           [12, 12]       []             [13]           [33]
Bne R1 R0 -12                 [10]           [13, 13]       []             []             []
Add.d F20 F2 F2               [14]           [15, 18]       []             [19]           [33]
Total cycles: 35
```

Two things to notice in these tables:
- **Issue groups.** Up to W instructions share an issue cycle, and the group always stops right after a Bne.
- **One start per unit.** At widths 3 and 4, `Ld F2` and `Ld F6` issue together but compute their addresses in cycles 2 and 3 (one address unit), and the two `Addi`s in each iteration start in different cycles (one integer adder).

The memory part of the given test ends the run at every width. The final `Sd` can't write memory until `Add.d F6` is done, and that waits on the 15-cycle multiply, so total cycles stay at 35 for widths 2 to 4.

The full output for every test and width (timing table, registers and memory) is in `results/`.

## 4. What works and what doesn't

**Works:**
- Issue widths 1 to 4, set in the input file (`Issue width = N`) or with `--issue-width`
- Multiple CDBs, and committing up to W instructions per cycle
- Programs with branches, loads/stores and dependencies inside an issue group, at every width
- Width 1 gives the same timing as the original code

**Doesn't / limitations:**
- **No branch prediction.** The handout describes a 1-bit predictor with an 8-entry BTB, but the given code doesn't actually have one. It stops issuing at a branch until the branch resolves, so there's nothing to squash. I kept it that way since the task was adding multi-issue. This is why branchy code doesn't get much faster with a wider issue.
- **One unit of each type.** The `# of FUs` column is read from the file but only 1 unit of each type is simulated, same as the original code.
- **Branch offsets are in bytes,** not words like the ISA table says (`PC + 1 + offset/4`). That's what the original code and the given test case use, so I left it.
- **Branches and stores don't use a commit slot,** same as the original (see 1.1).

## 5. References

- The starter Tomasulo code given in class (Python, by Qing, 2017)
- The assignment handout
- I used Claude (generative AI) to help with the code and this report, which was allowed for this assignment.
