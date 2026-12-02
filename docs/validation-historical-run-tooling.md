# Historical Program Run Tooling

Work item: `CPU-8080-003`.

The historical CP/M programs (`TST8080`, `8080PRE`, `CPUTEST`, `8080EXM`) need up
to billions of instructions, so the harness has to support long runs. The 8080 and
8085 harnesses used to be two copies of the same code; they now share one runner.

## What is implemented

`emulator/testing/cpm_com.py` holds the shared CP/M environment (`CPMBDOS`,
`load_com`, `CPMRun`, `run_com_image`). `historical_8080.run_com` and
`historical_8085.run_com` are thin wrappers that keep their old signatures and
public names and accept these keyword options:

| Option | Effect |
| --- | --- |
| `max_instructions` | Limit on the total instruction count. |
| `raise_on_limit` | `True` (default) raises `CPMInstructionLimit`; `False` returns the partial result with `limit_reached` set. |
| `progress`, `progress_interval` | Callback receiving a `CPMProgress` (instructions, PC, output size, T-states, elapsed time). |
| `on_output` | Called with each chunk of console output as it is produced. |
| `count_t_states` | Sum T-states from the CPU's `instruction_timing()` table into `result.t_states`. |
| `checkpoint_path`, `checkpoint_every`, `resume` | Save the run periodically and when it stops; continue from an existing checkpoint. |

`CPMInstructionLimit` is a `TimeoutError`, as before, and now carries the partial
result in `.result`, so console output captured before the limit is no longer
lost. A run that finishes exactly at the limit is no longer reported as a timeout.

The same runner drives the Z80: `CPMProgress` and the CLI report the Z80's own cycle count
(T-states), and the 8080-style T-state table is not used for it.

Checkpoints are plain JSON (machine state, instruction and T-state counts, BDOS
output and call count, the SHA-256 of the program image and the machine class)
written atomically. Loading rejects a file for a different program, machine class
or T-state setting. Nothing is unpickled.

`scripts/run_com.py` runs a program from the command line with live output,
progress on stderr, `--t-states`, `--checkpoint`/`--resume` and `--time-limit`.
It exits 0 when the program finishes with its expected output, 1 when a known
program's expected output is missing, and 3 when it stopped at a limit (run the
same command again to continue).

`scripts/exerciser_subset.py` locates the test-group table of 8080EXM, ZEXDOC or ZEXALL,
lists the groups and writes a copy of the image that runs only the chosen ones, so a single
group (and its CRC) can be checked in minutes instead of running the whole exerciser:

    python scripts/exerciser_subset.py cpu_tests/8080EXM.COM --select daa -o /tmp/daa.com
    python scripts/run_com.py /tmp/daa.com --checkpoint daa.json --resume --time-limit 270

`scripts/run_com.py --cpu z80` runs the Z80 (see
[validation-z80-historical-software.md](validation-z80-historical-software.md)). The CLI also
exits 1 whenever the program's output contains `ERROR` or `FAILED`, which is how the
exercisers report a bad CRC.

`.github/workflows/historical-validation.yml` runs `TST8080`, `8080PRE` and
`CPUTEST` on the 8080 core, the `dad` and `daa` groups of `8080EXM`, the cheap ZEXDOC
groups and two ZEXALL groups on the Z80, and `TST8080` and `8080PRE` on the 8085 core every week and on
demand. It is separate from the regular CI job, which excludes these runs.

## T-state accounting

`step()` returns one functional instruction unit, so the harness `cycles` field
counts instructions, not T-states. `count_t_states` sums the timing table instead.
With the reference emulator's CP/M stub overhead added back (20 T-states per BDOS
call and 10 at warm boot) the totals reproduce all three reference figures exactly:
4924 for `TST8080`, 7817 for `8080PRE` and 255,653,383 for `CPUTEST`, the last over
33,970,946 instructions. `tests/test_historical_8080_software.py` checks the first
two when the historical directory is available. Counting costs about 10% of run time.

## How it is tested

`tests/test_exerciser_tools.py` covers the CLI exit codes (0, 1 for a reported failure, 3 for a
stop) and the subset tool, including a check against the real 8080EXM table.
`tests/test_cpm_com.py` uses two small hand-assembled programs, so it needs no
historical binaries. It covers output and T-states for both CPUs (126 and 119
T-states, including the 8085's taken and not-taken `JNZ`), the partial result and
the limit exception, the progress and output callbacks, checkpoint/resume equal to
an uninterrupted run (and not re-emitting output that was already produced), the
checkpoint format and its rejection of mismatched files.

## Deferred

- Most of `8080EXM.COM`: only the `dad` and `daa` groups have been run (see
  [validation-8080-historical-software.md](validation-8080-historical-software.md)). The whole
  exerciser is about 3.4 billion instructions by the reference cycle count (an estimate),
  which is a few hours at the current speed.
- The 8085 core cannot pass the 8080-derived `CPUTEST`/`8080EXM` unchanged, because
  `ANA`/`ANI` differ; see
  [validation-8085-historical-software.md](validation-8085-historical-software.md).
