@ Recorder native HDMI output test (run 5), 14 December 2026.
@ The observer's playback starter requests mode 0 (leave live view), then
@ mode 0x40 (playback). Run 5 redirects the second request at 0x2007E0FC to
@ `pre`, which, while the media mode is idle, calls the SDK's
@ AHC_SetDisplayOutputDev(2, 0): output byte 5, HDMI initialiser 0x2001E4BC.
@ Playback setup then takes display configuration mode 6 instead of LCD.
@ `pre` logs the result (stage 0xD0F0) and the output byte (0xD0F1), then
@ continues to the stock request. The same 64 x delay(500) hold follows the
@ accepted playback and only reads: snapshots at 64, 44, 24 and the end.
@ No MVOP, GOP or scaler writes. Nothing is persisted; a power cycle restores
@ output byte 1 (LCD).
.syntax unified
.arch armv7-a
.thumb

.section .hold,"ax",%progbits
.balign 4
.global hold
.thumb_func
hold:
    push {r4,r5,r6,lr}
    mov r4,r0
    mov r5,r1
    blx logger
    cmp r4,#7
    bne 1f
    cmp r5,#1
    bne 1f
    bl diag
1:  pop {r4,r5,r6,pc}

.section .diag,"ax",%progbits
.balign 4
.global pre
.thumb_func
pre:
    push {r0,lr}
    movs r0,#2
    movs r1,#0
    blx OUTDEV
    mov r1,r0
    movw r0,#0xD0F0
    blx logger
    ldr r1,=OUTBYTE
    ldrb r1,[r1]
    movw r0,#0xD0F1
    blx logger
    pop {r0,r1}
    mov lr,r1
    ldr r12,=REQUEST
    bx r12                    @ ARM mode request helper, returns to the starter

.thumb_func
diag:
    push {r4,r5,r6,r7,lr}
    movs r4,#64
    movs r6,#0
loop:
    ldr r2,=MODE
    ldrb r2,[r2]
    cmp r2,#0x40
    bne out
    ldr r2,=REC
    ldrb r2,[r2]
    cbnz r2,out
    cmp r4,#64
    beq 1f
    cmp r4,#44
    beq 1f
    cmp r4,#24
    bne 2f
1:  mov r0,r6                @ k = 0, 1, 2 in call order
    adds r6,#1
    bl snap
2:  movw r0,#500
    blx delay
    subs r4,#1
    bne loop
out:
    movs r0,#3
    bl snap
    pop {r4,r5,r6,r7,pc}

@ snap(k): ten records at stage 0xD000 + 16*k + i; k = 0, 1, 2 at 64, 44, 24
@ steps left, 3 at the end. Field 0 is the step counter; the rest come from the
@ table (low address bits: 0 word, 1 halfword, 2 byte).
.thumb_func
snap:
    push {r4,r5,r6,r7,lr}
    lsls r5,r0,#4
    movw r6,#0xD000
    orrs r5,r6
    mov r1,r4
    bl rec
    adr r6,table
    movs r7,#9
1:  ldr r2,[r6],#4
    ands r3,r2,#3
    bic r2,r2,#3
    cmp r3,#1
    beq 2f
    bhi 3f
    ldr r1,[r2]
    b 4f
2:  ldrh r1,[r2]
    b 4f
3:  ldrb r1,[r2]
4:  bl rec
    subs r7,#1
    bne 1b
    pop {r4,r5,r6,r7,pc}

.thumb_func
rec:
    push {r3,lr}
    mov r0,r5
    blx logger
    adds r5,#1
    pop {r3,pc}
.balign 4
table:
    .word OUTBYTE - 3         @ 1: word 0x203390E4; top byte = output byte (5 = HDMI)
    .word DISPCFG + 4 + 1     @ 2: current display configuration mode
    .word BUF + 0x28          @ 3: PIP1 buffer Y address
    .word MVOP_STATE          @ 4: MVOP state word
    .word GWIN + 1            @ 5: GOP GWIN0 control 0x1F246A00
    .word MUX + 1             @ 6: scaler input mux 0x1F243180
    .word MVOP_Y + 1          @ 7: MVOP Y base low
    .word MVOP_Y + 4 + 1      @ 8: MVOP Y base high
    .word BLACK_BG + 2        @ 9: MVOP black-background byte
.ltorg
