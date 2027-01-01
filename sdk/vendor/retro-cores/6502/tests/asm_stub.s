; asm_stub.s - what mul.s imports from cc65's runtime, as stand-ins, so the
; asm check (Makefile target asm) links mul.s on its own. Never run.
        .export popa, popax
        .exportzp sreg
        .zeropage
sreg:   .res 2
        .code
popa:   rts
popax:  rts
