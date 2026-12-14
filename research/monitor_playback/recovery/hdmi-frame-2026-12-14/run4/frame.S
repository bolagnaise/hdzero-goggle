@ Recorder HDMI layer census (run 4), 14 December 2026.
@ After the native "playback request succeeded" record (stage 7, value 1) the
@ same 64 x delay(500) hold runs. From 44 steps left down to 15 every step
@ points MVOP at PIP1's current decoded frame (SetBaseAdd(Y, Y, 1, 1)); after
@ the first, MVOP is un-muted with the native SetBlackBG(0). This is run 3,
@ which left the TV unchanged. Run 4 then hides one candidate layer at a time:
@ steps 38-33 clear scaler GOP enable 0x1F2C2800 bit 0, steps 26-21 clear GOP
@ GWIN0 control 0x1F246A00 bit 0. Both halfwords are saved at step 44 and
@ written back after each phase and on exit. Unlike run 3, MVOP is left
@ un-muted on the last decoded frame until power-off (it was not visible).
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
    push {r4,r5,r6,r7,r8,r9,r10,lr}
    movs r4,#64
    movs r0,#0
    mov r10,r0                @ 1 = GOP halfwords saved in r9
loop:
    ldr r2,=MODE
    ldrb r2,[r2]
    cmp r2,#0x40
    bne out
    ldr r2,=REC
    ldrb r2,[r2]
    cbnz r2,out
    cmp r4,#44
    bgt 2f
    cmp r4,#14
    ble 2f
1:  cmp r4,#44
    bne 7f
    ldr r2,=SCLGOP            @ save GOP halfwords: r9 = A | B << 16
    ldrh r0,[r2]
    ldr r2,=GWIN
    ldrh r1,[r2]
    orr r9,r0,r1,lsl #16
    movs r0,#1
    mov r10,r0
7:  bl show
    cmp r4,#44
    bne 8f
    movs r0,#0
    blx BLACKBG
    movs r0,#1
    bl snap
8:  bl census
2:  movw r0,#500
    blx delay
    subs r4,#1
    bne loop
out:
    bl layers
    movs r0,#4
    bl snap
    pop {r4,r5,r6,r7,r8,r9,r10,pc}

@ show: if PIP1's buffer holds a 4 KiB-aligned DRAM address, scan it out.
.thumb_func
show:
    ldr r0,=BUF
    ldr r0,[r0,#0x28]
    lsrs r1,r0,#27
    cmp r1,#4                 @ 0x20000000..0x27FFFFFF
    bne 9f
    lsls r1,r0,#20
    bne 9f
    mov r1,r0
    movs r2,#1
    movs r3,#1
    ldr r12,=SETBASE
    bx r12                    @ tail call; returns to show's caller
9:  bx lr

@ census: phase writes keyed on r4.
.thumb_func
census:
    push {r3,lr}
    cmp r4,#38
    bne 2f
    ldr r2,=SCLGOP
    b 7f
2:  cmp r4,#26
    bne 3f
    ldr r2,=GWIN
7:  ldrh r0,[r2]
    bic r0,r0,#1
    strh r0,[r2]
    movs r0,#5
    bl snap
    b 9f
3:  cmp r4,#32
    beq 4f
    cmp r4,#20
    bne 9f
4:  bl layers
    movs r0,#6
    bl snap
9:  pop {r3,pc}

@ layers: if saved, write both GOP halfwords back.
.thumb_func
layers:
    cmp r10,#0
    beq 9f
    ldr r2,=SCLGOP
    strh r9,[r2]
    ldr r2,=GWIN
    lsr r0,r9,#16
    strh r0,[r2]
9:  bx lr

@ snap(k): ten records, stage 0xD000 + 16k + i: the step counter, then the
@ table below (low address bits: 0 word, 1 halfword, 2 byte).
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

@ rec: logger(r5, r1), then r5 += 1.
.thumb_func
rec:
    push {r3,lr}
    mov r0,r5
    blx logger
    adds r5,#1
    pop {r3,pc}
.balign 4
table:
    .word BUF + 0x28          @ 1: PIP1 buffer Y address
    .word MVOP_STATE          @ 2: MVOP state word
    .word SCLGOP + 1          @ 3: scaler GOP enable 0x1F2C2800
    .word GWIN + 1            @ 4: GOP GWIN0 control 0x1F246A00
    .word GWIN + 0x28 + 2     @ 5: GOP alpha byte 0x1F246A28
    .word MVOP_Y + 1          @ 6: MVOP Y base low
    .word MVOP_Y + 4 + 1      @ 7: MVOP Y base high
    .word MVOP_Y + 8 + 1      @ 8: MVOP UV base low
    .word BLACK_BG + 2        @ 9: MVOP black-background byte
.ltorg
