@ Recorder vertical-total test, 14 December 2026.
@ Replaces the pulse observer's hold: after the native "playback request
@ succeeded" record (stage 7, value 1) it keeps the same 64 x delay(500)
@ hold. With 44 steps left it sets the parallel-RGB vertical blanking
@ register 0x1F2C444C from 30 to 40 lines (750 -> 760 total), and with 14
@ steps left (or on exit) it writes 30 back. Five snapshots go to SD:\PB.BIN.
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
.thumb_func
diag:
    push {r4,r5,r6,lr}
    movs r4,#64
loop:
    ldr r2,=MODE
    ldrb r2,[r2]
    cmp r2,#0x40
    bne out
    ldr r2,=REC
    ldrb r2,[r2]
    cmp r2,#0
    bne out
    cmp r4,#64
    bne 1f
    movs r0,#0
    bl snap
1:  cmp r4,#44
    bne 3f
    movs r0,#1
    bl snap
    ldr r2,=VBLANK
    movs r3,#40
    strh r3,[r2]
    dsb sy
    movs r0,#2
    bl snap
3:  cmp r4,#14
    bne 2f
    ldr r2,=VBLANK
    movs r3,#30
    strh r3,[r2]
    dsb sy
    movs r0,#3
    bl snap
2:  movw r0,#500
    blx delay
    subs r4,#1
    bne loop
out:
    cmp r4,#14
    ble 6f
    cmp r4,#44
    bgt 6f
    ldr r2,=VBLANK            @ exited inside the window: restore 30
    movs r3,#30
    strh r3,[r2]
    dsb sy
6:  movs r0,#4
    bl snap
    pop {r4,r5,r6,pc}

@ snap(k): ten records, stage 0xD000 + 16k + i. r4 is the caller's counter.
.thumb_func
snap:
    push {r4,r5,r6,lr}
    lsls r5,r0,#4
    movw r6,#0xD000
    orrs r5,r6
    mov r1,r4                 @ 0: iterations left
    bl rec
    ldr r1,=BLACK_BG          @ 1: MVOP black-background byte
    ldrb r1,[r1]
    bl rec
    ldr r1,=MVOP_STATE        @ 2: MVOP initialised/enabled/-/black-shadow bytes
    ldr r1,[r1]
    bl rec
    ldr r6,=DISP              @ 3: DISP component state word
    ldr r1,[r6,#0xc]
    bl rec
    ldr r6,=MVOP_Y            @ 4,5,6: MVOP Y base low/high, UV base low
    ldrh r1,[r6]
    bl rec
    ldrh r1,[r6,#4]
    bl rec
    ldrh r1,[r6,#8]
    bl rec
    ldr r6,=PIP1              @ 7: PIP1 output port's next component
    ldr r1,[r6,#0x20]
    lsrs r2,r1,#24
    cmp r2,#0x20
    bne 5f
    ldr r1,[r1,#0x98]
5:  bl rec
    ldr r1,=VBLANK            @ 8: vertical blanking register
    ldrh r1,[r1]
    bl rec
    ldr r6,=PIP1              @ 9: PIP1 component state word
    ldr r1,[r6,#0xc]
    bl rec
    pop {r4,r5,r6,pc}

@ rec: logger(r5, r1), then r5 += 1. Logger is ARM; r5/r6 are preserved.
.thumb_func
rec:
    push {r3,lr}
    mov r0,r5
    blx logger
    adds r5,#1
    pop {r3,pc}
.ltorg
