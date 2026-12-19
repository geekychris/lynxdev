; asm_bump: counter += 1 (16 bit). Called from level2; a C-callable leaf
; routine in assembly, so the debugger shows asm source lines too.
        .export _asm_bump
        .import _counter

        .segment "CODE"

.proc _asm_bump
        inc _counter            ; LINE_ASM_INC
        bne @done
        inc _counter+1
@done:  rts
.endproc
