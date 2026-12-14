ENTRY(hold)
logger = 0x2007e288;
delay = 0x2022c378;
MODE = 0x20429efd;
REC = 0x20434dad;
BLACK_BG = 0x1f2c1e48;
MVOP_STATE = 0x20490c14;
MVOP_Y = 0x1f2c1e84;
VBLANK = 0x1f2c444c;
VSTART = 0x1f2c4448;
GETCFG = 0x200875bc;
PANEL = 0x200877b0;
DISP = 0x2034e04c;
PIP1 = 0x2034f578;
SECTIONS {
.hold 0x2007e348 : { *(.hold) }
ASSERT(SIZEOF(.hold)<=52, "hold > 52")
.diag 0x2007e37c : { *(.diag) }
ASSERT(SIZEOF(.diag)<=0x174, "diag > cave")
/DISCARD/ : { *(.ARM.attributes) *(.comment*) }
}
