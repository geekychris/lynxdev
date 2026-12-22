# Source-level debugger

The DevBench **Debugger** page (`./lynx devbench`, then `/debugger`) steps C and
asm programs by source line. It is the Lynx counterpart of the c64_dev
debugger: the same design (host-side Python, patched deterministic emulator,
`dbg_*` session commands, MCP tools, a static web page), adapted to the 65SC02,
cc65/ld65 and Suzy/Mikey.

| Part | Where |
|---|---|
| ld65 `.dbg` parser (lines, spans, scopes, C symbols) | `tools/lynxdev/src/lynxdev/dbginfo.py` |
| debugger logic | `tools/lynxdev/src/lynxdev/debugger.py` |
| session commands | `dbg_*` in `session.py` (`./lynx ctl help`) |
| page | `web/debugger.html`, route `GET /debugger` |
| source files | `GET /api/projects/{name}/source?file=src/main.c` (confined to the project; `sdk/...` for SDK files) |
| MCP tools | `dbg_*` (see [mcp.md](mcp.md)) |
| test program | `projects/debugtest` (main -> level1 -> level2 -> `asm_bump`) |

Every build writes `build/<p>.dbg` (`-g` is always on, see [sdk.md](sdk.md)). Without it everything
still works at address/symbol level.

## The page

Toolbar: **Run** (continue), **Pause**, **Step into / over / out**, **Run to cursor**
(click a source line first), **Reverse step**; the *instruction* box steps one
instruction instead of one source line. Panels: source (C and asm, current line,
breakpoint dots), registers and flags, call stack, memory viewer (symbol names
per row; `cpu` or `ram` space), watch expressions, breakpoints (file:line,
function or `$addr`, optional condition) and watchpoints (r/w/rw), and the
hardware inspectors (Suzy: sprite engine registers, SCB chain, math; Mikey: 8 timers,
4 audio channels, interrupts, display/palette; `mem`: MAPCTL). The **Disassembly** tab is
described in [DISASSEMBLER.md](DISASSEMBLER.md).

`/debugger?session=PID` attaches to a given session (default: the newest).

## Session commands / MCP tools

| Command | |
|---|---|
| `dbg_state` | registers, file/line/text, function, call stack, last stop |
| `dbg_step(mode=into\|over\|out, unit=line\|insn)` | source-level step |
| `dbg_continue(max_frames)`, `dbg_pause` | |
| `dbg_run_to(file, line \| addr)` | run to cursor |
| `dbg_break(file+line \| function \| addr, condition?)`, `dbg_unbreak(id?)`, `dbg_breaks` | breakpoints, conditions use the emulator syntax (`A=5 AND X>2`, see `emu_break`) |
| `dbg_watch(expr, kind=r\|w\|rw)` | watchpoint; the stop reports `watch: {old, new, access}` |
| `dbg_watch(expr)` / `dbg_watch()` / `dbg_watch(remove=id)` | add / evaluate / remove watch expressions |
| `dbg_eval(expr)` | evaluate once |
| `dbg_mem(addr, length, space)`, `dbg_regs`, `dbg_stack`, `dbg_source`, `dbg_sources`, `dbg_hw(chip)` | views |
| `dbg_reverse_step`, `dbg_reverse_continue` | go back (below) |

### Expressions

`name` (a C global, or a local/parameter of the function at PC), `name[i]`, `*ptr`
(the pointer's target), `$addr`, `symbol+off`; a suffix picks the format:
`:u8 :s8 :u16 :s16 :u32 :s32 :hex :str :chr :bytes*N`. Sizes of C variables come
from the `.dbg`; cc65's `.dbg` has no signedness, so the default is unsigned: add `:s16`.
Locals live on cc65's software stack and are found through the zero-page `c_sp`
(register variables are not supported). The `.dbg` gives their offsets from the stack
pointer at function entry and no frame pointer, so they are best effort: right at
statement boundaries after the function's prologue (where line breakpoints and steps
stop), wrong on the function's opening line, in the middle of an expression, or before
a nested block has allocated its own variables. A C global the program defines may
carry no size in the `.dbg`: it reads as one byte, so add `:u16` etc. There is no full C expression parser:
no arithmetic, no struct members.

### Stepping

*Step into* single-steps until a different source line starts exactly at the PC
(from a line with source it only stops on a line with source, so a call into the
runtime library, whose files are not there, is stepped through).
*Step over* uses the emulator's step-over (a JSR runs until it returns). *Step out* reads the
return address from the hardware stack and runs to it (with a stack-depth check, so
recursion works). A breakpoint or watchpoint hit during a step stops it and says so.
The call stack is best effort: return addresses on the 6502 stack whose preceding
bytes are a JSR (cc65 keeps locals on its own software stack, so no frame pointers).

### Reverse debugging

Every resume (step, continue, run to cursor) first saves a state snapshot (Handy
`.lys`, ring of 64 in a temp directory). `dbg_reverse_step` restores the one before the last resume;
`dbg_reverse_continue` goes back to the latest snapshot taken at a breakpoint
(else the oldest). The emulator is deterministic, so registers, memory and the screen hash are
identical to then. A snapshot taken mid-frame is flagged `midframe` in the reply. Restoring a state resets
the "frames since load" counter used by replays.

## Tests

`tools/lynxdev/tests/unit/test_dbginfo.py`, `unit/test_debugger.py` (fake emulator),
`test_debugger.py` (real emulator on debugtest), `test_debugger_ui.py` (page ids,
source route, REST driving; a Playwright smoke test only if Playwright is installed).
