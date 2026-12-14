@ Recorder HDMI decoded-frame test, 14 December 2026.
@ The recorder's parallel-RGB output drives the IT66121 HDMI transmitter. Its
@ MVOP scanout plane holds a fixed base (0x35B800 units) during playback, while
@ PIP1 receives the decoded 1280x720 YUYV frames (buffer object 0x2064C528,
@ frame info 0x2064C5F0, Y address at buffer + 0x28, observed by the pulse
@ observer). After the native "playback request succeeded" record (stage 7,
@ value 1) the same 64 x delay(500) hold runs. From 44 steps left down to 15,
@ every step points MVOP at PIP1's current frame with the native
@ MDrv_MVOP_SetBaseAdd(Y, Y, 1, 1), the call DISP makes for packed YUYV. At 14
@ steps left, or on an exit inside the window, the saved base is restored.
@ Run 2 moved the MVOP base registers onto decoded frames with no visible
@ change: the MVOP state word reads 0x01000101 (black shadow set). Run 3 also
@ calls the native MDrv_MVOP_SetBlackBG(0) after the first switch and
@ SetBlackBG(1) before restoring the base.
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
    push {r4,r5,r6,r7,r8,lr}
    movs r4,#64
    movs r7,#0                @ saved Y base (CPU address), 0 = not saved
    mov r8,r7                 @ saved UV base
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
    bl save
3:  cmp r4,#44
    bgt 2f
    cmp r4,#14
    ble 4f
    bl show
    cmp r4,#44
    bne 5f
    movs r0,#0
    blx BLACKBG
    movs r0,#1
    bl snap
5:  cmp r4,#30
    bne 2f
    movs r0,#2
    bl snap
    b 2f
4:  bne 2f
    bl restore
    movs r0,#3
    bl snap
2:  movw r0,#500
    blx delay
    subs r4,#1
    bne loop
out:
    bl restore
    movs r0,#4
    bl snap
    pop {r4,r5,r6,r7,r8,pc}

@ save: r7/r8 = current MVOP Y/UV base as CPU addresses (units * 8 + 0x20000000).
.thumb_func
save:
    ldr r2,=MVOP_Y
    ldrh r0,[r2]
    ldrh r1,[r2,#4]
    orr r0,r0,r1,lsl #16
    ldrh r1,[r2,#8]
    ldrh r3,[r2,#12]
    orr r1,r1,r3,lsl #16
    lsls r0,r0,#3
    lsls r1,r1,#3
    add r7,r0,#0x20000000
    add r8,r1,#0x20000000
    bx lr

@ restore: if saved, SetBaseAdd(saved Y, saved UV, 1, 0) once, then forget it.
.thumb_func
restore:
    push {r3,lr}
    cbz r7,9f
    movs r0,#1
    blx BLACKBG
    mov r0,r7
    mov r1,r8
    movs r2,#1
    movs r3,#0
    blx SETBASE
    movs r7,#0
9:  pop {r3,pc}

@ show: if PIP1's buffer object holds a valid 1280x720 frame, scan it out.
.thumb_func
show:
    push {r3,lr}
    bl frame
    cbz r0,9f
    mov r1,r0
    movs r2,#1
    movs r3,#1
    blx SETBASE
9:  pop {r3,pc}

@ frame: r0 = PIP1 frame Y address if FI+0x18 == 1280, FI+0x1C == 720,
@ and Y is a 4 KiB-aligned DRAM address; otherwise 0. (Run 1 also required
@ BUF+0x64 == FI, which is wrong: FI hangs off the callback's port object.)
.thumb_func
frame:
    ldr r2,=BUF
    ldr r3,=FI
    ldr r1,[r3,#0x18]
    cmp r1,#1280
    bne 8f
    ldr r1,[r3,#0x1c]
    cmp r1,#720
    bne 8f
    ldr r0,[r2,#0x28]
    lsrs r1,r0,#27
    cmp r1,#4                 @ 0x20000000..0x27FFFFFF
    bne 8f
    lsls r1,r0,#20
    bne 8f
    bx lr
8:  movs r0,#0
    bx lr

@ snap(k): ten records, stage 0xD000 + 16k + i. r4 is the caller's counter.
.thumb_func
snap:
    push {r4,r5,r6,lr}
    lsls r5,r0,#4
    movw r6,#0xD000
    orrs r5,r6
    mov r1,r4                 @ 0: iterations left
    bl rec
    ldr r6,=BUF
    ldr r1,[r6,#0x28]         @ 1: PIP1 buffer Y address
    bl rec
    ldr r1,=MVOP_STATE
    ldr r1,[r1]               @ 2: MVOP state word (init/enabled/-/black shadow)
    bl rec
    ldr r6,=FI
    ldr r1,[r6,#0x18]         @ 3: frame width
    bl rec
    ldr r1,[r6,#0x1c]         @ 4: frame height
    bl rec
    ldrb r1,[r6,#0x20]        @ 5: frame format byte
    bl rec
    ldr r6,=MVOP_Y
    ldrh r1,[r6]              @ 6: MVOP Y base low
    bl rec
    ldrh r1,[r6,#4]           @ 7: MVOP Y base high
    bl rec
    ldrh r1,[r6,#8]           @ 8: MVOP UV base low
    bl rec
    ldr r1,=BLACK_BG          @ 9: MVOP black-background byte
    ldrb r1,[r1]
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
