; mul.s - fast multiplies by quarter squares: a*b = sq(a+b) - sq(a-b), sq(x) = x*x/4.
; 2 KB of page-aligned tables (segment MULTAB, linked only when used).
; An 8x8 multiply is ~30 cycles, 16x16 ~200 (cc65's long multiply: ~1500+).
;
;   uint16_t __fastcall__ mul8(uint8_t a, uint8_t b);
;   uint32_t mulu16(uint16_t a, uint16_t b);       int32_t mul16(int16_t a, int16_t b);
;   int16_t  mulq8(int16_t a, int16_t b);   (a*b) >> 8, floor   (8.8 fixed point)
;   int16_t  mulq14(int16_t a, int16_t b);  (a*b) >> 14, floor  (2.14 fixed point)

        .export _mul8, _mulu16, _mul16, _mulq8, _mulq14
        .import popa, popax
        .importzp sreg

        .segment "MULTAB"
sqr1_lo: .repeat 512, I
        .byte <((I * I) / 4)
        .endrepeat
sqr1_hi: .repeat 512, I
        .byte >((I * I) / 4)
        .endrepeat
sqr2_lo: .repeat 512, I
        .byte <(((I - 255) * (I - 255)) / 4)
        .endrepeat
sqr2_hi: .repeat 512, I
        .byte >(((I - 255) * (I - 255)) / 4)
        .endrepeat

        .zeropage
ma:     .res 2
mb:     .res 2
mr:     .res 4
mt:     .res 2
msign:  .res 1

        .code

; LO:HI = A_ * B_ (zero-page bytes). Self-modifies its table operands.
.macro MUL8 A_, B_, LO, HI
        .local s1, s2, s3, s4
        lda A_
        sta s1+1
        sta s3+1
        eor #$ff
        sta s2+1
        sta s4+1
        ldx B_
        sec
s1:     lda sqr1_lo,x
s2:     sbc sqr2_lo,x
        sta LO
s3:     lda sqr1_hi,x
s4:     sbc sqr2_hi,x
        sta HI
.endmacro

; mr (32-bit) = ma * mb (unsigned 16-bit)
.proc umul16
        MUL8 ma, mb, mr, mr+1
        MUL8 ma+1, mb+1, mr+2, mr+3
        MUL8 ma+1, mb, mt, mt+1
        clc
        lda mr+1
        adc mt
        sta mr+1
        lda mr+2
        adc mt+1
        sta mr+2
        bcc :+
        inc mr+3
:       MUL8 ma, mb+1, mt, mt+1
        clc
        lda mr+1
        adc mt
        sta mr+1
        lda mr+2
        adc mt+1
        sta mr+2
        bcc :+
        inc mr+3
:       rts
.endproc

; signed: |a| * |b|, negate the 32-bit result if the signs differ
.proc smul16
        lda ma+1
        eor mb+1
        sta msign
        lda ma+1
        bpl :+
        lda #0
        sec
        sbc ma
        sta ma
        lda #0
        sbc ma+1
        sta ma+1
:       lda mb+1
        bpl :+
        lda #0
        sec
        sbc mb
        sta mb
        lda #0
        sbc mb+1
        sta mb+1
:       jsr umul16
        lda msign
        bpl @done
        sec
        lda #0
        sbc mr
        sta mr
        lda #0
        sbc mr+1
        sta mr+1
        lda #0
        sbc mr+2
        sta mr+2
        lda #0
        sbc mr+3
        sta mr+3
@done:  rts
.endproc

; fetch (a on the C stack, b in A/X)
.proc args
        sta mb
        stx mb+1
        jsr popax
        sta ma
        stx ma+1
        rts
.endproc

.proc _mul8
        sta mb
        jsr popa
        sta ma
        MUL8 ma, mb, mr, mr+1
        lda mr
        ldx mr+1
        rts
.endproc

.proc _mulu16
        jsr args
        jsr umul16
ret32:  lda mr+2
        sta sreg
        lda mr+3
        sta sreg+1
        lda mr
        ldx mr+1
        rts
.endproc

.proc _mul16
        jsr args
        jsr smul16
        jmp _mulu16::ret32
.endproc

.proc _mulq8
        jsr args
        jsr smul16
        lda mr+1
        ldx mr+2
        rts
.endproc

.proc _mulq14
        jsr args
        jsr smul16
        asl mr+1
        rol mr+2
        rol mr+3
        asl mr+1
        rol mr+2
        rol mr+3
        lda mr+2
        ldx mr+3
        rts
.endproc
