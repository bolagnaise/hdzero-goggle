ENTRY(hold)
logger = 0x2007e288;
delay = 0x2022c378;
MODE = 0x20429efd;
REC = 0x20434dad;
BLACK_BG = 0x1f2c1e48;
MVOP_Y = 0x1f2c1e84;
SETBASE = 0x201eb7bc;
BLACKBG = 0x201eb56c;
MVOP_STATE = 0x20490c14;
SCLGOP = 0x1f2c2800;
GWIN = 0x1f246a00;
OUTDEV = 0x2001e6c8;
OUTBYTE = 0x203390e7;
REQUEST = 0x2007e2f4;
DISPCFG = 0x20430aa0;
MUX = 0x1f243180;
BUF = 0x2064c528;
FI = 0x2064c5f0;
SECTIONS {
.hold 0x2007e348 : { *(.hold) }
ASSERT(SIZEOF(.hold)<=52, "hold > 52")
.diag 0x2007e37c : { *(.diag) }
ASSERT(SIZEOF(.diag)<=0x174, "diag > cave")
/DISCARD/ : { *(.ARM.attributes) *(.comment*) }
}
